#!/usr/bin/env python3
"""
LMDE 7 ARM64 (Raspberry Pi 5 / BCM2712 Cortex-A76) Compiler Autotune Worker
===========================================================================
Systematically tests every package in packages.txt against:
  - 0_stock           (Official Debian Trixie / Raspberry Pi OS +rpt binary baseline)
  - gcc_o2_lto             (Cache-friendly -O2 + vectorize + LTO; non-LTO fallback if needed)
  - gcc_o3_lto             (Clean -O3 + vectorize + LTO; non-LTO fallback if needed)
  - clang_o2_thinlto       (Clang -O2 + ThinLTO + LLD --lto-O3 --icf=safe + -fno-semantic-interposition)
  - clang_o3_thinlto       (Clang -O3 + ThinLTO + LLD --lto-O3 --icf=safe + -fno-semantic-interposition)
  - *_dsp                  (Targeted associative/reciprocal math for whitelisted Audio/DSP/FFT libs only)
  - <best_gcc>_pgo         (2-Pass GCC PGO via custom workload or upstream dh_auto_test)
  - <best_clang>_pgo       (2-Pass Clang/LLVM PGO via llvm-profdata + custom workload or dh_auto_test)

Measures correctness, 3-run median execution time, and ELF .text size (critical for
the Cortex-A76 64 KB L1 instruction cache). Saves incremental progress after EVERY
package to autotune-results.json, package-profiles.conf, and AUTOTUNE_REPORT.md.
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
CLANG_ARCH_FLAGS = "-mcpu=cortex-a76+crypto -mtune=cortex-a76 -mbranch-protection=none -mno-outline-atomics"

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
    "pipewire", "liblc3", "libldac", "a52dec", "codec2", "libmysofa", "libmodplug", "libinstpatch", "dcraw",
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
}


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


def read_packages(packages_file):
    pkgs = []
    with open(packages_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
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
        with open(results_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"schema_version": 2, "updated_utc": "", "packages": {}}


def shard_file_path(results_dir, shard):
    return os.path.join(results_dir, "shards", f"shard-{shard:02d}.json")


def load_merged_results(results_dir):
    """Merge all shards/shard-*.json files cleanly into one unified results dictionary."""
    merged = {"schema_version": 2, "updated_utc": "", "packages": {}, "shard_counts": {}}
    shards_dir = os.path.join(results_dir, "shards")
    shard_files = sorted(glob.glob(os.path.join(shards_dir, "shard-*.json"))) if os.path.isdir(shards_dir) else []
    if shard_files:
        for sf in shard_files:
            try:
                with open(sf, "r", encoding="utf-8") as f:
                    sd = json.load(f)
            except Exception:
                continue
            s_id = os.path.basename(sf).replace("shard-", "").replace(".json", "")
            pkgs = sd.get("packages", {})
            merged["packages"].update(pkgs)
            merged["shard_counts"][s_id] = len(pkgs)
            if sd.get("gcc_version"):
                merged["gcc_version"] = sd["gcc_version"]
            if sd.get("clang_version"):
                merged["clang_version"] = sd["clang_version"]
    else:
        legacy = os.path.join(results_dir, "autotune-results.json")
        if os.path.exists(legacy):
            merged = load_results(legacy)
            merged.setdefault("shard_counts", {})
    return merged


def save_all_outputs(results, results_path, profiles_path, report_path, all_packages, total_shards=10):
    results["updated_utc"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    os.makedirs(os.path.dirname(os.path.abspath(results_path)), exist_ok=True)
    with open(results_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, sort_keys=True)

    # Generate machine-readable package-profiles.conf
    prof_lines = [
        "# LMDE 7 ARM64 (Raspberry Pi 5 / BCM2712 Cortex-A76) Autotuned Package Profiles",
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

    shard_counts = results.get("shard_counts") or {}
    shard_summary = ""
    if shard_counts:
        parts = []
        for s_idx in range(1, total_shards + 1):
            s_key = f"{s_idx:02d}"
            s_tot = sum(1 for i in range(len(all_packages)) if (i % total_shards) == (s_idx - 1))
            parts.append(f"S{s_idx}:{shard_counts.get(s_key, 0)}/{s_tot}")
        shard_summary = " · ".join(parts)

    md = [
        "# LMDE 7 ARM64 (Pi 5) — Autotune Performance Report",
        "",
        f"- **Updated:** {results['updated_utc']}",
        f"- **Toolchain:** GCC `{results.get('gcc_version', 'gcc-14')}` · Clang `{results.get('clang_version', 'clang')}`",
        f"- **Progress:** **{done_count} / {total_count}** packages tested ({(done_count/max(total_count,1))*100:.1f}%)",
    ]
    if shard_summary:
        md.append(f"- **Workers ({total_shards} parallel shards):** `{shard_summary}`")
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
                f"| `{p}` | `{w.get('id')}` | {sp_s} | {sc_s} | {st.get('median_s', '-')} | {cu.get('median_s', '-')} | {w.get('median_s', '-')} | {it.get('method')} |"
            )
        md.append("")

    md += [
        "## 📋 All Tested Packages",
        "",
        "| Package | Recommendation | Winner | vs Stock | vs Current | `.text` (KB) | Current `.text` | Method | Variants OK |",
        "| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :--- | :--- |",
    ]
    for p in all_packages:
        if p not in tested:
            continue
        it = tested[p]
        w = it.get("winner") or {}
        cu = (it.get("candidates") or {}).get("0_current") or {}
        sp = it.get("speedup_vs_stock_pct")
        sp_s = f"{sp:+.1f}%" if isinstance(sp, (int, float)) else "n/a"
        sc = it.get("speedup_vs_current_pct")
        sc_s = f"{sc:+.1f}%" if isinstance(sc, (int, float)) else "n/a"
        ok_vars = [k for k, v in (it.get("candidates") or {}).items() if k not in ("0_stock", "0_current") and v.get("ok")]
        md.append(
            f"| `{p}` | `{it.get('recommendation')}` | `{w.get('id', 'none')}` | {sp_s} | {sc_s} | "
            f"{w.get('text_kb', 0)} | {cu.get('text_kb', '-')} | {it.get('method')} | {', '.join(ok_vars) or 'none'} |"
        )

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")


def measure_elf_text_kb(root_dir):
    """Sum .text section sizes (in KB) across all ELF binaries and shared objects in root_dir."""
    total_bytes = 0
    for dirpath, _, filenames in os.walk(root_dir):
        for fn in filenames:
            fp = os.path.join(dirpath, fn)
            if os.path.islink(fp) or not os.path.isfile(fp):
                continue
            try:
                with open(fp, "rb") as f:
                    if f.read(4) != b"\x7fELF":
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


def download_stock_binaries(binary_pkgs, work_dir):
    """Download official Debian Trixie / Pi OS arm64 runtime .debs (never +pi5) and extract them."""
    stock_dl = os.path.join(work_dir, "stock_debs")
    stock_root = os.path.join(work_dir, "stock_root")
    os.makedirs(stock_dl, exist_ok=True)
    os.chmod(stock_dl, 0o777)
    debs = []
    for bp in binary_pkgs:
        if any(bp.endswith(suf) for suf in ("-dev", "-doc", "-docs", "-dbg", "-dbgsym", "-examples", "-udeb", "-common", "-data", "-l10n")):
            continue
        # Query candidate version from Debian / Pi OS only (exclude any +pi5)
        env_c = os.environ.copy()
        env_c["LC_ALL"] = "C"
        rc, pol = run_cmd(["apt-cache", "policy", bp], env=env_c, timeout=15)
        if rc != 0:
            continue
        stock_ver = None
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
                origin_ok = True
                if idx + 1 < len(lines):
                    nxt = lines[idx + 1]
                    if "gamingtux.github.io" in nxt or "packages.linuxmint.com" in nxt:
                        origin_ok = False
                if origin_ok:
                    stock_ver = v
                    break
        if not stock_ver:
            continue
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


def ensure_corpus(work_dir):
    corpus = os.path.join(work_dir, "bench_corpus.bin")
    if not os.path.exists(corpus):
        with open(corpus, "wb") as out:
            for src in ("/usr/bin/bash", "/usr/bin/dpkg", "/usr/lib/aarch64-linux-gnu/libc.so.6", "/usr/bin/python3"):
                if os.path.isfile(src):
                    with open(src, "rb") as inp:
                        out.write(inp.read(3 * 1024 * 1024))
            # Add structured text/XML/JSON data
            text_chunk = (
                b'{"name":"lmde-arm64","arch":"cortex-a76","items":[1,2,3,4,5],"desc":"Raspberry Pi 5 Linux Mint Debian Edition"}\n'
                * 8000
            )
            out.write(text_chunk)
    return corpus


def run_custom_benchmark(pkg, root_dir, work_dir, repeats=3, extra_env=None):
    """
    Execute a deterministic real-world benchmark against binaries/libs in root_dir.
    Returns (supported: bool, ok: bool, median_s: float | None, detail: str).
    """
    env = build_env_for_root(root_dir)
    if extra_env:
        env.update(extra_env)
    corpus = ensure_corpus(work_dir)
    bench_tmp = os.path.join(work_dir, "bench_tmp")
    os.makedirs(bench_tmp, exist_ok=True)

    cmd = None
    smoke_verify = None

    if pkg == "libzstd":
        zbin = os.path.join(root_dir, "usr/bin/zstd")
        if os.path.isfile(zbin):
            cmd = f'for i in 1 2 3; do "{zbin}" -1 -f "{corpus}" -o "{bench_tmp}/t1.zst" && "{zbin}" -3 -f "{corpus}" -o "{bench_tmp}/t3.zst" && "{zbin}" -6 -f "{corpus}" -o "{bench_tmp}/t6.zst" && "{zbin}" -d -f "{bench_tmp}/t3.zst" -o "{bench_tmp}/t3.out"; done && cmp -s "{corpus}" "{bench_tmp}/t3.out"'
    elif pkg == "lz4":
        lbin = os.path.join(root_dir, "usr/bin/lz4")
        if os.path.isfile(lbin):
            cmd = f'for i in 1 2 3 4 5 6 7 8 9 10 11 12; do "{lbin}" -1 -f "{corpus}" "{bench_tmp}/t.lz4" >/dev/null 2>&1 && "{lbin}" -d -f "{bench_tmp}/t.lz4" "{bench_tmp}/t.out" >/dev/null 2>&1; done && cmp -s "{corpus}" "{bench_tmp}/t.out"'
    elif pkg == "xz-utils":
        xbin = os.path.join(root_dir, "usr/bin/xz")
        if os.path.isfile(xbin):
            cmd = f'head -c 3145728 "{corpus}" > "{bench_tmp}/in.bin" && for i in 1 2; do "{xbin}" -3 -c "{bench_tmp}/in.bin" > "{bench_tmp}/t.xz" && "{xbin}" -dc "{bench_tmp}/t.xz" > "{bench_tmp}/out.bin"; done && cmp -s "{bench_tmp}/in.bin" "{bench_tmp}/out.bin"'
    elif pkg == "bzip2":
        bbin = os.path.join(root_dir, "usr/bin/bzip2")
        if os.path.isfile(bbin):
            cmd = f'head -c 3145728 "{corpus}" > "{bench_tmp}/in.bin" && "{bbin}" -6 -c "{bench_tmp}/in.bin" > "{bench_tmp}/t.bz2" && "{bbin}" -dc "{bench_tmp}/t.bz2" > "{bench_tmp}/out.bin" && cmp -s "{bench_tmp}/in.bin" "{bench_tmp}/out.bin"'
    elif pkg == "brotli":
        bbin = os.path.join(root_dir, "usr/bin/brotli")
        if os.path.isfile(bbin):
            cmd = f'head -c 3145728 "{corpus}" > "{bench_tmp}/in.bin" && "{bbin}" -5 -f "{bench_tmp}/in.bin" -o "{bench_tmp}/t.br" && "{bbin}" -d -f "{bench_tmp}/t.br" -o "{bench_tmp}/out.bin" && cmp -s "{bench_tmp}/in.bin" "{bench_tmp}/out.bin"'
    elif pkg == "gzip":
        gbin = os.path.join(root_dir, "usr/bin/gzip")
        if not os.path.isfile(gbin):
            gbin = os.path.join(root_dir, "bin/gzip")
        if os.path.isfile(gbin):
            cmd = f'"{gbin}" -6 -c "{corpus}" > "{bench_tmp}/t.gz" && "{gbin}" -dc "{bench_tmp}/t.gz" > "{bench_tmp}/out.bin" && cmp -s "{corpus}" "{bench_tmp}/out.bin"'
    elif pkg == "7zip":
        z7 = os.path.join(root_dir, "usr/lib/7zip/7z")
        if not os.path.isfile(z7):
            z7 = os.path.join(root_dir, "usr/bin/7z")
        if os.path.isfile(z7):
            cmd = f'head -c 3145728 "{corpus}" > "{bench_tmp}/in.bin" && rm -f "{bench_tmp}/t.7z" "{bench_tmp}/out/in.bin" && mkdir -p "{bench_tmp}/out" && "{z7}" a -mx=5 "{bench_tmp}/t.7z" "{bench_tmp}/in.bin" >/dev/null && "{z7}" x -y -o"{bench_tmp}/out" "{bench_tmp}/t.7z" >/dev/null && cmp -s "{bench_tmp}/in.bin" "{bench_tmp}/out/in.bin"'
    elif pkg == "xxhash":
        xbin = os.path.join(root_dir, "usr/bin/xxhsum")
        if os.path.isfile(xbin):
            cmd = f'for i in 1 2 3 4 5 6 7 8 9 10; do "{xbin}" -H3 "{corpus}" >/dev/null; done'
    elif pkg == "sqlite3":
        sbin = os.path.join(root_dir, "usr/bin/sqlite3")
        if os.path.isfile(sbin):
            sql_script = os.path.join(bench_tmp, "bench.sql")
            with open(sql_script, "w", encoding="utf-8") as sf:
                sf.write(
                    "PRAGMA journal_mode=MEMORY;\n"
                    "CREATE TABLE items(id INTEGER PRIMARY KEY, cat INT, name TEXT, payload TEXT, score REAL);\n"
                    "CREATE INDEX idx_cat_score ON items(cat, score);\n"
                    "WITH RECURSIVE cnt(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM cnt WHERE x<60000)\n"
                    "INSERT INTO items(cat, name, payload, score)\n"
                    "SELECT x%80, 'item_'||x, json_object('k', x, 'tag', 'tag_'||(x%30)), (x*17)%1000 * 0.5 FROM cnt;\n"
                    "SELECT cat, COUNT(*), AVG(score), MAX(name) FROM items GROUP BY cat ORDER BY AVG(score) DESC;\n"
                    "SELECT COUNT(*) FROM items a JOIN items b ON a.cat=b.cat AND a.id<500 AND b.id<500;\n"
                    "SELECT COUNT(*) FROM items WHERE json_extract(payload, '$.tag') = 'tag_5';\n"
                    "UPDATE items SET score = score + 1.5 WHERE cat IN (1,2,3,4,5,6,7,8,9,10);\n"
                    "DELETE FROM items WHERE id % 7 = 0;\n"
                    "CREATE VIRTUAL TABLE docs USING fts5(title, body);\n"
                    "INSERT INTO docs(title, body) SELECT name, 'raspberry pi cortex a76 linux mint cinnamon ' || payload FROM items LIMIT 8000;\n"
                    "SELECT COUNT(*) FROM docs WHERE docs MATCH 'cortex AND cinnamon';\n"
                    "PRAGMA integrity_check;\n"
                )
            cmd = f'"{sbin}" :memory: < "{sql_script}" | grep -q "^ok$"'
    elif pkg == "openssl":
        obin = os.path.join(root_dir, "usr/bin/openssl")
        if os.path.isfile(obin):
            cmd = f'for i in 1 2 3 4 5; do "{obin}" dgst -sha256 "{corpus}" >/dev/null && "{obin}" enc -aes-256-cbc -pbkdf2 -iter 10000 -pass pass:test -in "{corpus}" -out "{bench_tmp}/enc.bin" && "{obin}" enc -d -aes-256-cbc -pbkdf2 -iter 10000 -pass pass:test -in "{bench_tmp}/enc.bin" -out "{bench_tmp}/dec.bin"; done && cmp -s "{corpus}" "{bench_tmp}/dec.bin"'
    elif pkg == "bash":
        bbin = os.path.join(root_dir, "usr/bin/bash")
        if not os.path.isfile(bbin):
            bbin = os.path.join(root_dir, "bin/bash")
        if os.path.isfile(bbin):
            cmd = f'"{bbin}" -c \'s=0; for ((i=0;i<120000;i++)); do s=$((s + (i ^ 37))); done; [ "$s" -ne 0 ]\''
    elif pkg == "dash":
        dbin = os.path.join(root_dir, "usr/bin/dash")
        if not os.path.isfile(dbin):
            dbin = os.path.join(root_dir, "bin/dash")
        if os.path.isfile(dbin):
            cmd = f'"{dbin}" -c \'i=0; s=0; while [ $i -lt 150000 ]; do s=$((s + i)); i=$((i + 1)); done; [ "$s" -gt 0 ]\''
    elif pkg == "gawk":
        abin = os.path.join(root_dir, "usr/bin/gawk")
        if os.path.isfile(abin):
            cmd = f'"{abin}" \'BEGIN {{ s=0; for(i=1;i<=3000000;i++) s += (i % 7) * 0.5; if (s <= 0) exit 1 }}\''
    elif pkg == "grep":
        gbin = os.path.join(root_dir, "usr/bin/grep")
        if not os.path.isfile(gbin):
            gbin = os.path.join(root_dir, "bin/grep")
        if os.path.isfile(gbin):
            cmd = f'for i in 1 2 3 4 5 6 7 8; do "{gbin}" -a -c -E "cortex-a[0-9]+|Linux Mint" "{corpus}" >/dev/null; done'
    elif pkg == "sed":
        sbin = os.path.join(root_dir, "usr/bin/sed")
        if not os.path.isfile(sbin):
            sbin = os.path.join(root_dir, "bin/sed")
        if os.path.isfile(sbin):
            cmd = f'for i in 1 2 3 4; do "{sbin}" "s/cortex-a76/BCM2712/g" "{corpus}" >/dev/null; done'
    elif pkg == "libxml2":
        xbin = os.path.join(root_dir, "usr/bin/xmllint")
        if os.path.isfile(xbin):
            xmlf = os.path.join(bench_tmp, "test.xml")
            if not os.path.exists(xmlf):
                with open(xmlf, "w", encoding="utf-8") as xf:
                    xf.write("<root>\n")
                    for idx in range(25000):
                        xf.write(f'  <item id="{idx}" tag="t{idx%50}"><name>pkg_{idx}</name><val>{idx*3}</val></item>\n')
                    xf.write("</root>\n")
            cmd = f'for i in 1 2 3; do "{xbin}" --noout "{xmlf}"; done'
    elif pkg == "mpg123":
        mbin = os.path.join(root_dir, "usr/bin/mpg123")
        if os.path.isfile(mbin) and shutil.which("ffmpeg"):
            mp3f = os.path.join(bench_tmp, "sine.mp3")
            if not os.path.exists(mp3f):
                run_cmd(f'ffmpeg -y -f lavfi -i "sine=frequency=440:duration=20" -b:a 192k "{mp3f}"', timeout=30)
            if os.path.exists(mp3f):
                # Decode + verify PCM integrity (catches NEON/Graphite corruption!)
                cmd = (
                    f'"{mbin}" -q -w "{bench_tmp}/out.wav" "{mp3f}" && '
                    f'python3 -c \'import wave,struct; w=wave.open("{bench_tmp}/out.wav"); d=w.readframes(44100); '
                    f's=struct.unpack("<"+str(len(d)//2)+"h", d); rms=(sum(x*x for x in s)/len(s))**0.5; '
                    f'assert 1500 < rms < 25000, f"bad rms={{rms}}"\''
                )
    elif pkg == "flac":
        fbin = os.path.join(root_dir, "usr/bin/flac")
        if os.path.isfile(fbin):
            wavf = os.path.join(bench_tmp, "audio.wav")
            if not os.path.exists(wavf):
                run_cmd(
                    f'python3 -c \'import wave,math,struct; w=wave.open("{wavf}","w"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000); '
                    f'buf=b"".join(struct.pack("<hh",int(20000*math.sin(i*0.05)),int(20000*math.cos(i*0.03))) for i in range(48000*10)); w.writeframes(buf); w.close()\''
                )
            cmd = f'"{fbin}" -s -f -8 "{wavf}" -o "{bench_tmp}/t.flac" && "{fbin}" -s -f -d "{bench_tmp}/t.flac" -o "{bench_tmp}/out.wav" && cmp -s "{wavf}" "{bench_tmp}/out.wav"'
    elif pkg == "lame":
        lbin = os.path.join(root_dir, "usr/bin/lame")
        if os.path.isfile(lbin):
            wavf = os.path.join(bench_tmp, "audio.wav")
            if not os.path.exists(wavf):
                run_cmd(
                    f'python3 -c \'import wave,math,struct; w=wave.open("{wavf}","w"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000); '
                    f'buf=b"".join(struct.pack("<hh",int(20000*math.sin(i*0.05)),int(20000*math.cos(i*0.03))) for i in range(48000*8)); w.writeframes(buf); w.close()\''
                )
            cmd = f'"{lbin}" --silent -V 2 "{wavf}" "{bench_tmp}/t.mp3"'
    elif pkg == "ffmpeg":
        fbin = os.path.join(root_dir, "usr/bin/ffmpeg")
        if os.path.isfile(fbin):
            cmd = f'"{fbin}" -y -loglevel error -f lavfi -i testsrc2=size=1280x720:rate=30:duration=4 -c:v libx264 -preset fast "{bench_tmp}/t.mp4" && "{fbin}" -y -loglevel error -i "{bench_tmp}/t.mp4" -f null -'
    elif pkg == "libwebp":
        cwebp = os.path.join(root_dir, "usr/bin/cwebp")
        dwebp = os.path.join(root_dir, "usr/bin/dwebp")
        if os.path.isfile(cwebp) and os.path.isfile(dwebp):
            ppm = os.path.join(bench_tmp, "img.ppm")
            if not os.path.exists(ppm):
                run_cmd(f'python3 -c \'open("{ppm}","wb").write(b"P6\\n1024 1024\\n255\\n"+bytes(((x^y)&255) for y in range(1024) for x in range(1024) for _ in range(3)))\'')
            cmd = f'"{cwebp}" -quiet -q 80 "{ppm}" -o "{bench_tmp}/t.webp" && "{dwebp}" -quiet "{bench_tmp}/t.webp" -ppm -o "{bench_tmp}/out.ppm"'
    elif pkg == "libjpeg-turbo":
        cjpeg = os.path.join(root_dir, "usr/bin/cjpeg")
        djpeg = os.path.join(root_dir, "usr/bin/djpeg")
        if os.path.isfile(cjpeg) and os.path.isfile(djpeg):
            ppm = os.path.join(bench_tmp, "img.ppm")
            if not os.path.exists(ppm):
                run_cmd(f'python3 -c \'open("{ppm}","wb").write(b"P6\\n1024 1024\\n255\\n"+bytes(((x^y)&255) for y in range(1024) for x in range(1024) for _ in range(3)))\'')
            cmd = f'for i in 1 2 3 4; do "{cjpeg}" -quality 85 "{ppm}" > "{bench_tmp}/t.jpg" && "{djpeg}" "{bench_tmp}/t.jpg" > "{bench_tmp}/out.ppm"; done'
    elif pkg == "python3.13":
        pbin = os.path.join(root_dir, "usr/bin/python3.13")
        if os.path.isfile(pbin):
            cmd = (
                f'"{pbin}" -c \'import json,re,zlib,sqlite3; '
                f'd=[{{"k":i,"v":"abc_"+str(i)}} for i in range(40000)]; '
                f's=json.dumps(d); d2=json.loads(s); '
                f'c=zlib.compress(s.encode()); assert zlib.decompress(c)==s.encode(); '
                f'assert len(re.findall(r"abc_[0-9]+", s))==40000\''
            )
    elif pkg == "zlib":
        # Shared library C harness loading libz.so.1 from LD_LIBRARY_PATH
        harness = os.path.join(bench_tmp, "zlib_bench")
        if not os.path.exists(harness) and os.path.exists("/usr/include/zlib.h"):
            c_src = os.path.join(bench_tmp, "zlib_bench.c")
            with open(c_src, "w", encoding="utf-8") as cf:
                cf.write(
                    '#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n#include <zlib.h>\n'
                    'int main(int argc, char **argv){\n'
                    '  FILE *f=fopen(argv[1],"rb"); if(!f) return 1;\n'
                    '  fseek(f,0,SEEK_END); long n=ftell(f); fseek(f,0,SEEK_SET);\n'
                    '  if(n>4*1024*1024) n=4*1024*1024;\n'
                    '  Bytef *in=malloc(n); fread(in,1,n,f); fclose(f);\n'
                    '  uLongf cn=compressBound(n); Bytef *c=malloc(cn), *out=malloc(n);\n'
                    '  for(int r=0;r<3;r++){\n'
                    '    uLongf cl=cn; if(compress2(c,&cl,in,n,6)!=Z_OK) return 2;\n'
                    '    uLongf ol=n; if(uncompress(out,&ol,c,cl)!=Z_OK || ol!=(uLongf)n) return 3;\n'
                    '  }\n'
                    '  if(memcmp(in,out,n)!=0) return 4;\n'
                    '  return 0;\n}\n'
                )
            run_cmd(["gcc", "-O2", c_src, "-lz", "-o", harness], timeout=30)
        if os.path.exists(harness):
            cmd = f'"{harness}" "{corpus}"'

    if not cmd:
        return False, False, None, "no-custom-bench"

    times = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        rc, out = run_cmd(cmd, env=env, timeout=120)
        dt = time.perf_counter() - t0
        if rc != 0:
            return True, False, None, f"bench-failed(rc={rc}): {out[-300:]}"
        times.append(dt)
    return True, True, round(statistics.median(times), 4), f"runs={[round(x,3) for x in times]}"


def build_variant(pkg, src_dir_orig, variant, work_dir, pgo_dir=None, pgo_mode=None):
    """
    Build one candidate variant of pkg in a fresh copy of src_dir_orig.
    Returns dict with ok, debs, text_kb, build_s, error.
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

    env["DEB_CFLAGS_MAINT_STRIP"] = "-g -mbranch-protection=standard" if pkg == "libgcrypt20" else STRIP_FLAGS
    env["DEB_CXXFLAGS_MAINT_STRIP"] = env["DEB_CFLAGS_MAINT_STRIP"]
    env["DEB_CFLAGS_MAINT_APPEND"] = cflags
    env["DEB_CXXFLAGS_MAINT_APPEND"] = cflags
    env["DEB_LDFLAGS_MAINT_APPEND"] = ldflags

    build_mode = "-B" if pkg == "xz-utils" else "-b"
    t0 = time.perf_counter()
    rc, out = run_cmd(["dpkg-buildpackage", "-us", "-uc", build_mode, f"-j{nproc}"], cwd=src_copy, env=env, timeout=900)
    dt = round(time.perf_counter() - t0, 1)

    if rc != 0:
        return {"ok": False, "build_s": dt, "error": out[-500:], "src_dir": src_copy, "vdir": vdir}

    debs = sorted(glob.glob(os.path.join(vdir, "*.deb")))
    if not debs:
        return {"ok": False, "build_s": dt, "error": "no .deb produced", "src_dir": src_copy, "vdir": vdir}

    root_dir = os.path.join(vdir, "root")
    extract_debs(debs, root_dir)
    text_kb = measure_elf_text_kb(root_dir)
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
    """Find candidate out-of-tree build directories created by dpkg-buildpackage."""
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
    """Run upstream testsuite (with untimed warmup so test compilation never pollutes timing). Returns (ok, median_s)."""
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
    """Probe dh_auto_test (root and detected out-of-tree builddirs). Leaves src_dir warmed up on success."""
    cmds = [["dh_auto_test"]]
    for rel_bd in find_out_of_tree_builddirs(src_dir):
        cmds.append(["dh_auto_test", f"--builddirectory={rel_bd}"])
    for cmd in cmds:
        test_env = env.copy()
        test_env["DEB_BUILD_OPTIONS"] = f"parallel={os.cpu_count() or 4}"
        test_env.pop("DEB_BUILD_PROFILES", None)
        # Untimed warmup (compiles check_PROGRAMS if needed)
        t0 = time.perf_counter()
        rc, _ = run_cmd(cmd, cwd=src_dir, env=test_env, timeout=120)
        w_dt = time.perf_counter() - t0
        if rc != 0 or w_dt < 0.15:
            continue
        # Verify post-warmup execution time is actually meaningful (>= 0.15s)
        t1 = time.perf_counter()
        rc2, _ = run_cmd(cmd, cwd=src_dir, env=test_env, timeout=90)
        e_dt = time.perf_counter() - t1
        if rc2 == 0 and e_dt >= 0.15:
            return cmd, round(e_dt, 4)
    return None, None


def autotune_package(pkg, work_root):
    log(f"================ AUTOTUNE: {pkg} ================")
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

    # Fetch source once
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

    # Fix qpdf libqpdf.pc.in if needed
    if pkg == "qpdf" and os.path.isfile(os.path.join(src_dir, "libqpdf/libqpdf.pc.in")):
        run_cmd(["sed", "-i", "s/@CRYPTO_PKG@//g", "libqpdf/libqpdf.pc.in"], cwd=src_dir)

    # Install build-deps once
    rc, out = run_cmd(["apt-get", "build-dep", "-y", "--allow-downgrades", "-P", "nocheck", "./"], cwd=src_dir, timeout=300)
    if rc != 0:
        rc, out = run_cmd(["apt-get", "build-dep", "-y", "--allow-downgrades", "-t", "trixie-backports", "-P", "nocheck", "./"], cwd=src_dir, timeout=300)
    if rc != 0:
        return {"source": src_name, "version": up_ver, "mandatory_arm64": is_mint, "method": "none", "recommendation": "failed", "error": f"build-dep failed: {out[-300:]}", "candidates": {}}

    candidates_out = {}

    # 1. Baseline A: Official Stock Debian / Pi OS arm64 binaries
    stock_root = None
    stock_text_kb = 0.0
    if not is_mint and bin_pkgs:
        stock_root, stock_text_kb = download_stock_binaries(bin_pkgs, work_dir)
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
    current_text_kb = 0.0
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
        res = build_variant(pkg, src_dir, spec, work_dir)
        if not res["ok"]:
            log(f"  ⚠️ {spec['id']} failed ({res['build_s']}s) -> retrying without LTO")
            fb = dict(spec, id=spec["id"].replace("_lto", ""), lto=False)
            res = build_variant(pkg, src_dir, fb, work_dir)
            spec = fb
        if res["ok"]:
            built_artifacts[spec["id"]] = (spec, res)
            log(f"  ✅ {spec['id']} built in {res['build_s']}s (text={res['text_kb']}KB)")
        else:
            candidates_out[spec["id"]] = {"id": spec["id"], "ok": False, "build_s": res["build_s"], "error": res.get("error", "")[-200:]}
            log(f"  ❌ {spec['id']} failed")

    # 3. Build Clang ThinLTO candidates (where supported)
    if pkg not in SKIP_CLANG_PKGS:
        clang_specs = [
            {"id": "clang_o2_thinlto", "compiler": "clang", "opt": "o2", "lto": True, "pgo": "none", "dsp_math": False},
            {"id": "clang_o3_thinlto", "compiler": "clang", "opt": "o3", "lto": True, "pgo": "none", "dsp_math": False},
        ]
        if pkg in FAST_MATH_DSP_PKGS:
            clang_specs.append({"id": "clang_o3_thinlto_dsp", "compiler": "clang", "opt": "o3", "lto": True, "pgo": "none", "dsp_math": True})
        for cspec in clang_specs:
            res = build_variant(pkg, src_dir, cspec, work_dir)
            if not res["ok"]:
                fb = dict(cspec, id=cspec["id"].replace("_thinlto", ""), lto=False)
                res = build_variant(pkg, src_dir, fb, work_dir)
                cspec = fb
            if res["ok"]:
                built_artifacts[cspec["id"]] = (cspec, res)
                log(f"  ✅ {cspec['id']} built in {res['build_s']}s (text={res['text_kb']}KB)")
            else:
                candidates_out[cspec["id"]] = {"id": cspec["id"], "ok": False, "build_s": res["build_s"]}
                log(f"  ⚠️ {cspec['id']} not compatible with clang (skipped)")

    # 4. Evaluate candidates (Custom Bench -> Upstream Testsuite -> Build+Size)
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

    # Tier 2: Try upstream dh_auto_test (root + out-of-tree builddirs) if no custom benchmark exists
    testsuite_cmd = None
    if first_check_custom is False and built_artifacts and pkg not in SKIP_PGO_PKGS:
        first_vid = next(iter(built_artifacts))
        _, first_res = built_artifacts[first_vid]
        testsuite_cmd, probe_med = detect_working_testsuite(first_res["src_dir"], first_res["env"])
        if testsuite_cmd and probe_med is not None:
            method = "testsuite"
            log(f"  🧪 Detected testsuite: {' '.join(testsuite_cmd)} (probe={probe_med}s)")
            # Also time stock & current LMDE libraries via LD_LIBRARY_PATH (first_res is already warmed up!)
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
                # Warm up every fresh candidate src_dir so test compilation NEVER pollutes timing!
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

    # 5a. 2-Pass PGO on top of the best GCC candidate (when custom-bench or testsuite works!)
    gcc_ok = [c for k, c in candidates_out.items() if k.startswith("gcc_") and c.get("ok")]
    if gcc_ok and method in ("custom-bench", "testsuite") and pkg not in SKIP_PGO_PKGS:
        best_gcc = min(gcc_ok, key=lambda c: (c["median_s"] if c.get("median_s") is not None else 999999, c.get("text_kb", 999999)))
        pgo_dir = os.path.join(work_dir, "pgo_gcc")
        os.makedirs(pgo_dir, exist_ok=True)
        os.chmod(pgo_dir, 0o777)
        pgo_spec = dict(best_gcc, id=f"{best_gcc['id']}_pgo", pgo="custom" if method == "custom-bench" else "check")
        log(f"  🎯 Testing 2-Pass GCC PGO on top of {best_gcc['id']} ({pgo_spec['pgo']})...")
        gen_res = build_variant(pkg, src_dir, dict(pgo_spec, id="pgo_gcc_gen"), work_dir, pgo_dir=pgo_dir, pgo_mode="generate")
        if gen_res["ok"]:
            if method == "custom-bench":
                _, g_ok, _, _ = run_custom_benchmark(pkg, gen_res["root_dir"], work_dir, repeats=1)
            else:
                g_ok, _ = run_testsuite_timing(gen_res["src_dir"], gen_res["env"], test_cmd=testsuite_cmd, repeats=1, warmup=False)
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

    # 5b. 2-Pass PGO on top of the best Clang candidate (LLVM profraw -> llvm-profdata merge -> ThinLTO+PGO!)
    clang_ok = [c for k, c in candidates_out.items() if k.startswith("clang_") and c.get("ok")]
    if clang_ok and method in ("custom-bench", "testsuite") and pkg not in SKIP_PGO_PKGS and shutil.which("llvm-profdata"):
        best_clang = min(clang_ok, key=lambda c: (c["median_s"] if c.get("median_s") is not None else 999999, c.get("text_kb", 999999)))
        pgo_clang_dir = os.path.join(work_dir, "pgo_clang")
        os.makedirs(pgo_clang_dir, exist_ok=True)
        os.chmod(pgo_clang_dir, 0o777)
        cpgo_spec = dict(best_clang, id=f"{best_clang['id']}_pgo", pgo="custom" if method == "custom-bench" else "check")
        log(f"  🎯 Testing 2-Pass Clang PGO on top of {best_clang['id']} ({cpgo_spec['pgo']})...")
        cgen_res = build_variant(pkg, src_dir, dict(cpgo_spec, id="pgo_clang_gen"), work_dir, pgo_dir=pgo_clang_dir, pgo_mode="generate")
        if cgen_res["ok"]:
            prof_env = {"LLVM_PROFILE_FILE": os.path.join(pgo_clang_dir, "prof_%p_%m.profraw")}
            if method == "custom-bench":
                _, c_ok, _, _ = run_custom_benchmark(pkg, cgen_res["root_dir"], work_dir, repeats=1, extra_env=prof_env)
            else:
                c_ok, _ = run_testsuite_timing(cgen_res["src_dir"], cgen_res["env"], test_cmd=testsuite_cmd, repeats=1, extra_env=prof_env, warmup=False)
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
                else:
                    log(f"  ⚠️ llvm-profdata merge failed: {m_out[-200:]}")
            else:
                log(f"  ⚠️ Clang PGO generated no .profraw files for {pkg}")
        else:
            log(f"  ⚠️ Clang PGO generate build failed for {pkg} (skipped)")

    # 6. Select Winner (Pi 5 Cortex-A76 aware: speed first, 1.5% L1i .text tiebreaker!)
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
        # Tiebreaker: within 1.5% of fastest -> pick smallest .text (64 KB L1i cache!), prefer GCC on tie
        near_best = [c for c in timed if c["median_s"] <= best_time * 1.015]
        winner = min(near_best, key=lambda c: (c.get("text_kb", 999999), 0 if c.get("compiler") == "gcc" else 1, c["median_s"]))
    else:
        # Build+Size: prefer working LTO with smallest .text footprint (L1i cache friendly)
        winner = min(valid_built, key=lambda c: (0 if c.get("lto") else 1, c.get("text_kb", 999999), 0 if c.get("compiler") == "gcc" else 1))

    # Compare vs 0_stock and 0_current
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


def sync_and_push_shard(results_dir, shard, total_shards, local_shard_pkgs, all_packages, pkg_label, gcc_ver, clang_ver, push=True, state_branch="autotune"):
    """
    Atomically write this shard's exclusive JSON, merge all shards, regenerate unified
    report/profiles/JSON, and push to state_branch with fetch-reset-retry (zero merge conflicts!).
    """
    results_path = os.path.join(results_dir, "autotune-results.json")
    profiles_path = os.path.join(results_dir, "package-profiles.conf")
    report_path = os.path.join(results_dir, "AUTOTUNE_REPORT.md")
    is_git = push and os.path.isdir(os.path.join(results_dir, ".git"))
    max_attempts = 12 if is_git else 1

    merged_done = 0
    for attempt in range(1, max_attempts + 1):
        if is_git:
            rc_f, _ = run_cmd(["git", "fetch", "--depth", "1", "origin", state_branch], cwd=results_dir, timeout=45)
            if rc_f == 0:
                run_cmd(["git", "reset", "--hard", "FETCH_HEAD"], cwd=results_dir, timeout=30)

        # Write ONLY our shard's exclusive file (overlaying our in-memory results onto any prior shard entries)
        sf_path = shard_file_path(results_dir, shard)
        os.makedirs(os.path.dirname(sf_path), exist_ok=True)
        existing_sf = load_results(sf_path)
        shard_pkgs = dict(existing_sf.get("packages", {}))
        shard_pkgs.update(local_shard_pkgs)
        shard_payload = {
            "schema_version": 2,
            "shard": shard,
            "total_shards": total_shards,
            "updated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            "gcc_version": gcc_ver,
            "clang_version": clang_ver,
            "packages": shard_pkgs,
        }
        with open(sf_path, "w", encoding="utf-8") as f:
            json.dump(shard_payload, f, indent=2, sort_keys=True)

        # Merge ALL shards and regenerate unified outputs
        merged = load_merged_results(results_dir)
        merged["gcc_version"] = gcc_ver
        merged["clang_version"] = clang_ver
        save_all_outputs(merged, results_path, profiles_path, report_path, all_packages, total_shards=total_shards)
        merged_done = sum(1 for p in all_packages if p in merged.get("packages", {}))

        if not is_git:
            return True, merged_done

        run_cmd(["git", "add", "shards", "autotune-results.json", "package-profiles.conf", "AUTOTUNE_REPORT.md"], cwd=results_dir, timeout=30)
        rc_d, _ = run_cmd(["git", "diff", "--cached", "--quiet"], cwd=results_dir, timeout=15)
        if rc_d == 0:
            return True, merged_done

        msg = f"chore(autotune): [S{shard}/{total_shards}] {pkg_label} ({merged_done}/{len(all_packages)})"
        c_rc, c_out = run_cmd(["git", "commit", "-m", msg], cwd=results_dir, timeout=30)
        if c_rc != 0:
            log(f"  ⚠️ [S{shard}] commit warning: {c_out[-160:]}")
            time.sleep(random.uniform(0.5, 2.0))
            continue

        p_rc, p_out = run_cmd(["git", "push", "origin", f"HEAD:{state_branch}"], cwd=results_dir, timeout=60)
        if p_rc == 0:
            log(f"  ☁️ [S{shard}/{total_shards}] Live-pushed {pkg_label} ({merged_done}/{len(all_packages)}) -> {state_branch} [attempt {attempt}]")
            return True, merged_done

        backoff = random.uniform(0.7, 3.0)
        log(f"  🔄 [S{shard}/{total_shards}] Push race (attempt {attempt}/{max_attempts}), retrying in {backoff:.1f}s...")
        time.sleep(backoff)

    log(f"  ⚠️ [S{shard}/{total_shards}] Could not push {pkg_label} after {max_attempts} attempts (kept in memory for next push)")
    return False, merged_done


def main():
    parser = argparse.ArgumentParser(description="LMDE 7 ARM64 Pi 5 Compiler Autotune Worker")
    parser.add_argument("--packages-file", default="packages.txt")
    parser.add_argument("--results-dir", default="./autotune-state")
    parser.add_argument("--max-seconds", type=int, default=2400, help="Soft batch time budget (default 40m)")
    parser.add_argument("--max-packages", type=int, default=6, help="Max packages per batch run")
    parser.add_argument("--shard", type=int, default=1, help="1-based worker shard index (default 1)")
    parser.add_argument("--total-shards", type=int, default=1, help="Total parallel worker shards (default 1)")
    parser.add_argument("--state-branch", default="autotune", help="Target git branch for autotune state")
    parser.add_argument("--only", default="", help="Comma-separated package subset to test/retest")
    parser.add_argument("--retest", action="store_true", help="Re-run packages even if already in results")
    parser.add_argument("--push-each", action="store_true", help="Git commit & push to autotune branch after every package")
    args = parser.parse_args()

    if args.total_shards < 1 or args.shard < 1 or args.shard > args.total_shards:
        log(f"❌ Invalid shard parameters: shard={args.shard}, total_shards={args.total_shards}")
        return 2

    all_packages = read_packages(args.packages_file)
    shard_packages = [p for i, p in enumerate(all_packages) if (i % args.total_shards) == (args.shard - 1)]

    gcc_ver = detect_gcc_version()
    clang_ver = detect_clang_version()
    log(f"🔧 [Shard {args.shard}/{args.total_shards}] Toolchain: GCC={gcc_ver} | Clang={clang_ver}")
    log(f"📋 [Shard {args.shard}/{args.total_shards}] Assigned {len(shard_packages)} / {len(all_packages)} packages")

    merged = load_merged_results(args.results_dir)
    sf_data = load_results(shard_file_path(args.results_dir, args.shard))
    local_shard_pkgs = dict(sf_data.get("packages", {}))

    if args.only:
        queue = [p.strip() for p in args.only.split(",") if p.strip()]
    else:
        queue = [p for p in shard_packages if args.retest or p not in merged["packages"]]

    if not queue:
        log(f"🎉 [Shard {args.shard}/{args.total_shards}] All assigned packages are complete!")
        if args.push_each:
            sync_and_push_shard(args.results_dir, args.shard, args.total_shards, local_shard_pkgs, all_packages, "sync", gcc_ver, clang_ver, push=True, state_branch=args.state_branch)
        gh_env = os.environ.get("GITHUB_ENV")
        if gh_env:
            total_done = sum(1 for p in all_packages if p in merged["packages"])
            with open(gh_env, "a", encoding="utf-8") as ef:
                ef.write("AUTOTUNE_PROCESSED=0\n")
                ef.write(f"AUTOTUNE_SHARD={args.shard}\n")
                ef.write(f"AUTOTUNE_TOTAL_SHARDS={args.total_shards}\n")
                ef.write("AUTOTUNE_SHARD_REMAINING=0\n")
                ef.write(f"AUTOTUNE_REMAINING={len(all_packages) - total_done}\n")
                ef.write(f"AUTOTUNE_DONE={total_done}\n")
                ef.write(f"AUTOTUNE_TOTAL={len(all_packages)}\n")
        return 0

    work_root = tempfile.mkdtemp(prefix=f"lmde-autotune-s{args.shard}-")
    os.chmod(work_root, 0o755)
    start_ts = time.time()
    processed = 0
    last_pushed_ok = True

    try:
        for pkg in queue:
            elapsed = time.time() - start_ts
            if processed > 0 and (elapsed >= args.max_seconds or processed >= args.max_packages):
                log(f"⏳ [Shard {args.shard}/{args.total_shards}] Batch budget reached ({int(elapsed)}s, {processed} pkgs). Stopping cleanly for next run.")
                break
            try:
                res = autotune_package(pkg, work_root)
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
            local_shard_pkgs[pkg] = res
            processed += 1
            last_pushed_ok, _ = sync_and_push_shard(
                args.results_dir, args.shard, args.total_shards,
                local_shard_pkgs, all_packages, pkg, gcc_ver, clang_ver,
                push=args.push_each, state_branch=args.state_branch,
            )
    finally:
        shutil.rmtree(work_root, ignore_errors=True)

    # Final sync guarantee if the last push had any transient issue
    if args.push_each and processed > 0 and not last_pushed_ok:
        sync_and_push_shard(
            args.results_dir, args.shard, args.total_shards,
            local_shard_pkgs, all_packages, "batch-final", gcc_ver, clang_ver,
            push=True, state_branch=args.state_branch,
        )

    final_merged = load_merged_results(args.results_dir)
    shard_remaining = sum(1 for p in shard_packages if p not in final_merged["packages"])
    total_done = sum(1 for p in all_packages if p in final_merged["packages"])
    total_remaining = len(all_packages) - total_done
    log(
        f"✅ [Shard {args.shard}/{args.total_shards}] Batch complete: processed={processed}, "
        f"shard_remaining={shard_remaining}, total={total_done}/{len(all_packages)}"
    )

    gh_env = os.environ.get("GITHUB_ENV")
    if gh_env:
        with open(gh_env, "a", encoding="utf-8") as ef:
            ef.write(f"AUTOTUNE_PROCESSED={processed}\n")
            ef.write(f"AUTOTUNE_SHARD={args.shard}\n")
            ef.write(f"AUTOTUNE_TOTAL_SHARDS={args.total_shards}\n")
            ef.write(f"AUTOTUNE_SHARD_REMAINING={shard_remaining}\n")
            ef.write(f"AUTOTUNE_REMAINING={total_remaining}\n")
            ef.write(f"AUTOTUNE_DONE={total_done}\n")
            ef.write(f"AUTOTUNE_TOTAL={len(all_packages)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
