#!/usr/bin/env python3
"""
LMDE 7 ARM64 (Raspberry Pi 5 / BCM2712 Cortex-A76) Compiler Autotune Worker v3
==============================================================================
Dynamic Work-Stealing Parallel Pool (15+ workers, zero idle tail):
  - Atomic Git claim queue (claims/worker-XX.json) with 60-min stale-lease recovery
  - Exclusive per-worker result shards (shards/worker-XX.json) -> zero merge conflicts
  - Immune to debian/rules overwrites via builder-level DEB_*_STRIP / DEB_*_APPEND
  - Real Clang 22 enforcement via PATH compiler shim + ELF .comment verification
  - Exact upstream-version Stock baseline (no trixie-backports contamination)
  - Disk-space guard + automatic apt-get clean between packages
  - 40+ deterministic low-noise custom benchmarks + warmed-up dh_auto_test + 2-Pass GCC & Clang PGO
"""

import argparse
import datetime
import glob
import json
import os
import random
import re
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ARCH_FLAGS = (
    "-mcpu=cortex-a76+crypto -mtune=cortex-a76 "
    "-mno-fix-cortex-a53-835769 -mno-fix-cortex-a53-843419 "
    "-mbranch-protection=none -mno-outline-atomics -mearly-ra=all "
    "--param l1-cache-size=64 --param l1-cache-line-size=64 --param l2-cache-size=512"
)
CLANG_ARCH_FLAGS = (
    "-mcpu=cortex-a76+crypto -mtune=cortex-a76 "
    "-mbranch-protection=none -mno-outline-atomics -Qunused-arguments"
)

STRIP_FLAGS = "-g -O2 -mbranch-protection=standard"
GCC_O2_FLAGS = (
    "-O2 -ftree-vectorize -fvect-cost-model=dynamic -fomit-frame-pointer "
    "-fno-semantic-interposition -fno-math-errno -fno-trapping-math -ffp-contract=fast "
    "-Wno-error=array-bounds -Wno-error=stringop-overflow -Wno-error=maybe-uninitialized -g0"
)
GCC_O3_FLAGS = (
    "-O3 -ftree-vectorize -fvect-cost-model=dynamic -fomit-frame-pointer "
    "-fno-semantic-interposition -fno-math-errno -fno-trapping-math -ffp-contract=fast "
    "-Wno-error=array-bounds -Wno-error=stringop-overflow -Wno-error=maybe-uninitialized -g0"
)
GCC_LTO_FLAGS = "-flto=auto -ffat-lto-objects -fuse-linker-plugin -fdevirtualize-at-ltrans"

CLANG_O2_FLAGS = (
    "-O2 -fvectorize -fomit-frame-pointer -fno-semantic-interposition "
    "-fno-math-errno -fno-trapping-math -ffp-contract=fast -Wno-error -g0"
)
CLANG_O3_FLAGS = (
    "-O3 -fvectorize -fomit-frame-pointer -fno-semantic-interposition "
    "-fno-math-errno -fno-trapping-math -ffp-contract=fast -Wno-error -g0"
)
CLANG_LTO_FLAGS = "-flto=thin"
CLANG_LLD_LTO_FLAGS = "-fuse-ld=lld -Wl,--lto-O3 -Wl,--icf=safe"

# Targeted FP vectorization subset (keeps NaN/Inf checks intact — no -ffinite-math-only!)
# ONLY ever tested as an extra candidate on pure Audio/DSP/FFT/pixel-math libraries below.
DSP_MATH_FLAGS = "-fassociative-math -freciprocal-math -fno-signed-zeros"
FAST_MATH_DSP_PKGS = {
    "fftw3", "opus", "libvorbis", "lame", "faad2",
    "libsamplerate", "libsoxr", "speexdsp", "webrtc-audio-processing",
    "soundtouch", "rubberband", "openal-soft", "chromaprint", "libebur128",
    "libimagequant", "babl", "gegl",
    "pipewire", "liblc3", "libldac", "a52dec", "codec2", "libmysofa",
    "libmodplug", "libinstpatch", "dcraw", "audacity", "darktable",
}

LINK_FLAGS_16K = "-Wl,-O3 -Wl,--as-needed -Wl,--hash-style=gnu -Wl,-z,max-page-size=16384 -Wl,-z,common-page-size=16384"
LINK_FLAGS_4K = "-Wl,-O3 -Wl,--as-needed -Wl,--hash-style=gnu"

# Linux Mint / LMDE packages that do NOT exist as arm64 binaries in Debian/Pi OS (mandatory builds)
MINT_MANDATORY = {
    "xapp", "cjs", "cinnamon-menus", "cinnamon-desktop", "muffin",
    "cinnamon-settings-daemon", "cinnamon-control-center", "cinnamon-screensaver",
    "cinnamon-session", "cinnamon", "xdg-desktop-portal-xapp", "xreader",
    "nemo", "nemo-python", "nemo-fileroller", "nemo-preview", "nemo-share",
    "nemo-image-converter", "nemo-seahorse", "nemo-filename-repairer",
    "xed", "xviewer", "xviewer-plugins", "pix", "timeshift", "warpinator",
    "fingwit", "xenity", "mint-info", "libadapta-1", "slick-greeter",
    "gnome-online-accounts-gtk", "touchegg", "file-roller",
}

# Packages known to have special upstream build/flag rules
SKIP_CLANG_PKGS = {"glibc", "systemd", "libgcrypt20", "fftw3", "python3.13", "gmp", "openssl", "ffmpeg"}
SKIP_PGO_PKGS = {
    "glibc", "systemd", "dbus", "dbus-broker", "policykit-1", "udisks2", "upower",
    "network-manager", "cups", "bluez", "avahi", "wpa", "lightdm", "flatpak", "ostree",
    "packagekit", "libgcrypt20", "python3.13", "xorg-server", "xwayland",
    "cogl", "clutter-1.0", "cinnamon", "muffin", "gtk+3.0", "gtk4",
    "accountsservice", "apparmor", "at-spi2-core", "blueman", "brasero", "caribou",
    "colord", "cron", "cryptsetup", "cups-pk-helper", "dconf", "dhcpcd", "dnsmasq",
    "dracut", "gnome-keyring", "gvfs", "pipewire", "transmission", "warpinator",
    "samba", "xrdp", "openvpn", "nginx",
}

CLAIM_TTL_SECONDS = 7200  # 120 min lease timeout (plus 20-min heartbeat for marathon builds)
MIN_FREE_DISK_GB = 3.5    # Stop batch cleanly before container runs out of disk


def log(msg):
    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def run_cmd(cmd, cwd=None, env=None, timeout=900, capture=True):
    proc = None
    try:
        proc = subprocess.Popen(
            cmd,
            shell=isinstance(cmd, str),
            cwd=cwd,
            env=env,
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.STDOUT if capture else None,
            text=True,
            errors="replace",
            start_new_session=True,
        )
        out, _ = proc.communicate(timeout=timeout)
        return proc.returncode, (out or "")
    except subprocess.TimeoutExpired:
        if proc is not None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                try:
                    proc.kill()
                except OSError:
                    pass
            try:
                out, _ = proc.communicate(timeout=5)
            except Exception:
                out = ""
        else:
            out = ""
        return 124, (out or "") + f"\n[TIMEOUT after {timeout}s]"
    except Exception as exc:
        if proc is not None and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
        return 1, str(exc)


def free_disk_gb(path="/"):
    try:
        usage = shutil.disk_usage(path)
        return round(usage.free / (1024 ** 3), 2)
    except Exception:
        return 99.0


def read_packages(packages_file):
    pkgs = []
    seen = set()
    with open(packages_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or line in seen:
                continue
            seen.add(line)
            pkgs.append(line)
    return pkgs


def detect_clang_version():
    rc, out = run_cmd(["clang", "--version"], timeout=10)
    if rc == 0 and out.strip():
        return out.splitlines()[0].strip()
    return "unknown"


def detect_gcc_version():
    rc, out = run_cmd(["gcc", "--version"], timeout=10)
    if rc == 0 and out.strip():
        return out.splitlines()[0].strip()
    return "unknown"


def load_results(results_path):
    if os.path.exists(results_path):
        try:
            with open(results_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"schema_version": 3, "updated_utc": "", "packages": {}}


def worker_shard_path(results_dir, worker_id):
    return os.path.join(results_dir, "shards", f"worker-{worker_id:02d}.json")


def worker_claim_path(results_dir, worker_id):
    return os.path.join(results_dir, "claims", f"worker-{worker_id:02d}.json")


def load_active_claims(results_dir, exclude_worker=None, now_ts=None):
    """Return dict {worker_id: {package, claimed_ts, claimed_utc}} for fresh non-expired claims."""
    if now_ts is None:
        now_ts = int(time.time())
    active = {}
    claims_dir = os.path.join(results_dir, "claims")
    if not os.path.isdir(claims_dir):
        return active
    for cf in sorted(glob.glob(os.path.join(claims_dir, "worker-*.json"))):
        try:
            with open(cf, "r", encoding="utf-8") as f:
                cd = json.load(f)
        except Exception:
            continue
        wid = cd.get("worker")
        pkg = cd.get("package")
        cts = cd.get("claimed_ts") or 0
        if not pkg or wid is None:
            continue
        if exclude_worker is not None and int(wid) == int(exclude_worker):
            continue
        if (now_ts - int(cts)) < CLAIM_TTL_SECONDS:
            active[int(wid)] = cd
    return active


def load_merged_results(results_dir):
    """Merge all shards/worker-*.json (and any legacy shard-*.json) into one unified dict."""
    merged = {"schema_version": 3, "updated_utc": "", "packages": {}, "worker_counts": {}}
    shards_dir = os.path.join(results_dir, "shards")
    shard_files = []
    if os.path.isdir(shards_dir):
        shard_files = sorted(
            set(glob.glob(os.path.join(shards_dir, "worker-*.json")))
            | set(glob.glob(os.path.join(shards_dir, "shard-*.json")))
        )
    if shard_files:
        for sf in shard_files:
            try:
                with open(sf, "r", encoding="utf-8") as f:
                    sd = json.load(f)
            except Exception:
                continue
            w_id = os.path.basename(sf).replace("worker-", "").replace("shard-", "").replace(".json", "")
            pkgs = sd.get("packages", {})
            merged["packages"].update(pkgs)
            merged["worker_counts"][w_id] = len(pkgs)
            if sd.get("gcc_version"):
                merged["gcc_version"] = sd["gcc_version"]
            if sd.get("clang_version"):
                merged["clang_version"] = sd["clang_version"]
    else:
        legacy = os.path.join(results_dir, "autotune-results.json")
        if os.path.exists(legacy):
            merged = load_results(legacy)
            merged.setdefault("worker_counts", {})
    return merged


def save_all_outputs(results, results_dir, all_packages, total_workers=15):
    results_path = os.path.join(results_dir, "autotune-results.json")
    profiles_path = os.path.join(results_dir, "package-profiles.conf")
    report_path = os.path.join(results_dir, "AUTOTUNE_REPORT.md")

    results["updated_utc"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    os.makedirs(os.path.dirname(os.path.abspath(results_path)), exist_ok=True)
    with open(results_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, sort_keys=True)

    # Generate machine-readable package-profiles.conf
    prof_lines = [
        "# LMDE 7 ARM64 (Raspberry Pi 5 / BCM2712 Cortex-A76) Autotuned Package Profiles v3",
        f"# Auto-generated: {results['updated_utc']}",
        "# Format: package | recommendation | winner | compiler | opt | lto | pgo | dsp | vs_stock | vs_current | text_kb | method",
        "",
    ]
    tested = results.get("packages", {})
    for pkg in all_packages:
        if pkg not in tested:
            continue
        info = tested[pkg]
        w = info.get("winner") or {}
        rec = info.get("recommendation", "keep_optimized")
        sp = info.get("speedup_vs_stock_pct")
        sp_str = f"{sp:+.2f}%" if isinstance(sp, (int, float)) else "n/a"
        sc = info.get("speedup_vs_current_pct")
        sc_str = f"{sc:+.2f}%" if isinstance(sc, (int, float)) else "n/a"
        tkb = w.get("text_kb", 0)
        prof_lines.append(
            f"{pkg:<28} {rec:<20} {w.get('id', 'fallback'):<24} "
            f"{w.get('compiler', 'gcc'):<6} {w.get('opt', 'o2'):<4} "
            f"lto={int(bool(w.get('lto', False)))} pgo={w.get('pgo', 'none'):<8} "
            f"dsp={int(bool(w.get('dsp_math', False)))} "
            f"vs_stock={sp_str:<8} vs_curr={sc_str:<8} text={tkb}KB method={info.get('method', 'build+size')}"
        )
    with open(profiles_path, "w", encoding="utf-8") as f:
        f.write("\n".join(prof_lines) + "\n")

    # Generate human-readable AUTOTUNE_REPORT.md
    done_count = sum(1 for p in all_packages if p in tested)
    total_count = len(all_packages)
    keep_faster = [p for p in all_packages if p in tested and tested[p].get("recommendation") == "keep_faster"]
    keep_mint = [p for p in all_packages if p in tested and tested[p].get("recommendation") == "keep_mandatory_mint"]
    drop_stock = [p for p in all_packages if p in tested and tested[p].get("recommendation") == "drop_use_stock"]
    review_stock = [p for p in all_packages if p in tested and tested[p].get("recommendation") == "review_drop_stock"]
    failed = [p for p in all_packages if p in tested and tested[p].get("recommendation") == "failed"]

    w_counts = results.get("worker_counts") or {}
    worker_summary = " · ".join(
        f"W{idx}:{w_counts.get(f'{idx:02d}', 0)}" for idx in range(1, total_workers + 1)
    )
    active_claims = load_active_claims(results_dir)
    claims_summary = " · ".join(
        f"W{wid}:{cd['package']}" for wid, cd in sorted(active_claims.items())
    )

    md = [
        "# LMDE 7 ARM64 (Pi 5) — Autotune Performance Report (v3 Dynamic Pool)",
        "",
        f"- **Updated:** {results['updated_utc']}",
        f"- **Toolchain:** GCC `{results.get('gcc_version', 'gcc-14')}` · Clang `{results.get('clang_version', 'clang-22')}`",
        f"- **Progress:** **{done_count} / {total_count}** packages tested ({(done_count/max(total_count,1))*100:.1f}%)",
        f"- **Dynamic Pool ({total_workers} workers completed):** `{worker_summary}`",
    ]
    if claims_summary:
        md.append(f"- **Currently Building ({len(active_claims)} active):** `{claims_summary}`")
    md += [
        f"- **Keep (provably faster than Stock ≥ +3%):** {len(keep_faster)}",
        f"- **Keep (mandatory Mint/LMDE ARM64):** {len(keep_mint)}",
        f"- **Candidate to DROP (Stock is equal or faster):** {len(drop_stock)}",
        f"- **Review (build+size only, no CPU benchmark):** {len(review_stock)}",
        f"- **Failed:** {len(failed)}",
        "",
    ]

    if keep_faster:
        md += [
            "## 🏆 Top Measured Speedups vs. Stock Debian/Pi OS & Current LMDE",
            "",
            "| Package | Winner | vs Stock | vs Current LMDE | Stock (s) | Current (s) | Winner (s) | `.text` (KB) | Method |",
            "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
        ]
        ranked = sorted(keep_faster, key=lambda p: tested[p].get("speedup_vs_stock_pct") or 0, reverse=True)
        for p in ranked:
            it = tested[p]
            w = it.get("winner") or {}
            st = (it.get("candidates") or {}).get("0_stock") or {}
            cu = (it.get("candidates") or {}).get("0_current") or {}
            sc = it.get("speedup_vs_current_pct")
            sc_s = f"**{sc:+.1f}%**" if isinstance(sc, (int, float)) else "n/a"
            md.append(
                f"| `{p}` | `{w.get('id')}` | **{it.get('speedup_vs_stock_pct', 0):+.1f}%** | {sc_s} | "
                f"{st.get('median_s', '-')} | {cu.get('median_s', '-')} | {w.get('median_s', '-')} | {w.get('text_kb', 0)} | {it.get('method')} |"
            )
        md.append("")

    if drop_stock:
        md += [
            "## 🧹 Candidates to Drop (Stock Already Equal or Faster)",
            "",
            "| Package | Best Built Variant | vs Stock | vs Current LMDE | Stock (s) | Current (s) | Best Built (s) | Method |",
            "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |",
        ]
        for p in drop_stock:
            it = tested[p]
            w = it.get("winner") or {}
            st = (it.get("candidates") or {}).get("0_stock") or {}
            cu = (it.get("candidates") or {}).get("0_current") or {}
            sp = it.get("speedup_vs_stock_pct")
            sp_s = f"{sp:+.1f}%" if isinstance(sp, (int, float)) else "n/a"
            sc = it.get("speedup_vs_current_pct")
            sc_s = f"{sc:+.1f}%" if isinstance(sc, (int, float)) else "n/a"
            md.append(
                f"| `{p}` | `{w.get('id')}` | {sp_s} | {sc_s} | "
                f"{st.get('median_s', '-')} | {cu.get('median_s', '-')} | {w.get('median_s', '-')} | {it.get('method')} |"
            )
        md.append("")

    if keep_mint:
        md += [
            "## 🌿 Mandatory Mint / LMDE ARM64 Packages",
            "",
            "| Package | Best Profile | `.text` (KB) | Method |",
            "| :--- | :--- | :---: | :--- |",
        ]
        for p in keep_mint:
            it = tested[p]
            w = it.get("winner") or {}
            md.append(f"| `{p}` | `{w.get('id')}` | {w.get('text_kb', 0)} | {it.get('method')} |")
        md.append("")

    if review_stock:
        md += [
            "## 🔍 Review Candidates (No CPU Benchmark — Build & `.text` Size Only)",
            "",
            "| Package | Best Profile | Stock `.text` (KB) | Winner `.text` (KB) | Delta |",
            "| :--- | :--- | :---: | :---: | :---: |",
        ]
        for p in review_stock:
            it = tested[p]
            w = it.get("winner") or {}
            st_kb = ((it.get("candidates") or {}).get("0_stock") or {}).get("text_kb") or 0
            w_kb = w.get("text_kb") or 0
            delta = f"{((w_kb - st_kb) / st_kb * 100):+.1f}%" if st_kb > 0 and w_kb > 0 else "n/a"
            md.append(f"| `{p}` | `{w.get('id')}` | {st_kb} | {w_kb} | {delta} |")
        md.append("")

    if failed:
        md += ["## ❌ Failed Packages", ""]
        for p in failed:
            md.append(f"- `{p}`: {tested[p].get('error', 'build failed')[:160]}")
        md.append("")

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md))


def measure_elf_text_kb(root_dir):
    """Sum ELF .text section bytes across all executables and shared libraries in root_dir."""
    total_bytes = 0
    for dirpath, _, filenames in os.walk(root_dir):
        for fn in filenames:
            fp = os.path.join(dirpath, fn)
            if os.path.islink(fp) or not os.path.isfile(fp):
                continue
            try:
                with open(fp, "rb") as fh:
                    if fh.read(4) != b"\x7fELF":
                        continue
            except OSError:
                continue
            rc, out = run_cmd(["size", "-A", fp], timeout=15)
            if rc == 0:
                for line in out.splitlines():
                    parts = line.split()
                    if len(parts) >= 2 and parts[0] == ".text":
                        try:
                            total_bytes += int(parts[1])
                        except ValueError:
                            pass
    return round(total_bytes / 1024.0, 1)


def verify_clang_build(src_dir, vdir):
    """
    Verify Clang actually compiled object code (immune to dh_strip stripping .comment from .debs!):
    - Checks unstripped .o files in src_dir for LLVM bitcode magic (ThinLTO) or 'clang' in .comment.
    - Falls back to the shim invocation marker if build cleaned its .o files.
    """
    checked_o = 0
    for dirpath, _, filenames in os.walk(src_dir):
        for fn in filenames:
            if not fn.endswith(".o"):
                continue
            fp = os.path.join(dirpath, fn)
            if os.path.islink(fp) or not os.path.isfile(fp):
                continue
            try:
                with open(fp, "rb") as fh:
                    magic = fh.read(4)
            except OSError:
                continue
            if magic == b"BC\xc0\xde":
                return True  # LLVM bitcode (ThinLTO) -> 100% Clang!
            if magic == b"\x7fELF":
                checked_o += 1
                rc, out = run_cmd(["readelf", "-p", ".comment", fp], timeout=10)
                if rc == 0 and "clang" in out.lower():
                    return True
                if checked_o >= 12:
                    return False
    if checked_o > 0:
        return False
    return os.path.exists(os.path.join(vdir, ".clang_invoked"))


def extract_debs(deb_files, dest_dir):
    if os.path.exists(dest_dir):
        shutil.rmtree(dest_dir)
    os.makedirs(dest_dir, exist_ok=True)
    for d in deb_files:
        base = os.path.basename(d)
        if any(x in base for x in ("-dbgsym", "-dbg_", ".ddeb", "-doc_", "-docs_", "-dev_", "-examples_")):
            continue
        run_cmd(["dpkg-deb", "-x", d, dest_dir], timeout=60)


def get_source_info(pkg):
    """Return (src_name, version, is_mint_source, binary_pkgs) from apt-cache showsrc."""
    rc, out = run_cmd(["apt-cache", "showsrc", pkg], timeout=30)
    if rc != 0 or not out.strip():
        return pkg, "", pkg in MINT_MANDATORY, []

    best_ver = ""
    best_src = pkg
    best_bins = []
    for stanza in out.strip().split("\n\n"):
        s_pkg = ""
        s_ver = ""
        s_bins = []
        in_bins = False
        for line in stanza.splitlines():
            if line.startswith(" ") and in_bins:
                s_bins.extend([b.strip() for b in line.split(",") if b.strip()])
                continue
            in_bins = False
            if line.startswith("Package: "):
                s_pkg = line.split(": ", 1)[1].strip()
            elif line.startswith("Version: "):
                s_ver = line.split(": ", 1)[1].strip()
            elif line.startswith("Binary: "):
                in_bins = True
                s_bins = [b.strip() for b in line.split(": ", 1)[1].split(",") if b.strip()]
        if not s_ver:
            continue
        if "~bpo" in s_ver and "rpt" not in s_ver:
            continue
        if not best_ver:
            best_ver, best_src, best_bins = s_ver, s_pkg or pkg, s_bins
        else:
            c_rc, _ = run_cmd(["dpkg", "--compare-versions", s_ver, "gt", best_ver], timeout=10)
            if c_rc == 0:
                best_ver, best_src, best_bins = s_ver, s_pkg or pkg, s_bins

    is_mint = pkg in MINT_MANDATORY or best_src in MINT_MANDATORY or any(
        tag in best_ver for tag in ("+gigi", "+lmde", "+mint")
    )
    return best_src, best_ver, is_mint, best_bins


def download_stock_binaries(binary_pkgs, work_dir, target_ver=""):
    """Download official Debian Trixie / Pi OS arm64 runtime .debs (never +pi5 or trixie-backports)."""
    stock_dl = os.path.join(work_dir, "stock_debs")
    stock_root = os.path.join(work_dir, "stock_root")
    os.makedirs(stock_dl, exist_ok=True)
    os.chmod(stock_dl, 0o777)
    debs = []
    env_c = os.environ.copy()
    env_c["LC_ALL"] = "C"

    for bp in binary_pkgs:
        if any(bp.endswith(suf) for suf in ("-dev", "-doc", "-docs", "-dbg", "-dbgsym", "-examples", "-udeb", "-common", "-data", "-l10n")):
            continue
        rc, pol = run_cmd(["apt-cache", "policy", bp], env=env_c, timeout=15)
        if rc != 0:
            continue
        valid_versions = []
        lines = pol.splitlines()
        in_table = False
        for idx, line in enumerate(lines):
            if "Version table:" in line:
                in_table = True
                continue
            if not in_table:
                continue
            m = re.match(r"^\s*(?:\*\*\*)?\s+(\S+)\s+\d+\s*$", line)
            if m:
                v = m.group(1)
                if "+pi5" in v:
                    continue
                if "~bpo" in v and "rpt" not in v:
                    continue
                nxt = lines[idx + 1] if idx + 1 < len(lines) else ""
                if any(bad in nxt for bad in ("gamingtux.github.io", "packages.linuxmint.com", "trixie-backports")):
                    continue
                valid_versions.append(v)

        if not valid_versions:
            continue
        # Prefer exact source version match (or binNMU +bN of exact source version) for apples-to-apples comparison
        stock_ver = None
        if target_ver:
            for v in valid_versions:
                if v == target_ver or v.startswith(target_ver + "+b"):
                    stock_ver = v
                    break
        if not stock_ver:
            stock_ver = valid_versions[0]

        rc, _ = run_cmd(
            ["apt-get", "-o", "APT::Sandbox::User=root", "download", f"{bp}={stock_ver}"],
            cwd=stock_dl,
            timeout=60,
        )
        if rc == 0:
            for f in glob.glob(os.path.join(stock_dl, f"{bp}_*.deb")):
                if f not in debs:
                    debs.append(f)
    if not debs:
        return None, 0.0
    extract_debs(debs, stock_root)
    text_kb = measure_elf_text_kb(stock_root)
    return stock_root, text_kb


def download_current_lmde_binaries(binary_pkgs, work_dir):
    """Download currently published LMDE +pi5/+pi5r* arm64 runtime .debs from gamingtux.github.io."""
    curr_dl = os.path.join(work_dir, "current_debs")
    curr_root = os.path.join(work_dir, "current_root")
    os.makedirs(curr_dl, exist_ok=True)
    os.chmod(curr_dl, 0o777)
    debs = []
    curr_ver_found = ""
    env_c = os.environ.copy()
    env_c["LC_ALL"] = "C"
    for bp in binary_pkgs:
        if any(bp.endswith(suf) for suf in ("-dev", "-doc", "-docs", "-dbg", "-dbgsym", "-examples", "-udeb", "-common", "-data", "-l10n")):
            continue
        rc, pol = run_cmd(["apt-cache", "policy", bp], env=env_c, timeout=15)
        if rc != 0:
            continue
        curr_ver = None
        lines = pol.splitlines()
        in_table = False
        for idx, line in enumerate(lines):
            if "Version table:" in line:
                in_table = True
                continue
            if not in_table:
                continue
            m = re.match(r"^\s*(?:\*\*\*)?\s+(\S+)\s+\d+\s*$", line)
            if m:
                v = m.group(1)
                nxt = lines[idx + 1] if idx + 1 < len(lines) else ""
                if "+pi5" in v or "gamingtux.github.io" in nxt:
                    curr_ver = v
                    break
        if not curr_ver:
            continue
        if not curr_ver_found:
            curr_ver_found = curr_ver
        rc, _ = run_cmd(
            ["apt-get", "-o", "APT::Sandbox::User=root", "download", f"{bp}={curr_ver}"],
            cwd=curr_dl,
            timeout=60,
        )
        if rc == 0:
            for f in glob.glob(os.path.join(curr_dl, f"{bp}_*.deb")):
                if f not in debs:
                    debs.append(f)
    if not debs:
        return None, 0.0, ""
    extract_debs(debs, curr_root)
    text_kb = measure_elf_text_kb(curr_root)
    return curr_root, text_kb, curr_ver_found


def build_env_for_root(root_dir):
    env = os.environ.copy()
    lib_dirs = [
        os.path.join(root_dir, "usr/lib/aarch64-linux-gnu"),
        os.path.join(root_dir, "lib/aarch64-linux-gnu"),
        os.path.join(root_dir, "usr/lib"),
    ]
    lib_dirs = [d for d in lib_dirs if os.path.isdir(d)]
    if lib_dirs:
        prev = env.get("LD_LIBRARY_PATH", "")
        env["LD_LIBRARY_PATH"] = ":".join(lib_dirs + ([prev] if prev else []))
    bin_dirs = [
        os.path.join(root_dir, "usr/bin"),
        os.path.join(root_dir, "bin"),
        os.path.join(root_dir, "usr/sbin"),
    ]
    bin_dirs = [d for d in bin_dirs if os.path.isdir(d)]
    if bin_dirs:
        env["PATH"] = ":".join(bin_dirs + [env.get("PATH", "/usr/bin:/bin")])
    return env


def has_shared_lib(root_dir, pattern):
    """Verify root_dir actually contains the target shared library before running a C harness."""
    for base in ("usr/lib/aarch64-linux-gnu", "lib/aarch64-linux-gnu", "usr/lib"):
        if glob.glob(os.path.join(root_dir, base, pattern)):
            return True
    return False


def find_bin(root_dir, *rel_paths):
    for rp in rel_paths:
        full = os.path.join(root_dir, rp)
        if os.path.isfile(full):
            return full
    return None


def ensure_corpus(work_dir):
    corpus = os.path.join(work_dir, "bench_corpus.bin")
    if not os.path.exists(corpus):
        with open(corpus, "wb") as out:
            for src in ("/usr/bin/bash", "/usr/bin/dpkg", "/usr/lib/aarch64-linux-gnu/libc.so.6", "/usr/bin/python3"):
                if os.path.isfile(src):
                    with open(src, "rb") as inp:
                        out.write(inp.read(3 * 1024 * 1024))
            text_chunk = (
                b'{"name":"lmde-arm64","arch":"cortex-a76","items":[1,2,3,4,5],"desc":"Raspberry Pi 5 Linux Mint Debian Edition"}\n'
                * 8000
            )
            out.write(text_chunk)
    return corpus


def ensure_ppm(bench_tmp):
    ppm = os.path.join(bench_tmp, "img.ppm")
    if not os.path.exists(ppm):
        w, h = 1024, 1024
        row = bytearray(w * 3)
        with open(ppm, "wb") as f:
            f.write(f"P6\n{w} {h}\n255\n".encode("ascii"))
            for y in range(h):
                for x in range(w):
                    v = (x ^ y) & 255
                    row[x * 3] = v
                    row[x * 3 + 1] = (v + y) & 255
                    row[x * 3 + 2] = (x * 3 + y) & 255
                f.write(row)
    return ppm


def ensure_wav(bench_tmp, duration_s=10):
    wavf = os.path.join(bench_tmp, f"audio_{duration_s}s.wav")
    if not os.path.exists(wavf):
        run_cmd(
            f'python3 -c \'import wave,math,struct; w=wave.open("{wavf}","w"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000); '
            f'buf=b"".join(struct.pack("<hh",int(20000*math.sin(i*0.05)),int(20000*math.cos(i*0.03))) for i in range(48000*{duration_s})); w.writeframes(buf); w.close()\''
        )
    return wavf


def ensure_y4m(bench_tmp, frames=45):
    y4m = os.path.join(bench_tmp, f"video_{frames}f.y4m")
    if not os.path.exists(y4m):
        w, h = 640, 360
        uv_size = (w // 2) * (h // 2)
        with open(y4m, "wb") as f:
            f.write(f"YUV4MPEG2 W{w} H{h} F30:1 Ip A1:1 C420jpeg\n".encode("ascii"))
            u_plane = bytes([128] * uv_size)
            v_plane = bytes([128] * uv_size)
            for fr in range(frames):
                f.write(b"FRAME\n")
                # Deterministic moving gradient + edges for realistic motion estimation
                y_plane = bytearray(w * h)
                shift = fr * 5
                for row in range(h):
                    base = row * w
                    rval = (row + shift) & 255
                    for col in range(0, w, 4):
                        val = (rval ^ ((col + shift) & 255))
                        y_plane[base + col] = val
                        y_plane[base + col + 1] = (val + 7) & 255
                        y_plane[base + col + 2] = (val + 13) & 255
                        y_plane[base + col + 3] = (val + 19) & 255
                f.write(y_plane)
                f.write(u_plane)
                f.write(v_plane)
    return y4m


def ensure_pdf(bench_tmp, pages=30):
    pdf = os.path.join(bench_tmp, f"doc_{pages}p.pdf")
    if not os.path.exists(pdf):
        objs = []
        objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
        kids = " ".join(f"{4 + i * 2} 0 R" for i in range(pages))
        objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {pages} >>".encode("ascii"))
        objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
        for i in range(pages):
            page_obj_id = 4 + i * 2
            content_obj_id = page_obj_id + 1
            objs.append(
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {content_obj_id} 0 R >>".encode("ascii")
            )
            lines = ["BT /F1 10 Tf 40 760 Td 14 TL"]
            for ln in range(42):
                lines.append(f"(LMDE 7 ARM64 Pi 5 Cortex-A76 Benchmark Page {i+1} Line {ln+1}: Quick brown fox 0123456789) Tj T*")
            lines.append("ET")
            # Add vector rectangles/lines to stress rasterizer
            for r in range(25):
                lines.append(f"0.2 0.4 0.7 rg {40 + r*18} {100 + (r*13)%500} 60 25 re f")
            stream = "\n".join(lines).encode("ascii")
            objs.append(f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream")

        out = bytearray(b"%PDF-1.4\n")
        offsets = [0]
        for idx, body in enumerate(objs, 1):
            offsets.append(len(out))
            out.extend(f"{idx} 0 obj\n".encode("ascii"))
            out.extend(body)
            out.extend(b"\nendobj\n")
        xref_pos = len(out)
        out.extend(f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n".encode("ascii"))
        for off in offsets[1:]:
            out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
        out.extend(f"trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
        with open(pdf, "wb") as f:
            f.write(out)
    return pdf


def compile_c_harness(bench_tmp, name, code, pkg_config_libs=None, extra_flags=None):
    harness = os.path.join(bench_tmp, name)
    if os.path.exists(harness):
        return harness
    c_src = os.path.join(bench_tmp, f"{name}.c")
    with open(c_src, "w", encoding="utf-8") as cf:
        cf.write(code)
    cmd = ["gcc", "-O2", c_src, "-o", harness]
    if pkg_config_libs:
        rc, flags = run_cmd(["pkg-config", "--cflags", "--libs", *pkg_config_libs], timeout=15)
        if rc != 0:
            return None
        cmd.extend(flags.strip().split())
    if extra_flags:
        cmd.extend(extra_flags)
    rc, _ = run_cmd(cmd, timeout=30)
    return harness if rc == 0 and os.path.exists(harness) else None


def run_custom_benchmark(pkg, root_dir, work_dir, repeats=3, extra_env=None):
    """
    Execute a deterministic real-world benchmark (~0.4-2.0s per run) against binaries/libs in root_dir.
    Returns (supported: bool, ok: bool, median_s: float | None, detail: str).
    """
    env = build_env_for_root(root_dir)
    if extra_env:
        env.update(extra_env)
    corpus = ensure_corpus(work_dir)
    bench_tmp = os.path.join(work_dir, "bench_tmp")
    os.makedirs(bench_tmp, exist_ok=True)

    cmd = None

    if pkg == "libzstd":
        b = find_bin(root_dir, "usr/bin/zstd")
        if b:
            cmd = f'for i in 1 2 3; do "{b}" -1 -f "{corpus}" -o "{bench_tmp}/t1.zst" && "{b}" -3 -f "{corpus}" -o "{bench_tmp}/t3.zst" && "{b}" -6 -f "{corpus}" -o "{bench_tmp}/t6.zst" && "{b}" -d -f "{bench_tmp}/t3.zst" -o "{bench_tmp}/t3.out"; done && cmp -s "{corpus}" "{bench_tmp}/t3.out"'
    elif pkg == "lz4":
        b = find_bin(root_dir, "usr/bin/lz4")
        if b:
            cmd = f'for i in $(seq 1 16); do "{b}" -1 -f "{corpus}" "{bench_tmp}/t.lz4" >/dev/null 2>&1 && "{b}" -d -f "{bench_tmp}/t.lz4" "{bench_tmp}/t.out" >/dev/null 2>&1; done && cmp -s "{corpus}" "{bench_tmp}/t.out"'
    elif pkg == "xz-utils":
        b = find_bin(root_dir, "usr/bin/xz")
        if b:
            cmd = f'head -c 3145728 "{corpus}" > "{bench_tmp}/in.bin" && for i in 1 2; do "{b}" -3 -c "{bench_tmp}/in.bin" > "{bench_tmp}/t.xz" && "{b}" -dc "{bench_tmp}/t.xz" > "{bench_tmp}/out.bin"; done && cmp -s "{bench_tmp}/in.bin" "{bench_tmp}/out.bin"'
    elif pkg == "bzip2":
        b = find_bin(root_dir, "usr/bin/bzip2", "bin/bzip2")
        if b:
            cmd = f'head -c 3145728 "{corpus}" > "{bench_tmp}/in.bin" && for i in 1 2; do "{b}" -6 -c "{bench_tmp}/in.bin" > "{bench_tmp}/t.bz2" && "{b}" -dc "{bench_tmp}/t.bz2" > "{bench_tmp}/out.bin"; done && cmp -s "{bench_tmp}/in.bin" "{bench_tmp}/out.bin"'
    elif pkg == "brotli":
        b = find_bin(root_dir, "usr/bin/brotli")
        if b:
            cmd = f'head -c 3145728 "{corpus}" > "{bench_tmp}/in.bin" && "{b}" -5 -f "{bench_tmp}/in.bin" -o "{bench_tmp}/t.br" && "{b}" -d -f "{bench_tmp}/t.br" -o "{bench_tmp}/out.bin" && cmp -s "{bench_tmp}/in.bin" "{bench_tmp}/out.bin"'
    elif pkg == "gzip":
        b = find_bin(root_dir, "usr/bin/gzip", "bin/gzip")
        if b:
            cmd = f'for i in 1 2; do "{b}" -6 -c "{corpus}" > "{bench_tmp}/t.gz" && "{b}" -dc "{bench_tmp}/t.gz" > "{bench_tmp}/out.bin"; done && cmp -s "{corpus}" "{bench_tmp}/out.bin"'
    elif pkg == "libdeflate":
        b = find_bin(root_dir, "usr/bin/libdeflate-gzip")
        if b:
            cmd = f'for i in 1 2 3; do "{b}" -6 -c "{corpus}" > "{bench_tmp}/t.gz" && "{b}" -dc "{bench_tmp}/t.gz" > "{bench_tmp}/out.bin"; done && cmp -s "{corpus}" "{bench_tmp}/out.bin"'
    elif pkg == "7zip":
        b = find_bin(root_dir, "usr/lib/7zip/7z", "usr/bin/7z")
        if b:
            cmd = f'head -c 3145728 "{corpus}" > "{bench_tmp}/in.bin" && rm -f "{bench_tmp}/t.7z" "{bench_tmp}/out/in.bin" && mkdir -p "{bench_tmp}/out" && "{b}" a -mx=5 "{bench_tmp}/t.7z" "{bench_tmp}/in.bin" >/dev/null && "{b}" x -y -o"{bench_tmp}/out" "{bench_tmp}/t.7z" >/dev/null && cmp -s "{bench_tmp}/in.bin" "{bench_tmp}/out/in.bin"'
    elif pkg == "libarchive":
        b = find_bin(root_dir, "usr/bin/bsdtar")
        if b:
            cmd = f'mkdir -p "{bench_tmp}/arc_out" && for i in 1 2; do "{b}" -czf "{bench_tmp}/t.tar.gz" -C "{work_dir}" bench_corpus.bin && "{b}" -xzf "{bench_tmp}/t.tar.gz" -C "{bench_tmp}/arc_out"; done && cmp -s "{corpus}" "{bench_tmp}/arc_out/bench_corpus.bin"'
    elif pkg == "xxhash":
        b = find_bin(root_dir, "usr/bin/xxhsum")
        if b:
            cmd = f'for i in $(seq 1 40); do "{b}" -H3 "{corpus}" >/dev/null; done'
    elif pkg == "sqlite3":
        b = find_bin(root_dir, "usr/bin/sqlite3")
        if b:
            sql_script = os.path.join(bench_tmp, "bench.sql")
            if not os.path.exists(sql_script):
                with open(sql_script, "w", encoding="utf-8") as sf:
                    sf.write(
                        "PRAGMA journal_mode=MEMORY;\n"
                        "CREATE TABLE items(id INTEGER PRIMARY KEY, cat INT, name TEXT, payload TEXT, score REAL);\n"
                        "CREATE INDEX idx_cat_score ON items(cat, score);\n"
                        "WITH RECURSIVE cnt(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM cnt WHERE x<80000)\n"
                        "INSERT INTO items(cat, name, payload, score)\n"
                        "SELECT x%80, 'item_'||x, json_object('k', x, 'tag', 'tag_'||(x%30)), (x*17)%1000 * 0.5 FROM cnt;\n"
                        "SELECT cat, COUNT(*), AVG(score), MAX(name) FROM items GROUP BY cat ORDER BY AVG(score) DESC;\n"
                        "SELECT COUNT(*) FROM items a JOIN items b ON a.cat=b.cat AND a.id<600 AND b.id<600;\n"
                        "SELECT COUNT(*) FROM items WHERE json_extract(payload, '$.tag') = 'tag_5';\n"
                        "UPDATE items SET score = score + 1.5 WHERE cat IN (1,2,3,4,5,6,7,8,9,10);\n"
                        "DELETE FROM items WHERE id % 7 = 0;\n"
                        "CREATE VIRTUAL TABLE docs USING fts5(title, body);\n"
                        "INSERT INTO docs(title, body) SELECT name, 'raspberry pi cortex a76 linux mint cinnamon ' || payload FROM items LIMIT 10000;\n"
                        "SELECT COUNT(*) FROM docs WHERE docs MATCH 'cortex AND cinnamon';\n"
                        "PRAGMA integrity_check;\n"
                    )
            cmd = f'for i in 1 2; do "{b}" :memory: < "{sql_script}" | grep -q "^ok$"; done'
    elif pkg == "openssl":
        b = find_bin(root_dir, "usr/bin/openssl")
        if b:
            cmd = f'for i in 1 2 3 4 5 6; do "{b}" dgst -sha256 "{corpus}" >/dev/null && "{b}" enc -aes-256-cbc -pbkdf2 -iter 10000 -pass pass:test -in "{corpus}" -out "{bench_tmp}/enc.bin" && "{b}" enc -d -aes-256-cbc -pbkdf2 -iter 10000 -pass pass:test -in "{bench_tmp}/enc.bin" -out "{bench_tmp}/dec.bin"; done && cmp -s "{corpus}" "{bench_tmp}/dec.bin"'
    elif pkg == "bash":
        b = find_bin(root_dir, "usr/bin/bash", "bin/bash")
        if b:
            cmd = f'"{b}" -c \'s=0; for ((i=0;i<200000;i++)); do s=$((s + (i ^ 37))); done; [ "$s" -ne 0 ]\''
    elif pkg == "dash":
        b = find_bin(root_dir, "usr/bin/dash", "bin/dash")
        if b:
            cmd = f'"{b}" -c \'i=0; s=0; while [ $i -lt 250000 ]; do s=$((s + i)); i=$((i + 1)); done; [ "$s" -gt 0 ]\''
    elif pkg == "zsh":
        b = find_bin(root_dir, "usr/bin/zsh", "bin/zsh")
        if b:
            cmd = f'"{b}" -f -c \'s=0; for ((i=0;i<250000;i++)); do ((s += i ^ 37)); done; ((s != 0))\''
    elif pkg == "gawk":
        b = find_bin(root_dir, "usr/bin/gawk")
        if b:
            cmd = f'"{b}" \'BEGIN {{ s=0; for(i=1;i<=5000000;i++) s += (i % 7) * 0.5; if (s <= 0) exit 1 }}\''
    elif pkg == "grep":
        b = find_bin(root_dir, "usr/bin/grep", "bin/grep")
        if b:
            cmd = f'for i in $(seq 1 16); do "{b}" -a -c -E "cortex-a[0-9]+|Linux Mint" "{corpus}" >/dev/null; done'
    elif pkg == "sed":
        b = find_bin(root_dir, "usr/bin/sed", "bin/sed")
        if b:
            cmd = f'for i in $(seq 1 8); do "{b}" "s/cortex-a76/BCM2712/g" "{corpus}" >/dev/null; done'
    elif pkg == "coreutils":
        b_sort = find_bin(root_dir, "usr/bin/sort")
        b_sha = find_bin(root_dir, "usr/bin/sha256sum")
        b_b64 = find_bin(root_dir, "usr/bin/base64")
        if b_sort and b_sha and b_b64:
            txt = os.path.join(bench_tmp, "lines.txt")
            if not os.path.exists(txt):
                with open(txt, "w", encoding="utf-8") as tf:
                    for i in range(120000):
                        tf.write(f"key_{(i*7919)%99991:05d}_item_{i:06d}_cortex_a76\n")
            cmd = (
                f'LC_ALL=C "{b_sort}" "{txt}" > /dev/null && '
                f'for i in 1 2 3 4; do "{b_sha}" "{corpus}" > /dev/null && "{b_b64}" "{corpus}" | "{b_b64}" -d > /dev/null; done'
            )
    elif pkg == "jq":
        b = find_bin(root_dir, "usr/bin/jq")
        if b:
            jf = os.path.join(bench_tmp, "data.json")
            if not os.path.exists(jf):
                with open(jf, "w", encoding="utf-8") as f:
                    f.write("[" + ",".join(f'{{"k":"item_{i}","v":{i%500},"t":"tag_{i%20}"}}' for i in range(45000)) + "]")
            cmd = f'for i in 1 2; do "{b}" \'[.[] | select(.v > 100) | {{k: .k, s: (.v * 2)}}] | sort_by(.s) | length\' "{jf}" > /dev/null; done'
    elif pkg == "git":
        b = find_bin(root_dir, "usr/bin/git")
        if b:
            grepo = os.path.join(bench_tmp, "git_bench_src")
            if not os.path.exists(grepo):
                os.makedirs(grepo, exist_ok=True)
                for i in range(200):
                    with open(os.path.join(grepo, f"f_{i:03d}.c"), "w", encoding="utf-8") as f:
                        f.write(f"int func_{i}(int x) {{ return x * {i+3} + {i*7}; }}\n" * 80)
            gwork = os.path.join(bench_tmp, "git_repo")
            cmd = (
                f'rm -rf "{gwork}" && mkdir -p "{gwork}" && cp "{grepo}"/*.c "{gwork}/" && '
                f'"{b}" -C "{gwork}" init -q && '
                f'"{b}" -C "{gwork}" config user.name test && "{b}" -C "{gwork}" config user.email test@test && '
                f'"{b}" -C "{gwork}" add . && "{b}" -C "{gwork}" commit -q -m init && '
                f'"{b}" -C "{gwork}" repack -a -d -f -q && "{b}" -C "{gwork}" fsck --full >/dev/null 2>&1'
            )
    elif pkg == "libxml2":
        b = find_bin(root_dir, "usr/bin/xmllint")
        if b:
            xmlf = os.path.join(bench_tmp, "test.xml")
            if not os.path.exists(xmlf):
                with open(xmlf, "w", encoding="utf-8") as xf:
                    xf.write("<root>\n")
                    for idx in range(30000):
                        xf.write(f'  <item id="{idx}" tag="t{idx%50}"><name>pkg_{idx}</name><val>{idx*3}</val></item>\n')
                    xf.write("</root>\n")
            cmd = f'for i in 1 2 3 4 5 6; do "{b}" --noout "{xmlf}"; done'
    elif pkg == "icu":
        b = find_bin(root_dir, "usr/bin/uconv")
        if b:
            utf = os.path.join(bench_tmp, "unicode.txt")
            if not os.path.exists(utf):
                line = "ÄÖÜß Raspberry Pi 5 — LMDE 7 Café naïve résumé 日本語 Кириллица Ελληνικά 0123456789\n"
                with open(utf, "w", encoding="utf-8") as f:
                    f.write(line * 40000)
            cmd = f'for i in 1 2 3; do "{b}" -f UTF-8 -t UTF-16LE -x "Any-NFKC; Lower" "{utf}" -o "{bench_tmp}/u16.bin" && "{b}" -f UTF-16LE -t UTF-8 "{bench_tmp}/u16.bin" -o /dev/null; done'
    elif pkg == "poppler":
        b_ppm = find_bin(root_dir, "usr/bin/pdftoppm")
        b_txt = find_bin(root_dir, "usr/bin/pdftotext")
        if b_ppm and b_txt:
            pdf = ensure_pdf(bench_tmp, pages=24)
            cmd = f'"{b_ppm}" -r 96 -png "{pdf}" "{bench_tmp}/page" && "{b_txt}" "{pdf}" "{bench_tmp}/pdf.txt" && rm -f "{bench_tmp}"/page-*.png'
    elif pkg == "qpdf":
        b = find_bin(root_dir, "usr/bin/qpdf")
        if b:
            pdf = ensure_pdf(bench_tmp, pages=30)
            cmd = f'for i in 1 2 3 4 5; do "{b}" --linearize --object-streams=generate --compression-level=9 "{pdf}" "{bench_tmp}/qout.pdf" && "{b}" --check "{bench_tmp}/qout.pdf" >/dev/null; done'
    elif pkg == "mpg123":
        b = find_bin(root_dir, "usr/bin/mpg123")
        if b and shutil.which("ffmpeg"):
            mp3f = os.path.join(bench_tmp, "sine.mp3")
            if not os.path.exists(mp3f):
                run_cmd(f'ffmpeg -y -f lavfi -i "sine=frequency=440:duration=25" -b:a 192k "{mp3f}"', timeout=30)
            if os.path.exists(mp3f):
                cmd = (
                    f'for i in 1 2 3; do "{b}" -q -w "{bench_tmp}/out.wav" "{mp3f}"; done && '
                    f'python3 -c \'import wave,struct; w=wave.open("{bench_tmp}/out.wav"); d=w.readframes(44100); '
                    f's=struct.unpack("<"+str(len(d)//2)+"h", d); rms=(sum(x*x for x in s)/len(s))**0.5; '
                    f'assert 1500 < rms < 25000, f"bad rms={{rms}}"\''
                )
    elif pkg == "flac":
        b = find_bin(root_dir, "usr/bin/flac")
        if b:
            wavf = ensure_wav(bench_tmp, duration_s=10)
            cmd = f'for i in 1 2 3 4; do "{b}" -s -f -8 "{wavf}" -o "{bench_tmp}/t.flac" && "{b}" -s -f -d "{bench_tmp}/t.flac" -o "{bench_tmp}/out.wav"; done && cmp -s "{wavf}" "{bench_tmp}/out.wav"'
    elif pkg == "wavpack":
        b_enc = find_bin(root_dir, "usr/bin/wavpack")
        b_dec = find_bin(root_dir, "usr/bin/wvunpack")
        if b_enc and b_dec:
            wavf = ensure_wav(bench_tmp, duration_s=10)
            cmd = f'for i in 1 2 3; do "{b_enc}" -q -h -y "{wavf}" -o "{bench_tmp}/t.wv" && "{b_dec}" -q -y "{bench_tmp}/t.wv" -o "{bench_tmp}/out.wav"; done && cmp -s "{wavf}" "{bench_tmp}/out.wav"'
    elif pkg == "lame":
        b = find_bin(root_dir, "usr/bin/lame")
        if b:
            wavf = ensure_wav(bench_tmp, duration_s=10)
            cmd = f'"{b}" --silent -V 2 "{wavf}" "{bench_tmp}/t.mp3"'
    elif pkg == "ffmpeg":
        b = find_bin(root_dir, "usr/bin/ffmpeg")
        if b:
            cmd = f'"{b}" -y -loglevel error -f lavfi -i testsrc2=size=1280x720:rate=30:duration=4 -c:v libx264 -preset fast "{bench_tmp}/t.mp4" && "{b}" -y -loglevel error -i "{bench_tmp}/t.mp4" -f null -'
    elif pkg == "x264":
        b = find_bin(root_dir, "usr/bin/x264")
        if b:
            y4m = ensure_y4m(bench_tmp, frames=45)
            cmd = f'"{b}" --quiet --preset medium --threads 2 -o "{bench_tmp}/out.264" "{y4m}"'
    elif pkg == "x265":
        b = find_bin(root_dir, "usr/bin/x265")
        if b:
            y4m = ensure_y4m(bench_tmp, frames=40)
            cmd = f'"{b}" --log-level none --preset fast --pools 2 --y4m -o "{bench_tmp}/out.265" "{y4m}"'
    elif pkg == "aom":
        b_enc = find_bin(root_dir, "usr/bin/aomenc")
        b_dec = find_bin(root_dir, "usr/bin/aomdec")
        if b_enc and b_dec:
            y4m = ensure_y4m(bench_tmp, frames=25)
            cmd = f'"{b_enc}" --quiet --cpu-used=6 --threads=2 --limit=25 -o "{bench_tmp}/out.ivf" "{y4m}" && "{b_dec}" -o /dev/null "{bench_tmp}/out.ivf"'
    elif pkg == "svt-av1":
        b = find_bin(root_dir, "usr/bin/SvtAv1EncApp")
        if b:
            y4m = ensure_y4m(bench_tmp, frames=45)
            cmd = f'"{b}" -i "{y4m}" --preset 10 -n 45 --lp 2 -b "{bench_tmp}/out.ivf" >/dev/null 2>&1'
    elif pkg == "libvpx":
        b_enc = find_bin(root_dir, "usr/bin/vpxenc")
        b_dec = find_bin(root_dir, "usr/bin/vpxdec")
        if b_enc and b_dec:
            y4m = ensure_y4m(bench_tmp, frames=35)
            cmd = f'"{b_enc}" --quiet --codec=vp9 --cpu-used=6 --threads=2 --limit=35 -o "{bench_tmp}/out.webm" "{y4m}" && "{b_dec}" -o /dev/null "{bench_tmp}/out.webm"'
    elif pkg == "libwebp":
        cwebp = find_bin(root_dir, "usr/bin/cwebp")
        dwebp = find_bin(root_dir, "usr/bin/dwebp")
        if cwebp and dwebp:
            ppm = ensure_ppm(bench_tmp)
            cmd = f'for i in 1 2 3 4 5 6; do "{cwebp}" -quiet -q 80 "{ppm}" -o "{bench_tmp}/t.webp" && "{dwebp}" -quiet "{bench_tmp}/t.webp" -ppm -o "{bench_tmp}/out.ppm"; done'
    elif pkg == "libjpeg-turbo":
        cjpeg = find_bin(root_dir, "usr/bin/cjpeg")
        djpeg = find_bin(root_dir, "usr/bin/djpeg")
        if cjpeg and djpeg:
            ppm = ensure_ppm(bench_tmp)
            cmd = f'for i in $(seq 1 12); do "{cjpeg}" -quality 85 "{ppm}" > "{bench_tmp}/t.jpg" && "{djpeg}" "{bench_tmp}/t.jpg" > "{bench_tmp}/out.ppm"; done'
    elif pkg == "openjpeg2":
        cjp2 = find_bin(root_dir, "usr/bin/opj_compress")
        djp2 = find_bin(root_dir, "usr/bin/opj_decompress")
        if cjp2 and djp2:
            ppm = ensure_ppm(bench_tmp)
            cmd = f'for i in 1 2 3; do "{cjp2}" -i "{ppm}" -o "{bench_tmp}/t.jp2" >/dev/null 2>&1 && "{djp2}" -i "{bench_tmp}/t.jp2" -o "{bench_tmp}/out.ppm" >/dev/null 2>&1; done'
    elif pkg == "tiff":
        b = find_bin(root_dir, "usr/bin/tiffcp")
        if b:
            tif_in = os.path.join(bench_tmp, "in.tif")
            if not os.path.exists(tif_in) and shutil.which("ffmpeg"):
                ppm = ensure_ppm(bench_tmp)
                run_cmd(["ffmpeg", "-y", "-loglevel", "error", "-i", ppm, tif_in], timeout=30)
            if os.path.exists(tif_in):
                cmd = f'for i in 1 2 3 4; do "{b}" -c deflate "{tif_in}" "{bench_tmp}/t_def.tif" && "{b}" -c lzw "{bench_tmp}/t_def.tif" "{bench_tmp}/t_lzw.tif" && "{b}" -c none "{bench_tmp}/t_lzw.tif" "{bench_tmp}/t_raw.tif"; done'
    elif pkg == "imagemagick":
        b = find_bin(root_dir, "usr/bin/magick", "usr/bin/convert", "usr/bin/convert-im7.q16", "usr/bin/convert-im6.q16")
        if b:
            ppm = ensure_ppm(bench_tmp)
            cmd = f'for i in 1 2; do "{b}" "{ppm}" -resize 1400x1400 -gaussian-blur 0x1.5 -unsharp 0x1 "{bench_tmp}/out.png" && "{b}" "{bench_tmp}/out.png" -quality 85 "{bench_tmp}/out.jpg"; done'
    elif pkg == "spirv-tools":
        b_as = find_bin(root_dir, "usr/bin/spirv-as")
        b_opt = find_bin(root_dir, "usr/bin/spirv-opt")
        b_val = find_bin(root_dir, "usr/bin/spirv-val")
        if b_as and b_opt and b_val:
            spv_asm = os.path.join(bench_tmp, "shader.spvasm")
            if not os.path.exists(spv_asm):
                lines = [
                    "OpCapability Shader",
                    "OpMemoryModel Logical GLSL450",
                    'OpEntryPoint GLCompute %main "main"',
                    "OpExecutionMode %main LocalSize 64 1 1",
                    "%void = OpTypeVoid",
                    "%fn = OpTypeFunction %void",
                    "%f32 = OpTypeFloat 32",
                    "%c1 = OpConstant %f32 1.5",
                    "%c2 = OpConstant %f32 2.25",
                    "%main = OpFunction %void None %fn",
                    "%entry = OpLabel",
                    "%v0 = OpFAdd %f32 %c1 %c2",
                ]
                for i in range(1, 250):
                    op = "OpFMul" if (i % 2) else "OpFAdd"
                    lines.append(f"%v{i} = {op} %f32 %v{i-1} %c1")
                lines += ["OpReturn", "OpFunctionEnd"]
                with open(spv_asm, "w", encoding="utf-8") as sf:
                    sf.write("\n".join(lines) + "\n")
            cmd = f'for i in $(seq 1 25); do "{b_as}" "{spv_asm}" -o "{bench_tmp}/s.spv" && "{b_opt}" -O "{bench_tmp}/s.spv" -o "{bench_tmp}/s_opt.spv" && "{b_val}" "{bench_tmp}/s_opt.spv"; done'
    elif pkg == "python3.13":
        b = find_bin(root_dir, "usr/bin/python3.13")
        if b:
            cmd = (
                f'"{b}" -c \'import json,re,zlib,sqlite3; '
                f'd=[{{"k":i,"v":"abc_"+str(i)}} for i in range(50000)]; '
                f's=json.dumps(d); d2=json.loads(s); '
                f'c=zlib.compress(s.encode()); assert zlib.decompress(c)==s.encode(); '
                f'assert len(re.findall(r"abc_[0-9]+", s))==50000\''
            )
    elif pkg == "zlib":
        if has_shared_lib(root_dir, "libz.so*"):
            h = compile_c_harness(
                bench_tmp, "zlib_bench",
                '#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n#include <zlib.h>\n'
                'int main(int argc, char **argv){\n'
                '  FILE *f=fopen(argv[1],"rb"); if(!f) return 1;\n'
                '  fseek(f,0,SEEK_END); long n=ftell(f); fseek(f,0,SEEK_SET);\n'
                '  if(n>4*1024*1024) n=4*1024*1024;\n'
                '  Bytef *in=malloc(n); fread(in,1,n,f); fclose(f);\n'
                '  uLongf cn=compressBound(n); Bytef *c=malloc(cn), *out=malloc(n);\n'
                '  for(int r=0;r<4;r++){\n'
                '    uLongf cl=cn; if(compress2(c,&cl,in,n,6)!=Z_OK) return 2;\n'
                '    uLongf ol=n; if(uncompress(out,&ol,c,cl)!=Z_OK || ol!=(uLongf)n) return 3;\n'
                '  }\n'
                '  return memcmp(in,out,n)==0 ? 0 : 4;\n}\n',
                extra_flags=["-lz"],
            )
            if h:
                cmd = f'"{h}" "{corpus}"'
    elif pkg == "cairo":
        if has_shared_lib(root_dir, "libcairo.so*"):
            h = compile_c_harness(
                bench_tmp, "cairo_bench",
                '#include <cairo.h>\n#include <math.h>\n'
                'int main(void){\n'
                '  cairo_surface_t *s=cairo_image_surface_create(CAIRO_FORMAT_ARGB32,1024,1024);\n'
                '  cairo_t *cr=cairo_create(s);\n'
                '  for(int i=0;i<350;i++){\n'
                '    double a=i*0.09;\n'
                '    cairo_pattern_t *p=cairo_pattern_create_radial(512+200*cos(a),512+200*sin(a),10,512,512,420);\n'
                '    cairo_pattern_add_color_stop_rgba(p,0,0.9,0.2,0.3,0.45);\n'
                '    cairo_pattern_add_color_stop_rgba(p,1,0.1,0.4,0.8,0.25);\n'
                '    cairo_set_source(cr,p);\n'
                '    cairo_move_to(cr,100+(i*7)%800,100+(i*11)%800);\n'
                '    cairo_curve_to(cr,200,900,800,100,900-(i*5)%700,900-(i*3)%700);\n'
                '    cairo_line_to(cr,512,512); cairo_close_path(cr); cairo_fill(cr);\n'
                '    cairo_pattern_destroy(p);\n'
                '  }\n'
                '  cairo_surface_flush(s);\n'
                '  unsigned char *d=cairo_image_surface_get_data(s);\n'
                '  int ok = (d[0]+d[5000]+d[100000]) > 0;\n'
                '  cairo_destroy(cr); cairo_surface_destroy(s); return ok ? 0 : 1;\n}\n',
                pkg_config_libs=["cairo"], extra_flags=["-lm"],
            )
            if h:
                cmd = f'"{h}"'
    elif pkg == "freetype":
        font = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
        if has_shared_lib(root_dir, "libfreetype.so*") and os.path.isfile(font):
            h = compile_c_harness(
                bench_tmp, "ft_bench",
                '#include <ft2build.h>\n#include FT_FREETYPE_H\n'
                'int main(int argc, char **argv){\n'
                '  FT_Library lib; FT_Face face;\n'
                '  if(FT_Init_FreeType(&lib)) return 1;\n'
                '  if(FT_New_Face(lib, argv[1], 0, &face)) return 2;\n'
                '  unsigned long acc=0;\n'
                '  for(int r=0;r<12;r++){\n'
                '    for(int sz=10;sz<=46;sz+=3){\n'
                '      FT_Set_Pixel_Sizes(face,0,sz);\n'
                '      for(unsigned long ch=32;ch<250;ch++){\n'
                '        if(FT_Load_Char(face,ch,FT_LOAD_RENDER)==0)\n'
                '          acc += face->glyph->bitmap.width * face->glyph->bitmap.rows;\n'
                '      }\n'
                '    }\n'
                '  }\n'
                '  FT_Done_Face(face); FT_Done_FreeType(lib); return acc>1000 ? 0 : 3;\n}\n',
                pkg_config_libs=["freetype2"],
            )
            if h:
                cmd = f'"{h}" "{font}"'
    elif pkg == "glib2.0":
        if has_shared_lib(root_dir, "libglib-2.0.so*"):
            h = compile_c_harness(
                bench_tmp, "glib_bench",
                '#include <glib.h>\n#include <stdio.h>\n'
                'int main(void){\n'
                '  GHashTable *ht=g_hash_table_new_full(g_str_hash,g_str_equal,g_free,NULL);\n'
                '  for(int i=0;i<150000;i++){\n'
                '    gchar *k=g_strdup_printf("key_%d_%d",i%50000,i);\n'
                '    g_hash_table_insert(ht,k,GINT_TO_POINTER(i+1));\n'
                '  }\n'
                '  long sum=0;\n'
                '  for(int i=0;i<150000;i++){\n'
                '    gchar buf[64]; g_snprintf(buf,sizeof(buf),"key_%d_%d",i%50000,i);\n'
                '    sum += GPOINTER_TO_INT(g_hash_table_lookup(ht,buf));\n'
                '  }\n'
                '  GRegex *re=g_regex_new("([a-z]+)_([0-9]+)",0,0,NULL);\n'
                '  for(int i=0;i<40000;i++){\n'
                '    gchar *cf=g_utf8_casefold("LMDE7_CortexA76_Ümlaut_12345",-1);\n'
                '    if(g_regex_match(re,cf,0,NULL)) sum++;\n'
                '    g_free(cf);\n'
                '  }\n'
                '  g_regex_unref(re); g_hash_table_destroy(ht); return sum>0 ? 0 : 1;\n}\n',
                pkg_config_libs=["glib-2.0"],
            )
            if h:
                cmd = f'"{h}"'
    elif pkg == "fftw3":
        if has_shared_lib(root_dir, "libfftw3.so*"):
            h = compile_c_harness(
                bench_tmp, "fftw_bench",
                '#include <fftw3.h>\n#include <math.h>\n'
                'int main(void){\n'
                '  const int N=65536;\n'
                '  fftw_complex *in=fftw_alloc_complex(N), *out=fftw_alloc_complex(N);\n'
                '  for(int i=0;i<N;i++){ in[i][0]=sin(i*0.01); in[i][1]=cos(i*0.02); }\n'
                '  fftw_plan pf=fftw_plan_dft_1d(N,in,out,FFTW_FORWARD,FFTW_ESTIMATE);\n'
                '  fftw_plan pb=fftw_plan_dft_1d(N,out,in,FFTW_BACKWARD,FFTW_ESTIMATE);\n'
                '  for(int r=0;r<150;r++){ fftw_execute(pf); fftw_execute(pb); }\n'
                '  double chk=fabs(in[0][0])+fabs(in[100][1]);\n'
                '  fftw_destroy_plan(pf); fftw_destroy_plan(pb); fftw_free(in); fftw_free(out);\n'
                '  return chk>0.0 ? 0 : 1;\n}\n',
                pkg_config_libs=["fftw3"], extra_flags=["-lm"],
            )
            if h:
                cmd = f'"{h}"'
    elif pkg == "libsoxr":
        if has_shared_lib(root_dir, "libsoxr.so*"):
            h = compile_c_harness(
                bench_tmp, "soxr_bench",
                '#include <soxr.h>\n#include <stdlib.h>\n#include <math.h>\n'
                'int main(void){\n'
                '  size_t ilen=44100*8, olen=48000*8+1024;\n'
                '  float *in=malloc(ilen*2*sizeof(float)), *out=malloc(olen*2*sizeof(float));\n'
                '  for(size_t i=0;i<ilen;i++){ in[i*2]=sinf(i*0.03f); in[i*2+1]=cosf(i*0.05f); }\n'
                '  soxr_quality_spec_t q=soxr_quality_spec(SOXR_VHQ,0);\n'
                '  size_t odone=0;\n'
                '  for(int r=0;r<3;r++){\n'
                '    soxr_error_t e=soxr_oneshot(44100.0,48000.0,2,in,ilen,NULL,out,olen,&odone,NULL,&q,NULL);\n'
                '    if(e) return 1;\n'
                '  }\n'
                '  free(in); free(out); return odone>100000 ? 0 : 2;\n}\n',
                pkg_config_libs=["soxr"], extra_flags=["-lm"],
            )
            if h:
                cmd = f'"{h}"'
    elif pkg == "libimagequant":
        if has_shared_lib(root_dir, "libimagequant.so*"):
            h = compile_c_harness(
                bench_tmp, "liq_bench",
                '#include <libimagequant.h>\n#include <stdlib.h>\n'
                'int main(void){\n'
                '  int w=1024,h=1024;\n'
                '  unsigned char *rgba=malloc(w*h*4), *idx=malloc(w*h);\n'
                '  for(int y=0;y<h;y++) for(int x=0;x<w;x++){\n'
                '    int o=(y*w+x)*4; rgba[o]=(x*3+y)&255; rgba[o+1]=(x^y)&255; rgba[o+2]=(y*2)&255; rgba[o+3]=255;\n'
                '  }\n'
                '  for(int r=0;r<2;r++){\n'
                '    liq_attr *a=liq_attr_create();\n'
                '    liq_image *img=liq_image_create_rgba(a,rgba,w,h,0);\n'
                '    liq_result *res=NULL;\n'
                '    if(liq_image_quantize(img,a,&res)!=LIQ_OK) return 1;\n'
                '    liq_write_remapped_image(res,img,idx,w*h);\n'
                '    liq_result_destroy(res); liq_image_destroy(img); liq_attr_destroy(a);\n'
                '  }\n'
                '  free(rgba); free(idx); return 0;\n}\n',
                extra_flags=["-limagequant"],
            )
            if h:
                cmd = f'"{h}"'

    if not cmd:
        return False, False, None, "no-custom-bench"

    times = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        rc, out = run_cmd(cmd, env=env, timeout=180)
        dt = time.perf_counter() - t0
        if rc != 0:
            return True, False, None, f"bench-failed(rc={rc}): {out[-300:]}"
        times.append(dt)
    return True, True, round(statistics.median(times), 4), f"runs={[round(x,3) for x in times]}"


def create_clang_shim_dir(vdir):
    """
    Create a temporary PATH shim directory so even packages that hardcode `CC=gcc` or
    `aarch64-linux-gnu-gcc` in debian/rules compile with Clang 22, while dpkg-architecture
    queries (-dumpmachine, -print-multiarch) still delegate cleanly to /usr/bin/gcc.
    """
    shim_dir = os.path.join(vdir, "clang-bin")
    os.makedirs(shim_dir, exist_ok=True)
    marker = os.path.join(vdir, ".clang_invoked")
    c_shim = (
        "#!/bin/sh\n"
        'for a in "$@"; do\n'
        '  case "$a" in\n'
        '    -dumpmachine|-print-multiarch) exec /usr/bin/gcc "$@" ;;\n'
        f'    -c|-o) : > "{marker}" ;;\n'
        "  esac\n"
        "done\n"
        'exec /usr/local/bin/clang "$@"\n'
    )
    cxx_shim = (
        "#!/bin/sh\n"
        'for a in "$@"; do\n'
        '  case "$a" in\n'
        '    -dumpmachine|-print-multiarch) exec /usr/bin/g++ "$@" ;;\n'
        f'    -c|-o) : > "{marker}" ;;\n'
        "  esac\n"
        "done\n"
        'exec /usr/local/bin/clang++ "$@"\n'
    )
    clang_direct = (
        "#!/bin/sh\n"
        'for a in "$@"; do\n'
        '  case "$a" in\n'
        f'    -c|-o) : > "{marker}" ;;\n'
        "  esac\n"
        "done\n"
        'exec /usr/local/bin/clang "$@"\n'
    )
    clangxx_direct = (
        "#!/bin/sh\n"
        'for a in "$@"; do\n'
        '  case "$a" in\n'
        f'    -c|-o) : > "{marker}" ;;\n'
        "  esac\n"
        "done\n"
        'exec /usr/local/bin/clang++ "$@"\n'
    )
    for name in ("gcc", "cc", "aarch64-linux-gnu-gcc"):
        p = os.path.join(shim_dir, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(c_shim)
        os.chmod(p, 0o755)
    for name in ("g++", "c++", "aarch64-linux-gnu-g++"):
        p = os.path.join(shim_dir, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(cxx_shim)
        os.chmod(p, 0o755)
    for name, body in (("clang", clang_direct), ("clang++", clangxx_direct)):
        p = os.path.join(shim_dir, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(body)
        os.chmod(p, 0o755)
    for tool, target in (
        ("ar", "/usr/local/bin/llvm-ar"),
        ("aarch64-linux-gnu-ar", "/usr/local/bin/llvm-ar"),
        ("nm", "/usr/local/bin/llvm-nm"),
        ("aarch64-linux-gnu-nm", "/usr/local/bin/llvm-nm"),
        ("ranlib", "/usr/local/bin/llvm-ranlib"),
        ("aarch64-linux-gnu-ranlib", "/usr/local/bin/llvm-ranlib"),
    ):
        if os.path.exists(target):
            dst = os.path.join(shim_dir, tool)
            if os.path.lexists(dst):
                os.unlink(dst)
            os.symlink(target, dst)
    return shim_dir


def build_variant(pkg, src_dir_orig, variant, work_dir, pgo_dir=None, pgo_mode=None):
    """
    Build one candidate variant of pkg in a fresh copy of src_dir_orig.
    Uses builder-level DEB_*_STRIP / DEB_*_APPEND so debian/rules can NEVER overwrite our flags!
    """
    vid = variant["id"]
    vdir = os.path.join(work_dir, f"v_{vid}")
    if os.path.exists(vdir):
        shutil.rmtree(vdir)
    os.makedirs(vdir, exist_ok=True)
    src_copy = os.path.join(vdir, os.path.basename(src_dir_orig))
    cp_rc, cp_out = run_cmd(["cp", "-a", src_dir_orig, src_copy], timeout=120)
    if cp_rc != 0:
        return {"ok": False, "build_s": 0.0, "error": f"cp -a failed: {cp_out[-200:]}", "src_dir": src_copy, "vdir": vdir}

    env = os.environ.copy()
    # Ensure no stale MAINT vars interfere
    for k in list(env.keys()):
        if k.startswith("DEB_") and "_MAINT_" in k:
            env.pop(k, None)

    env["DEBIAN_FRONTEND"] = "noninteractive"
    env["FORCE_UNSAFE_CONFIGURE"] = "1"
    env["DPKG_GENSYMBOLS_CHECK_LEVEL"] = "0"
    nproc = str(os.cpu_count() or 4)
    env["DEB_BUILD_OPTIONS"] = f"nocheck parallel={nproc}"
    env["DEB_BUILD_PROFILES"] = "nocheck"
    if pkg == "python3.13":
        env["DEB_BUILD_OPTIONS"] = f"nocheck nobench parallel={nproc}"

    link_flags = LINK_FLAGS_4K if pkg == "systemd" else LINK_FLAGS_16K

    if variant["compiler"] == "clang":
        shim_dir = create_clang_shim_dir(vdir)
        env["PATH"] = f"{shim_dir}:{env.get('PATH', '/usr/local/bin:/usr/bin:/bin')}"
        env["CC"] = "clang"
        env["CXX"] = "clang++"
        env["AR"] = "llvm-ar"
        env["NM"] = "llvm-nm"
        env["RANLIB"] = "llvm-ranlib"
        opt_flags = CLANG_O3_FLAGS if variant["opt"] == "o3" else CLANG_O2_FLAGS
        if pkg == "jemalloc":
            opt_flags = opt_flags.replace("-fno-semantic-interposition", "")
        if variant.get("dsp_math"):
            opt_flags = f"{opt_flags} {DSP_MATH_FLAGS}"
        lto_flags = CLANG_LTO_FLAGS if variant["lto"] else ""
        ld_extra = f"{CLANG_LLD_LTO_FLAGS} " if variant["lto"] else ""
        pgo_c = ""
        pgo_l = ""
        if pgo_dir and pgo_mode == "generate":
            pgo_c = f"-fprofile-generate={pgo_dir}"
            pgo_l = f"-fprofile-generate={pgo_dir}"
        elif pgo_dir and pgo_mode == "use":
            pgo_file = os.path.join(pgo_dir, "merged.profdata")
            pgo_c = f"-fprofile-use={pgo_file} -Wno-profile-instr-unprofiled -Wno-profile-instr-out-of-date"
            pgo_l = ""
        cflags = f"{CLANG_ARCH_FLAGS} {opt_flags} {lto_flags} {pgo_c}".strip()
        ldflags = f"{ld_extra}{lto_flags} {link_flags} {pgo_l}".strip()
    else:
        opt_flags = GCC_O3_FLAGS if variant["opt"] == "o3" else GCC_O2_FLAGS
        if pkg == "jemalloc":
            opt_flags = opt_flags.replace("-fno-semantic-interposition", "")
        if pkg == "libgcrypt20":
            opt_flags = "-fomit-frame-pointer -g0"
        if variant.get("dsp_math"):
            opt_flags = f"{opt_flags} {DSP_MATH_FLAGS}"
        lto_flags = GCC_LTO_FLAGS if variant["lto"] else ""
        pgo_c = ""
        pgo_l = ""
        if pgo_dir and pgo_mode == "generate":
            pgo_c = f"-fprofile-generate={pgo_dir}"
            pgo_l = f"-fprofile-generate={pgo_dir}"
        elif pgo_dir and pgo_mode == "use":
            pgo_c = f"-fprofile-use={pgo_dir} -fprofile-correction -Wno-error=missing-profile"
            pgo_l = f"-fprofile-use={pgo_dir} -fprofile-correction"
        cflags = f"{ARCH_FLAGS} {opt_flags} {lto_flags} {pgo_c}".strip()
        ldflags = f"{lto_flags} {link_flags} {pgo_l}".strip()

    # CRITICAL: Builder-level DEB_*_STRIP / DEB_*_APPEND are NEVER overwritten by debian/rules!
    strip_val = "-g -mbranch-protection=standard" if pkg == "libgcrypt20" else STRIP_FLAGS
    env["DEB_CFLAGS_STRIP"] = strip_val
    env["DEB_CXXFLAGS_STRIP"] = strip_val
    env["DEB_CFLAGS_APPEND"] = cflags
    env["DEB_CXXFLAGS_APPEND"] = cflags
    env["DEB_LDFLAGS_APPEND"] = ldflags

    build_mode = "-B" if pkg == "xz-utils" else "-b"
    t0 = time.perf_counter()
    rc, out = run_cmd(["dpkg-buildpackage", "-us", "-uc", build_mode, f"-j{nproc}"], cwd=src_copy, env=env, timeout=1200)
    dt = round(time.perf_counter() - t0, 1)

    if rc != 0:
        return {"ok": False, "build_s": dt, "error": out[-500:], "src_dir": src_copy, "vdir": vdir}

    debs = sorted(glob.glob(os.path.join(vdir, "*.deb")))
    if not debs:
        return {"ok": False, "build_s": dt, "error": "no .deb produced", "src_dir": src_copy, "vdir": vdir}

    root_dir = os.path.join(vdir, "root")
    extract_debs(debs, root_dir)
    text_kb = measure_elf_text_kb(root_dir)

    if variant["compiler"] == "clang" and text_kb > 0:
        if not verify_clang_build(src_copy, vdir):
            return {
                "ok": False,
                "build_s": dt,
                "error": "build ignored clang (no clang/LLVM bitcode in .o files)",
                "src_dir": src_copy,
                "vdir": vdir,
            }

    return {
        "ok": True,
        "build_s": dt,
        "debs": debs,
        "root_dir": root_dir,
        "text_kb": text_kb,
        "src_dir": src_copy,
        "vdir": vdir,
        "env": env,
    }


def find_out_of_tree_builddirs(src_dir):
    found = []
    candidates = []
    for pat in ("obj-*", "build", "build-*", "_build", "debian/build", "debian/build-*"):
        candidates.extend(sorted(glob.glob(os.path.join(src_dir, pat))))
    seen = set()
    for p in candidates:
        if not os.path.isdir(p):
            continue
        rel = os.path.relpath(p, src_dir)
        if rel in seen:
            continue
        if any(os.path.isfile(os.path.join(p, marker)) for marker in ("Makefile", "makefile", "GNUmakefile", "build.ninja", "CTestTestfile.cmake")):
            seen.add(rel)
            found.append(rel)
    return found


def run_testsuite_timing(src_dir, env, test_cmd=None, lib_root_override=None, repeats=2, extra_env=None, warmup=True):
    cmd = test_cmd or ["dh_auto_test"]
    test_env = env.copy()
    if extra_env:
        test_env.update(extra_env)
    test_env["DEB_BUILD_OPTIONS"] = f"parallel={os.cpu_count() or 4}"
    test_env.pop("DEB_BUILD_PROFILES", None)
    if lib_root_override:
        ov = build_env_for_root(lib_root_override)
        if "LD_LIBRARY_PATH" in ov:
            test_env["LD_LIBRARY_PATH"] = ov["LD_LIBRARY_PATH"]
    if warmup:
        rc, _ = run_cmd(cmd, cwd=src_dir, env=test_env, timeout=120)
        if rc != 0:
            return False, None
    times = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        rc, _ = run_cmd(cmd, cwd=src_dir, env=test_env, timeout=90)
        dt = time.perf_counter() - t0
        if rc != 0:
            return False, None
        times.append(dt)
        if dt > 25:
            break
    return True, round(statistics.median(times), 4)


def detect_working_testsuite(src_dir, env):
    cmds = [["dh_auto_test"]]
    for rel_bd in find_out_of_tree_builddirs(src_dir):
        cmds.append(["dh_auto_test", f"--builddirectory={rel_bd}"])
    for cmd in cmds:
        test_env = env.copy()
        test_env["DEB_BUILD_OPTIONS"] = f"parallel={os.cpu_count() or 4}"
        test_env.pop("DEB_BUILD_PROFILES", None)
        t0 = time.perf_counter()
        rc, _ = run_cmd(cmd, cwd=src_dir, env=test_env, timeout=120)
        w_dt = time.perf_counter() - t0
        if rc != 0 or w_dt < 0.15:
            continue
        t1 = time.perf_counter()
        rc2, _ = run_cmd(cmd, cwd=src_dir, env=test_env, timeout=90)
        e_dt = time.perf_counter() - t1
        if rc2 == 0 and e_dt >= 0.15:
            return cmd, round(e_dt, 4)
    return None, None


def autotune_package(pkg, work_root, heartbeat_cb=None):
    log(f"================ AUTOTUNE: {pkg} (free disk: {free_disk_gb()} GB) ================")
    work_dir = os.path.join(work_root, pkg)
    if os.path.exists(work_dir):
        shutil.rmtree(work_dir)
    os.makedirs(work_dir, exist_ok=True)
    os.chmod(work_dir, 0o755)

    src_name, up_ver, is_mint, bin_pkgs = get_source_info(pkg)
    if not up_ver:
        log(f"❌ {pkg}: could not resolve source version via apt-cache showsrc")
        return {
            "source": src_name,
            "version": "",
            "mandatory_arm64": is_mint,
            "method": "none",
            "recommendation": "failed",
            "error": "source not found",
            "candidates": {},
        }

    src_base = os.path.join(work_dir, "src")
    os.makedirs(src_base, exist_ok=True)
    rc, out = run_cmd(["apt-get", "source", f"{src_name}={up_ver}"], cwd=src_base, timeout=180)
    if rc != 0:
        rc, out = run_cmd(["apt-get", "source", pkg], cwd=src_base, timeout=180)
    if rc != 0:
        return {
            "source": src_name,
            "version": up_ver,
            "mandatory_arm64": is_mint,
            "method": "none",
            "recommendation": "failed",
            "error": f"apt-get source failed: {out[-300:]}",
            "candidates": {},
        }

    src_dirs = [os.path.join(src_base, d) for d in os.listdir(src_base) if os.path.isdir(os.path.join(src_base, d))]
    if not src_dirs:
        return {"source": src_name, "version": up_ver, "mandatory_arm64": is_mint, "method": "none", "recommendation": "failed", "error": "no extracted src dir", "candidates": {}}
    src_dir = src_dirs[0]

    if pkg == "qpdf" and os.path.isfile(os.path.join(src_dir, "libqpdf/libqpdf.pc.in")):
        run_cmd(["sed", "-i", "s/@CRYPTO_PKG@//g", "libqpdf/libqpdf.pc.in"], cwd=src_dir)

    rc, out = run_cmd(["apt-get", "build-dep", "-y", "--allow-downgrades", "-P", "nocheck", "./"], cwd=src_dir, timeout=360)
    if rc != 0:
        rc, out = run_cmd(["apt-get", "build-dep", "-y", "--allow-downgrades", "-t", "trixie-backports", "-P", "nocheck", "./"], cwd=src_dir, timeout=360)
    run_cmd(["apt-get", "clean"], timeout=30)
    if rc != 0:
        shutil.rmtree(work_dir, ignore_errors=True)
        return {"source": src_name, "version": up_ver, "mandatory_arm64": is_mint, "method": "none", "recommendation": "failed", "error": f"build-dep failed: {out[-300:]}", "candidates": {}}

    candidates_out = {}

    # 1. Baseline A: Official Stock Debian / Pi OS arm64 binaries (exact upstream version, never backports)
    stock_root = None
    stock_text_kb = 0.0
    if not is_mint and bin_pkgs:
        stock_root, stock_text_kb = download_stock_binaries(bin_pkgs, work_dir, target_ver=up_ver)
        if stock_root:
            has_cb, cb_ok, cb_med, cb_det = run_custom_benchmark(pkg, stock_root, work_dir)
            candidates_out["0_stock"] = {
                "id": "0_stock",
                "ok": True if (not has_cb or cb_ok) else False,
                "text_kb": stock_text_kb,
                "median_s": cb_med if (has_cb and cb_ok) else None,
                "detail": cb_det,
            }
            log(f"  📦 0_stock: text={stock_text_kb}KB bench={cb_med}s ({cb_det})")

    # 1b. Baseline B: Currently published LMDE (+pi5 / +pi5r*) arm64 binaries from gamingtux.github.io
    current_root = None
    if bin_pkgs:
        current_root, current_text_kb, current_ver = download_current_lmde_binaries(bin_pkgs, work_dir)
        if current_root:
            has_cb, cb_ok, cb_med, cb_det = run_custom_benchmark(pkg, current_root, work_dir)
            candidates_out["0_current"] = {
                "id": "0_current",
                "version": current_ver,
                "ok": True if (not has_cb or cb_ok) else False,
                "text_kb": current_text_kb,
                "median_s": cb_med if (has_cb and cb_ok) else None,
                "detail": cb_det,
            }
            log(f"  📌 0_current ({current_ver}): text={current_text_kb}KB bench={cb_med}s ({cb_det})")

    # 2. Build GCC candidates (with automatic non-LTO fallback if LTO fails)
    gcc_specs = [
        {"id": "gcc_o2_lto", "compiler": "gcc", "opt": "o2", "lto": True, "pgo": "none", "dsp_math": False},
        {"id": "gcc_o3_lto", "compiler": "gcc", "opt": "o3", "lto": True, "pgo": "none", "dsp_math": False},
    ]
    if pkg in FAST_MATH_DSP_PKGS:
        gcc_specs.append({"id": "gcc_o3_lto_dsp", "compiler": "gcc", "opt": "o3", "lto": True, "pgo": "none", "dsp_math": True})
    built_artifacts = {}

    for spec in gcc_specs:
        if heartbeat_cb:
            heartbeat_cb()
        res = build_variant(pkg, src_dir, spec, work_dir)
        if not res["ok"]:
            log(f"  ⚠️ {spec['id']} failed ({res['build_s']}s) -> retrying without LTO")
            shutil.rmtree(res.get("vdir", ""), ignore_errors=True)
            fb = dict(spec, id=spec["id"].replace("_lto", ""), lto=False)
            res = build_variant(pkg, src_dir, fb, work_dir)
            spec = fb
        if res["ok"]:
            built_artifacts[spec["id"]] = (spec, res)
            log(f"  ✅ {spec['id']} built in {res['build_s']}s (text={res['text_kb']}KB)")
        else:
            shutil.rmtree(res.get("vdir", ""), ignore_errors=True)
            candidates_out[spec["id"]] = {"id": spec["id"], "ok": False, "build_s": res["build_s"], "error": res.get("error", "")[-200:]}
            log(f"  ❌ {spec['id']} failed")

    # 3. Build Clang 22 ThinLTO candidates (with real PATH shim + .comment verification)
    if pkg not in SKIP_CLANG_PKGS:
        clang_specs = [
            {"id": "clang_o2_thinlto", "compiler": "clang", "opt": "o2", "lto": True, "pgo": "none", "dsp_math": False},
            {"id": "clang_o3_thinlto", "compiler": "clang", "opt": "o3", "lto": True, "pgo": "none", "dsp_math": False},
        ]
        if pkg in FAST_MATH_DSP_PKGS:
            clang_specs.append({"id": "clang_o3_thinlto_dsp", "compiler": "clang", "opt": "o3", "lto": True, "pgo": "none", "dsp_math": True})
        clang_ignored = False
        for cspec in clang_specs:
            if clang_ignored:
                break
            if heartbeat_cb:
                heartbeat_cb()
            res = build_variant(pkg, src_dir, cspec, work_dir)
            if not res["ok"] and "ignored clang" in res.get("error", ""):
                clang_ignored = True
                shutil.rmtree(res.get("vdir", ""), ignore_errors=True)
                candidates_out[cspec["id"]] = {"id": cspec["id"], "ok": False, "build_s": res["build_s"], "error": res["error"]}
                log(f"  ⚠️ {pkg} ignored Clang compiler -> skipping remaining Clang variants")
                break
            if not res["ok"]:
                shutil.rmtree(res.get("vdir", ""), ignore_errors=True)
                fb = dict(cspec, id=cspec["id"].replace("_thinlto", ""), lto=False)
                res = build_variant(pkg, src_dir, fb, work_dir)
                cspec = fb
            if res["ok"]:
                built_artifacts[cspec["id"]] = (cspec, res)
                log(f"  ✅ {cspec['id']} built in {res['build_s']}s (text={res['text_kb']}KB)")
            else:
                shutil.rmtree(res.get("vdir", ""), ignore_errors=True)
                candidates_out[cspec["id"]] = {"id": cspec["id"], "ok": False, "build_s": res["build_s"], "error": res.get("error", "")[-160:]}
                log(f"  ⚠️ {cspec['id']} not compatible with clang (skipped)")

    # 4. Evaluate candidates (Tier 1: Custom Bench -> Tier 2: Upstream Testsuite -> Tier 3: Build+Size)
    method = "build+size"
    first_check_custom = None
    for vid, (spec, res) in built_artifacts.items():
        has_cb, cb_ok, cb_med, cb_det = run_custom_benchmark(pkg, res["root_dir"], work_dir)
        if has_cb:
            first_check_custom = True
            method = "custom-bench"
            candidates_out[vid] = {
                **spec,
                "ok": cb_ok,
                "build_s": res["build_s"],
                "text_kb": res["text_kb"],
                "median_s": cb_med,
                "detail": cb_det,
            }
            log(f"  ⏱️ {vid}: median={cb_med}s text={res['text_kb']}KB ok={cb_ok}")
        else:
            first_check_custom = False
            break

    # Tier 2: Upstream dh_auto_test
    testsuite_cmd = None
    if first_check_custom is False and built_artifacts and pkg not in SKIP_PGO_PKGS:
        first_vid = next(iter(built_artifacts))
        _, first_res = built_artifacts[first_vid]
        testsuite_cmd, probe_med = detect_working_testsuite(first_res["src_dir"], first_res["env"])
        if testsuite_cmd and probe_med is not None:
            method = "testsuite"
            log(f"  🧪 Detected testsuite: {' '.join(testsuite_cmd)} (probe={probe_med}s)")
            if stock_root and "0_stock" in candidates_out:
                s_ok, s_med = run_testsuite_timing(
                    first_res["src_dir"], first_res["env"], test_cmd=testsuite_cmd,
                    lib_root_override=stock_root, repeats=2, warmup=False,
                )
                if s_ok and s_med is not None:
                    candidates_out["0_stock"]["median_s"] = s_med
                    candidates_out["0_stock"]["detail"] = "testsuite-ld-override"
                    log(f"  ⏱️ 0_stock (testsuite): median={s_med}s")
            if current_root and "0_current" in candidates_out:
                c_ok, c_med = run_testsuite_timing(
                    first_res["src_dir"], first_res["env"], test_cmd=testsuite_cmd,
                    lib_root_override=current_root, repeats=2, warmup=False,
                )
                if c_ok and c_med is not None:
                    candidates_out["0_current"]["median_s"] = c_med
                    candidates_out["0_current"]["detail"] = "testsuite-ld-override"
                    log(f"  ⏱️ 0_current (testsuite): median={c_med}s")

            for vid, (spec, res) in built_artifacts.items():
                t_ok, t_med = run_testsuite_timing(
                    res["src_dir"], res["env"], test_cmd=testsuite_cmd,
                    repeats=2, warmup=(vid != first_vid),
                )
                candidates_out[vid] = {
                    **spec,
                    "ok": t_ok,
                    "build_s": res["build_s"],
                    "text_kb": res["text_kb"],
                    "median_s": t_med,
                    "detail": " ".join(testsuite_cmd),
                }
                log(f"  ⏱️ {vid} (testsuite): median={t_med}s text={res['text_kb']}KB ok={t_ok}")

    # Free variant build dirs once timed before running PGO (huge disk savings for big packages!)
    for _, (_, res) in built_artifacts.items():
        shutil.rmtree(res.get("vdir", ""), ignore_errors=True)

    # Tier 3 fallback: build+size
    if method == "build+size":
        for vid, (spec, res) in built_artifacts.items():
            candidates_out[vid] = {
                **spec,
                "ok": True,
                "build_s": res["build_s"],
                "text_kb": res["text_kb"],
                "median_s": None,
                "detail": "build+size",
            }

    # 5a. 2-Pass GCC PGO on top of best GCC candidate
    gcc_ok = [c for k, c in candidates_out.items() if k.startswith("gcc_") and c.get("ok")]
    if gcc_ok and method in ("custom-bench", "testsuite") and pkg not in SKIP_PGO_PKGS:
        best_gcc = min(gcc_ok, key=lambda c: (c["median_s"] if c.get("median_s") is not None else 999999, c.get("text_kb", 999999)))
        pgo_dir = os.path.join(work_dir, "pgo_gcc")
        os.makedirs(pgo_dir, exist_ok=True)
        os.chmod(pgo_dir, 0o777)
        pgo_spec = dict(best_gcc, id=f"{best_gcc['id']}_pgo", pgo="custom" if method == "custom-bench" else "check")
        log(f"  🎯 Testing 2-Pass GCC PGO on top of {best_gcc['id']} ({pgo_spec['pgo']})...")
        if heartbeat_cb:
            heartbeat_cb()
        gen_res = build_variant(pkg, src_dir, dict(pgo_spec, id="pgo_gcc_gen"), work_dir, pgo_dir=pgo_dir, pgo_mode="generate")
        if gen_res["ok"]:
            if method == "custom-bench":
                _, g_ok, _, _ = run_custom_benchmark(pkg, gen_res["root_dir"], work_dir, repeats=1)
            else:
                g_ok, _ = run_testsuite_timing(gen_res["src_dir"], gen_res["env"], test_cmd=testsuite_cmd, repeats=1, warmup=False)
            shutil.rmtree(gen_res.get("vdir", ""), ignore_errors=True)
            gcda_files = glob.glob(os.path.join(pgo_dir, "**", "*.gcda"), recursive=True)
            if g_ok and gcda_files:
                use_res = build_variant(pkg, src_dir, pgo_spec, work_dir, pgo_dir=pgo_dir, pgo_mode="use")
                if use_res["ok"]:
                    if method == "custom-bench":
                        _, p_ok, p_med, p_det = run_custom_benchmark(pkg, use_res["root_dir"], work_dir)
                    else:
                        p_ok, p_med = run_testsuite_timing(use_res["src_dir"], use_res["env"], test_cmd=testsuite_cmd, repeats=2, warmup=True)
                        p_det = " ".join(testsuite_cmd or ["dh_auto_test"])
                    candidates_out[pgo_spec["id"]] = {
                        "id": pgo_spec["id"],
                        "compiler": pgo_spec["compiler"],
                        "opt": pgo_spec["opt"],
                        "lto": pgo_spec["lto"],
                        "pgo": pgo_spec["pgo"],
                        "dsp_math": bool(pgo_spec.get("dsp_math", False)),
                        "ok": p_ok,
                        "build_s": use_res["build_s"],
                        "text_kb": use_res["text_kb"],
                        "median_s": p_med,
                        "detail": f"pgo({len(gcda_files)} gcda) {p_det}",
                    }
                    log(f"  ✨ {pgo_spec['id']}: median={p_med}s text={use_res['text_kb']}KB ok={p_ok}")
                shutil.rmtree(use_res.get("vdir", ""), ignore_errors=True)
        else:
            shutil.rmtree(gen_res.get("vdir", ""), ignore_errors=True)

    # 5b. 2-Pass Clang 22 PGO on top of best Clang candidate
    clang_ok = [c for k, c in candidates_out.items() if k.startswith("clang_") and c.get("ok")]
    if clang_ok and method in ("custom-bench", "testsuite") and pkg not in SKIP_PGO_PKGS and shutil.which("llvm-profdata"):
        best_clang = min(clang_ok, key=lambda c: (c["median_s"] if c.get("median_s") is not None else 999999, c.get("text_kb", 999999)))
        pgo_clang_dir = os.path.join(work_dir, "pgo_clang")
        os.makedirs(pgo_clang_dir, exist_ok=True)
        os.chmod(pgo_clang_dir, 0o777)
        cpgo_spec = dict(best_clang, id=f"{best_clang['id']}_pgo", pgo="custom" if method == "custom-bench" else "check")
        log(f"  🎯 Testing 2-Pass Clang PGO on top of {best_clang['id']} ({cpgo_spec['pgo']})...")
        if heartbeat_cb:
            heartbeat_cb()
        cgen_res = build_variant(pkg, src_dir, dict(cpgo_spec, id="pgo_clang_gen"), work_dir, pgo_dir=pgo_clang_dir, pgo_mode="generate")
        if cgen_res["ok"]:
            prof_env = {"LLVM_PROFILE_FILE": os.path.join(pgo_clang_dir, "prof_%p_%m.profraw")}
            if method == "custom-bench":
                _, c_ok, _, _ = run_custom_benchmark(pkg, cgen_res["root_dir"], work_dir, repeats=1, extra_env=prof_env)
            else:
                c_ok, _ = run_testsuite_timing(cgen_res["src_dir"], cgen_res["env"], test_cmd=testsuite_cmd, repeats=1, extra_env=prof_env, warmup=False)
            shutil.rmtree(cgen_res.get("vdir", ""), ignore_errors=True)
            profraw_files = glob.glob(os.path.join(pgo_clang_dir, "**", "*.profraw"), recursive=True)
            if c_ok and profraw_files:
                merged_prof = os.path.join(pgo_clang_dir, "merged.profdata")
                m_rc, m_out = run_cmd(["llvm-profdata", "merge", "-output", merged_prof, *profraw_files], timeout=120)
                if m_rc == 0 and os.path.isfile(merged_prof) and os.path.getsize(merged_prof) > 0:
                    cuse_res = build_variant(pkg, src_dir, cpgo_spec, work_dir, pgo_dir=pgo_clang_dir, pgo_mode="use")
                    if cuse_res["ok"]:
                        if method == "custom-bench":
                            _, cp_ok, cp_med, cp_det = run_custom_benchmark(pkg, cuse_res["root_dir"], work_dir)
                        else:
                            cp_ok, cp_med = run_testsuite_timing(cuse_res["src_dir"], cuse_res["env"], test_cmd=testsuite_cmd, repeats=2, warmup=True)
                            cp_det = " ".join(testsuite_cmd or ["dh_auto_test"])
                        candidates_out[cpgo_spec["id"]] = {
                            "id": cpgo_spec["id"],
                            "compiler": cpgo_spec["compiler"],
                            "opt": cpgo_spec["opt"],
                            "lto": cpgo_spec["lto"],
                            "pgo": cpgo_spec["pgo"],
                            "dsp_math": bool(cpgo_spec.get("dsp_math", False)),
                            "ok": cp_ok,
                            "build_s": cuse_res["build_s"],
                            "text_kb": cuse_res["text_kb"],
                            "median_s": cp_med,
                            "detail": f"clang-pgo({len(profraw_files)} profraw) {cp_det}",
                        }
                        log(f"  ✨ {cpgo_spec['id']}: median={cp_med}s text={cuse_res['text_kb']}KB ok={cp_ok}")
                    shutil.rmtree(cuse_res.get("vdir", ""), ignore_errors=True)
                else:
                    log(f"  ⚠️ llvm-profdata merge failed: {m_out[-200:]}")
            else:
                log(f"  ⚠️ Clang PGO generated no .profraw files for {pkg}")
        else:
            shutil.rmtree(cgen_res.get("vdir", ""), ignore_errors=True)
            log(f"  ⚠️ Clang PGO generate build failed for {pkg} (skipped)")

    # 6. Select Winner (speed first, 1.5% L1i .text tiebreaker!)
    valid_built = [c for k, c in candidates_out.items() if k not in ("0_stock", "0_current") and c.get("ok")]
    if not valid_built:
        shutil.rmtree(work_dir, ignore_errors=True)
        return {
            "source": src_name,
            "version": up_ver,
            "mandatory_arm64": is_mint,
            "method": method,
            "recommendation": "failed",
            "winner": None,
            "candidates": candidates_out,
        }

    if method in ("custom-bench", "testsuite"):
        timed = [c for c in valid_built if isinstance(c.get("median_s"), (int, float))]
        best_time = min(c["median_s"] for c in timed)
        near_best = [c for c in timed if c["median_s"] <= best_time * 1.015]
        winner = min(near_best, key=lambda c: (c.get("text_kb", 999999), 0 if c.get("compiler") == "gcc" else 1, c["median_s"]))
    else:
        winner = min(valid_built, key=lambda c: (0 if c.get("lto") else 1, c.get("text_kb", 999999), 0 if c.get("compiler") == "gcc" else 1))

    stock_cand = candidates_out.get("0_stock")
    speedup_pct = None
    if stock_cand and isinstance(stock_cand.get("median_s"), (int, float)) and isinstance(winner.get("median_s"), (int, float)) and winner["median_s"] > 0:
        speedup_pct = round(((stock_cand["median_s"] - winner["median_s"]) / stock_cand["median_s"]) * 100.0, 2)

    curr_cand = candidates_out.get("0_current")
    speedup_curr_pct = None
    if curr_cand and isinstance(curr_cand.get("median_s"), (int, float)) and isinstance(winner.get("median_s"), (int, float)) and winner["median_s"] > 0:
        speedup_curr_pct = round(((curr_cand["median_s"] - winner["median_s"]) / curr_cand["median_s"]) * 100.0, 2)

    if is_mint:
        recommendation = "keep_mandatory_mint"
    elif speedup_pct is not None:
        recommendation = "keep_faster" if speedup_pct >= 3.0 else "drop_use_stock"
    else:
        recommendation = "review_drop_stock"

    log(f"🏆 {pkg} WINNER: {winner['id']} | rec={recommendation} | vs_stock={speedup_pct}% | vs_curr={speedup_curr_pct}% | text={winner.get('text_kb')}KB")
    shutil.rmtree(work_dir, ignore_errors=True)

    return {
        "source": src_name,
        "version": up_ver,
        "mandatory_arm64": is_mint,
        "method": method,
        "recommendation": recommendation,
        "speedup_vs_stock_pct": speedup_pct,
        "speedup_vs_current_pct": speedup_curr_pct,
        "winner": {
            "id": winner["id"],
            "compiler": winner.get("compiler", "gcc"),
            "opt": winner.get("opt", "o2"),
            "lto": bool(winner.get("lto", False)),
            "pgo": winner.get("pgo", "none"),
            "dsp_math": bool(winner.get("dsp_math", False)),
            "median_s": winner.get("median_s"),
            "text_kb": winner.get("text_kb", 0),
        },
        "candidates": candidates_out,
    }


def claim_next_package(results_dir, worker_id, total_workers, all_packages, push=True, state_branch="autotune", retest=False, retest_seen=None):
    """
    Atomically claim the next unclaimed, unfinished package from the global LPT-ordered queue.
    Uses exclusive claims/worker-XX.json + git fetch/reset/push retry -> zero collisions, zero idle tail!
    Returns (pkg_name_or_None, available_after_claim, total_done).
    """
    is_git = push and os.path.isdir(os.path.join(results_dir, ".git"))
    max_attempts = 18 if is_git else 1
    retest_seen = retest_seen or set()

    for attempt in range(1, max_attempts + 1):
        if is_git:
            rc_f, _ = run_cmd(["git", "fetch", "--depth", "1", "origin", state_branch], cwd=results_dir, timeout=45)
            if rc_f == 0:
                run_cmd(["git", "reset", "--hard", "FETCH_HEAD"], cwd=results_dir, timeout=30)

        if os.path.exists(os.path.join(results_dir, "STOP_AUTOTUNE")):
            log(f"🛑 [W{worker_id}] STOP_AUTOTUNE detected on {state_branch} — stopping cleanly.")
            return None, 0, len(load_merged_results(results_dir).get("packages", {}))

        merged = load_merged_results(results_dir)
        done_pkgs = set(retest_seen) if retest else set(merged.get("packages", {}).keys())
        active_claims = load_active_claims(results_dir, exclude_worker=worker_id)
        claimed_pkgs = {cd["package"] for cd in active_claims.values() if cd.get("package")}

        available = [p for p in all_packages if p not in done_pkgs and p not in claimed_pkgs]
        total_done = sum(1 for p in all_packages if p in done_pkgs)

        cf_path = worker_claim_path(results_dir, worker_id)
        os.makedirs(os.path.dirname(cf_path), exist_ok=True)

        if not available:
            # Clear our own claim if set
            if os.path.exists(cf_path):
                with open(cf_path, "w", encoding="utf-8") as f:
                    json.dump({"worker": worker_id, "package": None, "claimed_ts": 0, "claimed_utc": ""}, f, indent=2)
                if is_git:
                    run_cmd(["git", "add", "claims"], cwd=results_dir, timeout=20)
                    rc_d, _ = run_cmd(["git", "diff", "--cached", "--quiet"], cwd=results_dir, timeout=15)
                    if rc_d != 0:
                        run_cmd(["git", "commit", "-m", f"chore(autotune): [W{worker_id}] clear claim (queue empty)"], cwd=results_dir, timeout=20)
                        run_cmd(["git", "push", "origin", f"HEAD:{state_branch}"], cwd=results_dir, timeout=45)
            return None, 0, total_done

        # LPT-friendly spread: pick near the front (heaviest first) while staggering workers to avoid push races
        spread_idx = (worker_id - 1) % min(len(available), total_workers) if attempt == 1 else random.randrange(0, min(len(available), max(3, total_workers // 2)))
        chosen = available[spread_idx]

        now_ts = int(time.time())
        claim_payload = {
            "worker": worker_id,
            "package": chosen,
            "claimed_ts": now_ts,
            "claimed_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        }
        with open(cf_path, "w", encoding="utf-8") as f:
            json.dump(claim_payload, f, indent=2, sort_keys=True)

        if not is_git:
            return chosen, len(available) - 1, total_done

        run_cmd(["git", "add", "claims"], cwd=results_dir, timeout=20)
        rc_d, _ = run_cmd(["git", "diff", "--cached", "--quiet"], cwd=results_dir, timeout=15)
        if rc_d == 0:
            return chosen, len(available) - 1, total_done

        c_rc, _ = run_cmd(["git", "commit", "-m", f"chore(autotune): [W{worker_id}] claim {chosen}"], cwd=results_dir, timeout=25)
        if c_rc != 0:
            time.sleep(random.uniform(0.4, 1.8))
            continue

        p_rc, _ = run_cmd(["git", "push", "origin", f"HEAD:{state_branch}"], cwd=results_dir, timeout=45)
        if p_rc == 0:
            log(f"🔒 [W{worker_id}/{total_workers}] Claimed {chosen} (done={total_done}/{len(all_packages)}, free_queue={len(available)-1}, attempt={attempt})")
            return chosen, len(available) - 1, total_done

        backoff = random.uniform(0.6, 2.6)
        log(f"🔄 [W{worker_id}/{total_workers}] Claim race on {chosen} (attempt {attempt}/{max_attempts}), retrying in {backoff:.1f}s...")
        time.sleep(backoff)

    log(f"⚠️ [W{worker_id}] Could not acquire atomic claim after {max_attempts} attempts.")
    return None, 0, 0


def make_heartbeat_cb(results_dir, worker_id, pkg, push=True, state_branch="autotune", interval_s=1200):
    """Refresh claims/worker-XX.json if a marathon build exceeds interval_s (default 20 min)."""
    is_git = push and os.path.isdir(os.path.join(results_dir, ".git"))
    last_hb = [time.time()]

    def _cb():
        if not is_git or (time.time() - last_hb[0]) < interval_s:
            return
        last_hb[0] = time.time()
        cf_path = worker_claim_path(results_dir, worker_id)
        for _ in range(5):
            rc_f, _ = run_cmd(["git", "fetch", "--depth", "1", "origin", state_branch], cwd=results_dir, timeout=45)
            if rc_f == 0:
                run_cmd(["git", "reset", "--hard", "FETCH_HEAD"], cwd=results_dir, timeout=30)
            os.makedirs(os.path.dirname(cf_path), exist_ok=True)
            with open(cf_path, "w", encoding="utf-8") as f:
                json.dump({
                    "worker": worker_id,
                    "package": pkg,
                    "claimed_ts": int(time.time()),
                    "claimed_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                }, f, indent=2, sort_keys=True)
            run_cmd(["git", "add", "claims"], cwd=results_dir, timeout=20)
            c_rc, _ = run_cmd(["git", "commit", "-m", f"chore(autotune): [W{worker_id}] heartbeat {pkg}"], cwd=results_dir, timeout=25)
            if c_rc == 0:
                p_rc, _ = run_cmd(["git", "push", "origin", f"HEAD:{state_branch}"], cwd=results_dir, timeout=45)
                if p_rc == 0:
                    log(f"  💓 [W{worker_id}] Claim heartbeat renewed for {pkg}")
                    return
            time.sleep(random.uniform(0.5, 2.0))

    return _cb


def sync_and_push_result(results_dir, worker_id, total_workers, local_worker_pkgs, all_packages, pkg_label, gcc_ver, clang_ver, push=True, state_branch="autotune"):
    """
    Atomically write worker's exclusive result shard, clear its active claim, merge all shards,
    regenerate AUTOTUNE_REPORT.md / package-profiles.conf / autotune-results.json, and push.
    """
    is_git = push and os.path.isdir(os.path.join(results_dir, ".git"))
    max_attempts = 18 if is_git else 1
    merged_done = 0

    for attempt in range(1, max_attempts + 1):
        if is_git:
            rc_f, _ = run_cmd(["git", "fetch", "--depth", "1", "origin", state_branch], cwd=results_dir, timeout=45)
            if rc_f == 0:
                run_cmd(["git", "reset", "--hard", "FETCH_HEAD"], cwd=results_dir, timeout=30)

        # Write ONLY our worker's exclusive shard file
        sf_path = worker_shard_path(results_dir, worker_id)
        os.makedirs(os.path.dirname(sf_path), exist_ok=True)
        existing_sf = load_results(sf_path)
        shard_pkgs = dict(existing_sf.get("packages", {}))
        shard_pkgs.update(local_worker_pkgs)
        shard_payload = {
            "schema_version": 3,
            "worker": worker_id,
            "total_workers": total_workers,
            "updated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            "gcc_version": gcc_ver,
            "clang_version": clang_ver,
            "packages": shard_pkgs,
        }
        with open(sf_path, "w", encoding="utf-8") as f:
            json.dump(shard_payload, f, indent=2, sort_keys=True)

        # Release our active claim cleanly in the same commit
        cf_path = worker_claim_path(results_dir, worker_id)
        os.makedirs(os.path.dirname(cf_path), exist_ok=True)
        with open(cf_path, "w", encoding="utf-8") as f:
            json.dump({"worker": worker_id, "package": None, "claimed_ts": 0, "claimed_utc": ""}, f, indent=2)

        # Merge ALL worker shards and regenerate unified outputs
        merged = load_merged_results(results_dir)
        merged["gcc_version"] = gcc_ver
        merged["clang_version"] = clang_ver
        save_all_outputs(merged, results_dir, all_packages, total_workers=total_workers)
        merged_done = sum(1 for p in all_packages if p in merged.get("packages", {}))

        if not is_git:
            return True, merged_done

        run_cmd(["git", "add", "shards", "claims", "autotune-results.json", "package-profiles.conf", "AUTOTUNE_REPORT.md"], cwd=results_dir, timeout=30)
        rc_d, _ = run_cmd(["git", "diff", "--cached", "--quiet"], cwd=results_dir, timeout=15)
        if rc_d == 0:
            return True, merged_done

        msg = f"chore(autotune): [W{worker_id}/{total_workers}] {pkg_label} ({merged_done}/{len(all_packages)})"
        c_rc, c_out = run_cmd(["git", "commit", "-m", msg], cwd=results_dir, timeout=30)
        if c_rc != 0:
            log(f"  ⚠️ [W{worker_id}] commit warning: {c_out[-160:]}")
            time.sleep(random.uniform(0.5, 2.0))
            continue

        p_rc, _ = run_cmd(["git", "push", "origin", f"HEAD:{state_branch}"], cwd=results_dir, timeout=60)
        if p_rc == 0:
            log(f"  ☁️ [W{worker_id}/{total_workers}] Live-pushed {pkg_label} ({merged_done}/{len(all_packages)}) -> {state_branch} [attempt {attempt}]")
            return True, merged_done

        backoff = random.uniform(0.7, 3.0)
        log(f"  🔄 [W{worker_id}/{total_workers}] Push race (attempt {attempt}/{max_attempts}), retrying in {backoff:.1f}s...")
        time.sleep(backoff)

    log(f"  ⚠️ [W{worker_id}/{total_workers}] Could not push {pkg_label} after {max_attempts} attempts (kept in memory for next push)")
    return False, merged_done


def main():
    parser = argparse.ArgumentParser(description="LMDE 7 ARM64 Pi 5 Compiler Autotune Worker v3 (Dynamic Work-Stealing)")
    parser.add_argument("--packages-file", default="packages-autotune-all.txt")
    parser.add_argument("--results-dir", default="./autotune-state")
    parser.add_argument("--max-seconds", type=int, default=8400, help="Soft batch time budget (default 140m)")
    parser.add_argument("--max-packages", type=int, default=30, help="Max packages per batch run")
    parser.add_argument("--worker", "--shard", dest="worker", type=int, default=1, help="1-based worker ID")
    parser.add_argument("--total-workers", "--total-shards", dest="total_workers", type=int, default=15, help="Total dynamic pool workers")
    parser.add_argument("--state-branch", default="autotune", help="Target git branch for autotune state")
    parser.add_argument("--only", default="", help="Comma-separated package subset to test/retest")
    parser.add_argument("--retest", action="store_true", help="Re-run packages even if already in results")
    parser.add_argument("--push-each", action="store_true", help="Git commit & push after every package")
    args = parser.parse_args()

    if args.total_workers < 1 or args.worker < 1 or args.worker > args.total_workers:
        log(f"❌ Invalid worker parameters: worker={args.worker}, total_workers={args.total_workers}")
        return 2

    all_packages = read_packages(args.packages_file)
    gcc_ver = detect_gcc_version()
    clang_ver = detect_clang_version()
    log(f"🔧 [Worker {args.worker}/{args.total_workers}] Toolchain: GCC={gcc_ver} | Clang={clang_ver}")
    log(f"📋 [Worker {args.worker}/{args.total_workers}] Dynamic Queue: {len(all_packages)} total packages ({args.packages_file})")

    sf_data = load_results(worker_shard_path(args.results_dir, args.worker))
    local_worker_pkgs = dict(sf_data.get("packages", {}))

    work_root = tempfile.mkdtemp(prefix=f"lmde-autotune-w{args.worker}-")
    os.chmod(work_root, 0o755)
    start_ts = time.time()
    processed = 0
    last_pushed_ok = True
    queue_remaining = 0

    try:
        if args.only:
            explicit_list = [p.strip() for p in args.only.split(",") if p.strip()]
            for pkg in explicit_list:
                try:
                    res = autotune_package(pkg, work_root)
                except Exception as exc:
                    log(f"  ❌ Unexpected exception on {pkg}: {exc}")
                    res = {"source": pkg, "version": "", "mandatory_arm64": pkg in MINT_MANDATORY, "method": "none", "recommendation": "failed", "error": f"exception: {exc}", "candidates": {}}
                local_worker_pkgs[pkg] = res
                processed += 1
                last_pushed_ok, _ = sync_and_push_result(
                    args.results_dir, args.worker, args.total_workers,
                    local_worker_pkgs, all_packages, pkg, gcc_ver, clang_ver,
                    push=args.push_each, state_branch=args.state_branch,
                )
        else:
            # Small startup stagger (0..4s) so 15 workers launched together don't all hit git push in the same millisecond
            if args.push_each and args.worker > 1:
                time.sleep(((args.worker - 1) % 15) * 0.4)

            retest_seen = set()
            while True:
                elapsed = time.time() - start_ts
                if processed > 0 and (elapsed >= args.max_seconds or processed >= args.max_packages):
                    log(f"⏳ [W{args.worker}] Batch budget reached ({int(elapsed)}s, {processed} pkgs). Handing off cleanly to next run.")
                    break
                disk_free = free_disk_gb("/")
                if processed > 0 and disk_free < MIN_FREE_DISK_GB:
                    log(f"💾 [W{args.worker}] Free disk low ({disk_free} GB < {MIN_FREE_DISK_GB} GB). Ending batch cleanly for fresh container.")
                    break

                pkg, avail_after, _ = claim_next_package(
                    args.results_dir, args.worker, args.total_workers,
                    all_packages, push=args.push_each, state_branch=args.state_branch,
                    retest=args.retest, retest_seen=retest_seen,
                )
                queue_remaining = avail_after
                if not pkg:
                    log(f"🎉 [W{args.worker}/{args.total_workers}] Dynamic queue empty — no unclaimed packages left!")
                    break

                retest_seen.add(pkg)
                hb = make_heartbeat_cb(args.results_dir, args.worker, pkg, push=args.push_each, state_branch=args.state_branch)
                try:
                    res = autotune_package(pkg, work_root, heartbeat_cb=hb)
                except Exception as exc:
                    log(f"  ❌ Unexpected exception on {pkg}: {exc}")
                    res = {
                        "source": pkg,
                        "version": "",
                        "mandatory_arm64": pkg in MINT_MANDATORY,
                        "method": "none",
                        "recommendation": "failed",
                        "error": f"exception: {exc}",
                        "candidates": {},
                    }
                local_worker_pkgs[pkg] = res
                processed += 1
                last_pushed_ok, _ = sync_and_push_result(
                    args.results_dir, args.worker, args.total_workers,
                    local_worker_pkgs, all_packages, pkg, gcc_ver, clang_ver,
                    push=args.push_each, state_branch=args.state_branch,
                )
    finally:
        shutil.rmtree(work_root, ignore_errors=True)

    if args.push_each and processed > 0 and not last_pushed_ok:
        sync_and_push_result(
            args.results_dir, args.worker, args.total_workers,
            local_worker_pkgs, all_packages, "batch-final", gcc_ver, clang_ver,
            push=True, state_branch=args.state_branch,
        )

    # Recompute exact unclaimed queue count from fresh state
    final_merged = load_merged_results(args.results_dir)
    done_set = set(final_merged.get("packages", {}).keys())
    active_claims = load_active_claims(args.results_dir)
    claimed_set = {cd["package"] for cd in active_claims.values() if cd.get("package")}
    unclaimed_remaining = sum(1 for p in all_packages if p not in done_set and p not in claimed_set)
    total_done = sum(1 for p in all_packages if p in done_set)
    total_remaining = len(all_packages) - total_done

    log(
        f"✅ [W{args.worker}/{args.total_workers}] Batch complete: processed={processed}, "
        f"unclaimed_queue={unclaimed_remaining}, total={total_done}/{len(all_packages)}"
    )

    gh_env = os.environ.get("GITHUB_ENV")
    if gh_env:
        with open(gh_env, "a", encoding="utf-8") as ef:
            ef.write(f"AUTOTUNE_PROCESSED={processed}\n")
            ef.write(f"AUTOTUNE_WORKER={args.worker}\n")
            ef.write(f"AUTOTUNE_TOTAL_WORKERS={args.total_workers}\n")
            ef.write(f"AUTOTUNE_QUEUE_REMAINING={unclaimed_remaining}\n")
            ef.write(f"AUTOTUNE_REMAINING={total_remaining}\n")
            ef.write(f"AUTOTUNE_DONE={total_done}\n")
            ef.write(f"AUTOTUNE_TOTAL={len(all_packages)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
