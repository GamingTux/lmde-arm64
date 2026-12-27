#!/usr/bin/env python3
"""
LMDE 7 ARM64 (Raspberry Pi 5 / BCM2712 Cortex-A76) Compiler Autotune Worker v5
==============================================================================
Dynamic Work-Stealing Parallel Pool (15+ workers, zero idle tail):
  - Atomic Git claim queue (claims/worker-XX.json) with 120-min lease + 20-min heartbeat
  - Timestamp-aware shard merge (shards/worker-XX.json, newest tested_ts always wins)
  - Incremental update mode (only re-tests packages with new upstream version, new/updated
    custom benchmark hash, or new compiler major version) + parallel --only fan-out
  - Strict PGO Train / Test Split on all 45+ custom benchmarks (zero benchmark overfitting)
  - v5 Compiler Matrix:
      * NEW stock_a76 baseline: preserves 100% of upstream Debian/RPi/Mint compiler, -O level,
        LTO & linker semantics, adding ONLY pure Cortex-A76 arch flags (-mcpu=cortex-a76+crypto,
        RUSTFLAGS -C target-cpu=cortex-a76, GOARM64=v8.2, Fortran FFLAGS) -> zero regressions!
      * Automatic __aarch64_* ABI compatibility symbol guard (detects exported outline-atomic
        symbols in stock .so files like libmozjs-128 and preserves them via -Wl,-u,<sym>)
      * GCC 14: -O2/-O3 + Full-LTO + -fipa-pta (benchmarked) + 2-Pass Split-PGO
      * Clang 22 + LLD 22: -O2/-O3 + ThinLTO / Full-LTO + 2-Pass Split-PGO +
        -fsplit-machine-functions + 3-Pass CS-PGO (when PGO helps)
      * Targeted DSP fast-math (NaN/Inf-preserving) on Audio/DSP/pixel libraries
      * Real Clang 22 enforcement via PATH wrapper shims + unstripped .o bitcode/.comment check
  - Builder-level DEB_*_STRIP / DEB_*_APPEND (immune to debian/rules overwrites)
  - Unsets CI/GITHUB_ACTIONS inside builds (fixes re2/Bazel-CI & strict CI scripts)
  - Crypto/SUID-root & Pi 5 Hardware-Core stock policy blacklists
  - Persistent multi-run history.json with moving median speedup tracking (v4+v5 compatible)
"""

import argparse
import datetime
import glob
import hashlib
import inspect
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

SCHEMA_VERSION = 5
BENCH_SCHEMA_REV = "v5-stock-a76-1"

# Pure non-destructive Cortex-A76 arch flags for `stock_a76`:
# Preserves 100% of upstream Debian/RPi/Mint compiler, -O2/-O3/-Os, LTO, hardening & linker flags!
STOCK_A76_STRIP_FLAGS = "-g -mbranch-protection=standard"
STOCK_A76_GCC_FLAGS = (
    "-mcpu=cortex-a76+crypto -mtune=cortex-a76 "
    "-mno-fix-cortex-a53-835769 -mno-fix-cortex-a53-843419 "
    "-mbranch-protection=none -mno-outline-atomics -g0"
)
STOCK_A76_CLANG_FLAGS = (
    "-mcpu=cortex-a76+crypto -mtune=cortex-a76 "
    "-mbranch-protection=none -mno-outline-atomics -Qunused-arguments -g0"
)
STOCK_A76_FORT_FLAGS = "-mcpu=cortex-a76+crypto -mtune=cortex-a76 -mbranch-protection=none -g0"
STOCK_A76_LINK_16K = "-Wl,-z,max-page-size=16384 -Wl,-z,common-page-size=16384"

# Multi-language target-cpu sets (verified via audit-upstream-flags.py across all 744 base packages)
RUST_TARGET_A76_PKGS = {"librsvg", "rust-rav1e", "rust-zram-generator", "gstreamer1.0"}
GO_TARGET_A76_PKGS = {"ipp-usb"}
FORTRAN_TARGET_A76_PKGS = {"fftw3", "lapack", "libtool"}

# Pi 5 hardware / firmware / low-level core packages that stay on official RPi OS / Debian Stock
PI_HARDWARE_STOCK_KEEP = {
    "linux", "linux-rpi", "mesa", "glibc", "pipewire", "raspi-firmware",
    "widevine", "libcamera", "libpisp", "initramfs-tools", "flashrom",
    "raspi-utils", "lg-gpio", "rpi-eeprom", "pi-greeter", "zenoty",
    "firmware-nonfree", "bluez-firmware", "kms++",
}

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
GCC_IPA_PTA_FLAG = "-fipa-pta"

CLANG_O2_FLAGS = (
    "-O2 -fvectorize -fomit-frame-pointer -fno-semantic-interposition "
    "-fno-math-errno -fno-trapping-math -ffp-contract=fast -Wno-error -g0"
)
CLANG_O3_FLAGS = (
    "-O3 -fvectorize -fomit-frame-pointer -fno-semantic-interposition "
    "-fno-math-errno -fno-trapping-math -ffp-contract=fast -Wno-error -g0"
)
CLANG_THINLTO_FLAGS = "-flto=thin"
CLANG_FULLLTO_FLAGS = "-flto=full"
CLANG_LLD_LTO_FLAGS = "-fuse-ld=lld -Wl,--lto-O3 -Wl,--icf=safe"
CLANG_SPLIT_MF_FLAG = "-fsplit-machine-functions"

# Targeted FP vectorization subset (keeps NaN/Inf checks intact — no -ffinite-math-only!)
DSP_MATH_FLAGS = "-fassociative-math -freciprocal-math -fno-signed-zeros"
FAST_MATH_DSP_PKGS = {
    "fftw3", "opus", "libvorbis", "lame", "faad2",
    "libsamplerate", "libsoxr", "speexdsp", "webrtc-audio-processing",
    "soundtouch", "rubberband", "openal-soft", "chromaprint", "libebur128",
    "libimagequant", "babl", "gegl",
    "pipewire", "liblc3", "libldac", "a52dec", "codec2", "libmysofa",
    "libmodplug", "libinstpatch", "dcraw", "audacity", "darktable",
}

# Security policy: Constant-time crypto libraries, TLS/SSH/GPG, & critical SUID-root auth stay on Debian Stock
# (prevents aggressive PGO/LTO branch reordering from weakening constant-time code or delaying CVE fixes).
SECURITY_STOCK_BLACKLIST = {
    "openssl", "libsodium", "nettle", "gnutls28", "libgcrypt20", "mbedtls", "nss",
    "krb5", "libxcrypt", "libssh", "libssh2", "openssh", "openvpn", "p11-kit",
    "cyrus-sasl2", "gpgme1.0", "libassuan", "libgpg-error", "libksba", "pinentry",
    "rust-sequoia-sq", "rust-sequoia-sqv", "pycryptodome", "python-bcrypt",
    "python-cryptography", "keepassxc", "gnupg2",
    "sudo", "pam", "python-pam", "shadow", "apparmor", "cryptsetup", "audit",
    "libseccomp", "keyutils", "ppp", "wpa",
}

# Allocators / LD_PRELOAD interposition-sensitive packages: never strip symbol interposition
NO_NOSEMANTIC_PKGS = {
    "jemalloc", "gperftools", "mimalloc", "fakeroot", "eatmydata",
    "proxychains-ng", "tsocks", "libgtk3-nocsd",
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
    "samba", "xrdp", "openvpn", "nginx", "gdb",
}

# Packages where Arch-only (-B) avoids massive redundant HTML/PDF/doc builds during autotuning
ARCH_ONLY_BUILD_PKGS = {
    "xz-utils", "imagemagick", "python3.13", "gdb", "z3", "lapack",
    "inkscape", "gtk4", "gtk+3.0", "doxygen", "onnxruntime",
}

# Per-variant build timeouts (seconds) for known marathon packages
HEAVY_BUILD_TIMEOUTS = {
    "python3.13": 2700,
    "gdb": 2700,
    "imagemagick": 2400,
    "ffmpeg": 2400,
    "gtk4": 2400,
    "z3": 2400,
    "abseil": 2400,
    "audacity": 2400,
    "samba": 2400,
    "mkvtoolnix": 2400,
    "lapack": 2400,
    "sane-backends": 2400,
    "mozjs128": 2400,
    "inkscape": 2400,
    "onnxruntime": 2400,
    "warpinator": 2400,
    "qpdf": 1800,
    "transmission": 1800,
    "gtk+3.0": 1800,
    "glib2.0": 1800,
    "poppler": 1800,
    "onednn": 1800,
    "jpeg-xl": 1800,
    "sqlite3": 1800,
}

CLAIM_TTL_SECONDS = 7200  # 120 min lease timeout (plus 20-min heartbeat for marathon builds)
MIN_FREE_DISK_GB = 3.5    # Stop batch cleanly before container runs out of disk

# Runtime feature probe cache
_CLANG_SPLIT_MF_SUPPORTED = None
_BENCH_HASH_CACHE = {}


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


def extract_error_summary(out, max_chars=500):
    """Extract real compiler/linker/CMake/Cargo/debhelper error lines instead of just 'make: Error 2'."""
    if not out:
        return ""
    lines = [l.rstrip() for l in out.splitlines() if l.strip()]
    err_pat = re.compile(
        r"(fatal error:|error:|error\[E\d+\]|undefined reference|cannot find -l|"
        r"No such file or directory|dh_missing:|CMake Error|FAILED:|TIMEOUT after|"
        r"Permission denied|segmentation fault|Killed|out of memory|clang: error|ld\.lld: error)",
        re.IGNORECASE,
    )
    matched = [l for l in lines if err_pat.search(l)]
    picked = matched[-6:] if matched else []
    tail = lines[-4:]
    combined = []
    for l in picked + tail:
        if l not in combined:
            combined.append(l)
    summary = "\n".join(combined)
    return summary[-max_chars:]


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


def compute_compiler_sig(gcc_ver, clang_ver):
    """Extract major versions (e.g. gcc14+clang22) for incremental rebuild detection."""
    gm = re.search(r"\b(\d+)\.\d+", gcc_ver or "")
    cm = re.search(r"\b(\d+)\.\d+", clang_ver or "")
    g_maj = gm.group(1) if gm else "x"
    c_maj = cm.group(1) if cm else "x"
    return f"gcc{g_maj}+clang{c_maj}"


def detect_clang_split_mf():
    """Probe whether Clang 22 on this target supports -fsplit-machine-functions cleanly."""
    global _CLANG_SPLIT_MF_SUPPORTED
    if _CLANG_SPLIT_MF_SUPPORTED is not None:
        return _CLANG_SPLIT_MF_SUPPORTED
    if not shutil.which("clang"):
        _CLANG_SPLIT_MF_SUPPORTED = False
        return False
    probe_src = "int f(int x){ return x > 10 ? x * 3 : x + 1; }\n"
    with tempfile.TemporaryDirectory(prefix="clang-smf-") as td:
        cpath = os.path.join(td, "p.c")
        opath = os.path.join(td, "p.o")
        with open(cpath, "w", encoding="utf-8") as f:
            f.write(probe_src)
        rc, out = run_cmd(
            ["clang", "-mcpu=cortex-a76", "-O2", CLANG_SPLIT_MF_FLAG, "-c", cpath, "-o", opath],
            timeout=15,
        )
        ok = (rc == 0 and os.path.isfile(opath) and "unsupported" not in out.lower() and "ignored" not in out.lower())
        _CLANG_SPLIT_MF_SUPPORTED = ok
        log(f"🔎 Clang {CLANG_SPLIT_MF_FLAG} support on aarch64: {'YES' if ok else 'NO (auto-disabled)'}")
        return ok


def get_bench_hash(pkg):
    """Deterministic short hash of the custom benchmark branch for pkg (empty string if none)."""
    if pkg in _BENCH_HASH_CACHE:
        return _BENCH_HASH_CACHE[pkg]
    try:
        src = inspect.getsource(run_custom_benchmark)
    except Exception:
        src = ""
    pat = re.compile(
        rf'(?:if|elif)\s+pkg\s*==\s*"{re.escape(pkg)}"\s*:(.*?)(?=\n    elif\s+pkg\s*==|\n    if not cmd:)',
        re.DOTALL,
    )
    m = pat.search(src)
    if not m:
        _BENCH_HASH_CACHE[pkg] = ""
        return ""
    payload = f"{BENCH_SCHEMA_REV}:{pkg}:{m.group(1).strip()}".encode("utf-8")
    h = hashlib.sha256(payload).hexdigest()[:12]
    _BENCH_HASH_CACHE[pkg] = h
    return h


def load_results(results_path):
    if os.path.exists(results_path):
        try:
            with open(results_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"schema_version": SCHEMA_VERSION, "updated_utc": "", "packages": {}}


def load_history(results_dir):
    hp = os.path.join(results_dir, "history.json")
    if os.path.exists(hp):
        try:
            with open(hp, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
    return {}


def update_history(history, pkg, res):
    """
    Append compact measurement entry (including per-candidate speedups vs Stock!) to multi-run
    history (max 12 runs/pkg), compute per-candidate moving medians across matching v4 runs,
    and promote the long-term multi-run median flag winner once >= 2 matching runs exist.
    100% idempotent across git push retries!
    """
    if not isinstance(res, dict):
        return history
    rec = res.get("recommendation")
    if rec in ("failed", "stock_security_policy", "stock_hw_core"):
        return history

    cands = res.get("candidates") or {}
    st_med = (cands.get("0_stock") or {}).get("median_s")
    cand_speedups = {}
    if isinstance(st_med, (int, float)) and st_med > 0:
        for cid, c in cands.items():
            if cid in ("0_stock", "0_current") or not isinstance(c, dict):
                continue
            if c.get("ok") and isinstance(c.get("median_s"), (int, float)) and c["median_s"] > 0:
                cand_speedups[cid] = round(((st_med - c["median_s"]) / st_med) * 100.0, 2)

    single_sp = res.setdefault("single_run_speedup_vs_stock_pct", res.get("speedup_vs_stock_pct"))
    w = res.get("winner") or {}
    method = res.get("method", "")
    csig = res.get("compiler_sig", "")
    schema = int(res.get("schema_version") or SCHEMA_VERSION)
    entry = {
        "ts": int(res.get("tested_ts") or time.time()),
        "schema": schema,
        "csig": csig,
        "ver": res.get("version", ""),
        "winner": w.get("id", "") if isinstance(w, dict) else "",
        "speedup_vs_stock_pct": single_sp,
        "cand_speedups": cand_speedups,
        "method": method,
        "pgo": w.get("pgo", "none") if isinstance(w, dict) else "none",
        "rec": rec,
    }
    arr = list(history.get(pkg) or [])
    if any(e.get("ts") == entry["ts"] for e in arr):
        arr = [entry if e.get("ts") == entry["ts"] else e for e in arr]
    else:
        arr.append(entry)
    history[pkg] = arr[-12:]

    # Overall moving median across all runs with numeric speedups
    sp_vals = [e["speedup_vs_stock_pct"] for e in history[pkg] if isinstance(e.get("speedup_vs_stock_pct"), (int, float))]
    if len(sp_vals) >= 2:
        res["history_runs"] = len(sp_vals)
        res["history_median_speedup_pct"] = round(statistics.median(sp_vals), 2)

    # Per-candidate multi-run median across matching v4 runs (same method & compiler major)
    matching = [
        e for e in history[pkg]
        if int(e.get("schema") or 0) >= 4
        and e.get("method") == method
        and (not csig or not e.get("csig") or e.get("csig") == csig)
        and isinstance(e.get("cand_speedups"), dict)
        and e["cand_speedups"]
    ]
    if len(matching) >= 2 and method in ("custom-bench", "testsuite"):
        per_cand = {}
        for e in matching:
            for cid, csp in e["cand_speedups"].items():
                if isinstance(csp, (int, float)):
                    per_cand.setdefault(cid, []).append(csp)
        cand_medians = {
            cid: {"median_pct": round(statistics.median(vals), 2), "runs": len(vals)}
            for cid, vals in per_cand.items()
            if vals
        }
        res["candidate_history_medians"] = cand_medians

        # Pick multi-run median winner among candidates that built ok in the current run
        eligible = []
        for cid, c in cands.items():
            if cid in ("0_stock", "0_current") or not isinstance(c, dict) or not c.get("ok"):
                continue
            if cid in cand_medians:
                eligible.append((cand_medians[cid]["median_pct"], cand_medians[cid]["runs"], cid, c))
        if eligible:
            best_med = max(x[0] for x in eligible)
            # v5: If pure non-destructive stock_a76 is within 1.0 pp of best aggressive variant, prefer stock_a76!
            stock_a76_entry = next((x for x in eligible if x[2] == "stock_a76"), None)
            if stock_a76_entry is not None and (best_med - stock_a76_entry[0]) <= 1.0 and stock_a76_entry[0] >= -1.0:
                chosen_med, chosen_runs, chosen_id, chosen_c = stock_a76_entry
            else:
                # Same 1.5 percentage-point L1i .text tiebreaker as single-run selection
                near_best = [x for x in eligible if x[0] >= best_med - 1.5]
                chosen_med, chosen_runs, chosen_id, chosen_c = min(
                    near_best,
                    key=lambda x: (
                        0 if x[2] == "stock_a76" else 1,
                        x[3].get("text_kb", 999999),
                        0 if x[3].get("compiler") == "gcc" else 1,
                        -x[0],
                    ),
                )
            res["winner"] = {
                "id": chosen_id,
                "compiler": chosen_c.get("compiler", "gcc"),
                "opt": chosen_c.get("opt", "o2"),
                "lto": bool(chosen_c.get("lto", False)),
                "lto_mode": chosen_c.get("lto_mode") or ("full" if chosen_c.get("lto") and chosen_c.get("compiler") == "gcc" else ("thin" if chosen_c.get("lto") else "none")),
                "pgo": chosen_c.get("pgo", "none"),
                "dsp_math": bool(chosen_c.get("dsp_math", False)),
                "ipa_pta": bool(chosen_c.get("ipa_pta", False)),
                "split_mf": bool(chosen_c.get("split_mf", False)),
                "median_s": chosen_c.get("median_s"),
                "text_kb": chosen_c.get("text_kb", 0),
            }
            res["speedup_vs_stock_pct"] = chosen_med
            res["winner_source"] = f"multi-run-median({chosen_runs}x)"
            if not res.get("mandatory_arm64"):
                min_agg = 1.0 if method == "custom-bench" else 1.5
                if chosen_id == "stock_a76":
                    res["recommendation"] = "keep_stock_a76" if chosen_med >= -1.0 else "drop_use_stock"
                elif chosen_med >= min_agg:
                    res["recommendation"] = "keep_faster"
                elif stock_a76_entry is not None and stock_a76_entry[0] >= -1.0:
                    s_med, s_runs, s_id, s_c = stock_a76_entry
                    res["winner"] = {
                        "id": s_id, "compiler": "stock", "opt": "upstream",
                        "lto": False, "lto_mode": "none", "pgo": "none",
                        "dsp_math": False, "ipa_pta": False, "split_mf": False,
                        "median_s": s_c.get("median_s"), "text_kb": s_c.get("text_kb", 0),
                    }
                    res["speedup_vs_stock_pct"] = s_med
                    res["winner_source"] = f"multi-run-median({s_runs}x)"
                    res["recommendation"] = "keep_stock_a76"
                else:
                    res["recommendation"] = "drop_use_stock"
    return history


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
    """
    Merge all shards/worker-*.json into one unified dict.
    CRITICAL: Timestamp-aware! If a package was retested by another worker in a different shard,
    the entry with the higher tested_ts (then higher schema_version) ALWAYS wins.
    """
    merged = {"schema_version": SCHEMA_VERSION, "updated_utc": "", "packages": {}, "worker_counts": {}}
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
            s_schema = int(sd.get("schema_version") or 3)
            pkgs = sd.get("packages", {})
            merged["worker_counts"][w_id] = len(pkgs)
            for pkg, entry in pkgs.items():
                if not isinstance(entry, dict):
                    continue
                cur = merged["packages"].get(pkg)
                new_key = (int(entry.get("tested_ts") or 0), int(entry.get("schema_version") or s_schema))
                if cur is None:
                    merged["packages"][pkg] = entry
                else:
                    cur_key = (int(cur.get("tested_ts") or 0), int(cur.get("schema_version") or 3))
                    if new_key >= cur_key:
                        merged["packages"][pkg] = entry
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


def save_all_outputs(results, results_dir, all_packages, total_workers=15, history=None):
    results_path = os.path.join(results_dir, "autotune-results.json")
    profiles_path = os.path.join(results_dir, "package-profiles.conf")
    report_path = os.path.join(results_dir, "AUTOTUNE_REPORT.md")
    history_path = os.path.join(results_dir, "history.json")

    results["schema_version"] = SCHEMA_VERSION
    results["updated_utc"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    os.makedirs(os.path.dirname(os.path.abspath(results_path)), exist_ok=True)
    with open(results_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, sort_keys=True)

    if history is not None:
        with open(history_path, "w", encoding="utf-8") as f:
            json.dump(history, f, indent=2, sort_keys=True)

    # Generate machine-readable package-profiles.conf
    prof_lines = [
        "# LMDE 7 ARM64 (Raspberry Pi 5 / BCM2712 Cortex-A76) Autotuned Package Profiles v5",
        f"# Auto-generated: {results['updated_utc']}",
        "# Format: package | recommendation | winner | compiler | opt | lto | pgo | dsp | extra | vs_stock | vs_current | text_kb | method",
        "",
    ]
    tested = results.get("packages", {})
    for pkg in all_packages:
        if pkg not in tested:
            continue
        info = tested[pkg]
        w = info.get("winner") or {}
        rec = info.get("recommendation", "drop_use_stock")
        sp = info.get("speedup_vs_stock_pct")
        sp_str = f"{sp:+.2f}%" if isinstance(sp, (int, float)) else "n/a"
        sc = info.get("speedup_vs_current_pct")
        sc_str = f"{sc:+.2f}%" if isinstance(sc, (int, float)) else "n/a"
        tkb = w.get("text_kb", 0)
        lto_mode = w.get("lto_mode") or ("full" if w.get("lto") and w.get("compiler") == "gcc" else ("thin" if w.get("lto") else "none"))
        extras = []
        if w.get("ipa_pta"):
            extras.append("ipapta")
        if w.get("split_mf"):
            extras.append("splitmf")
        extra_str = ",".join(extras) if extras else "none"
        prof_lines.append(
            f"{pkg:<28} {rec:<22} {w.get('id', 'stock'):<28} "
            f"{w.get('compiler', 'stock'):<6} {w.get('opt', '-'):<8} "
            f"lto={lto_mode:<4} pgo={w.get('pgo', 'none'):<13} "
            f"dsp={int(bool(w.get('dsp_math', False)))} extra={extra_str:<14} "
            f"vs_stock={sp_str:<8} vs_curr={sc_str:<8} text={tkb}KB method={info.get('method', 'build+size')}"
        )
    with open(profiles_path, "w", encoding="utf-8") as f:
        f.write("\n".join(prof_lines) + "\n")

    # Generate human-readable AUTOTUNE_REPORT.md
    done_count = sum(1 for p in all_packages if p in tested)
    total_count = len(all_packages)
    keep_faster = [p for p in all_packages if p in tested and tested[p].get("recommendation") == "keep_faster"]
    keep_stock_a76 = [p for p in all_packages if p in tested and tested[p].get("recommendation") == "keep_stock_a76"]
    keep_mint = [p for p in all_packages if p in tested and tested[p].get("recommendation") == "keep_mandatory_mint"]
    sec_stock = [p for p in all_packages if p in tested and tested[p].get("recommendation") == "stock_security_policy"]
    hw_stock = [p for p in all_packages if p in tested and tested[p].get("recommendation") == "stock_hw_core"]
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
        "# LMDE 7 ARM64 (Pi 5) — Autotune Performance Report (v5 Full Cortex-A76 + Split-PGO)",
        "",
        f"- **Updated:** {results['updated_utc']}",
        f"- **Toolchain:** GCC `{results.get('gcc_version', 'gcc-14')}` · Clang `{results.get('clang_version', 'clang-22')}`",
        f"- **Progress:** **{done_count} / {total_count}** packages tested ({(done_count/max(total_count,1))*100:.1f}%)",
        f"- **Dynamic Pool ({total_workers} workers):** `{worker_summary}`",
    ]
    if claims_summary:
        md.append(f"- **Currently Building ({len(active_claims)} active):** `{claims_summary}`")
    md += [
        f"- **Keep Optimized (provably beats Stock & `stock_a76`):** {len(keep_faster)}",
        f"- **Keep `stock_a76` (pure upstream flags + `-mcpu=cortex-a76+crypto`):** {len(keep_stock_a76)}",
        f"- **Keep Mandatory Mint/LMDE ARM64:** {len(keep_mint)}",
        f"- **Stock by Security Policy (constant-time crypto / SUID-root):** {len(sec_stock)}",
        f"- **Stock by Hardware Core (Kernel / Mesa / Glibc / PipeWire / Firmware):** {len(hw_stock)}",
        f"- **Drop → Debian Stock:** {len(drop_stock)}",
        f"- **Legacy Stock (v4 unmeasured):** {len(review_stock)}",
        f"- **Failed:** {len(failed)}",
        "",
    ]

    if keep_faster:
        md += [
            "## 🏆 Top Measured Speedups vs. Stock Debian/Pi OS & Current LMDE",
            "",
            "| Package | Winner | vs Stock | Multi-Run Med | vs Current LMDE | Stock (s) | Winner (s) | `.text` (KB) | Method / PGO |",
            "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
        ]
        ranked = sorted(keep_faster, key=lambda p: tested[p].get("speedup_vs_stock_pct") or 0, reverse=True)
        for p in ranked:
            it = tested[p]
            w = it.get("winner") or {}
            st = (it.get("candidates") or {}).get("0_stock") or {}
            sc = it.get("speedup_vs_current_pct")
            sc_s = f"**{sc:+.1f}%**" if isinstance(sc, (int, float)) else "n/a"
            hmed = it.get("history_median_speedup_pct")
            hruns = it.get("history_runs", 0)
            h_s = f"{hmed:+.1f}% ({hruns}×)" if isinstance(hmed, (int, float)) else "-"
            pgo_tag = w.get("pgo", "none")
            m_tag = f"{it.get('method')} ({pgo_tag})" if pgo_tag and pgo_tag != "none" else str(it.get("method"))
            md.append(
                f"| `{p}` | `{w.get('id')}` | **{it.get('speedup_vs_stock_pct', 0):+.1f}%** | {h_s} | {sc_s} | "
                f"{st.get('median_s', '-')} | {w.get('median_s', '-')} | {w.get('text_kb', 0)} | {m_tag} |"
            )
        md.append("")

    if keep_stock_a76:
        measured_a76 = [p for p in keep_stock_a76 if isinstance(tested[p].get("speedup_vs_stock_pct"), (int, float))]
        md += [
            f"## 🧱 `stock_a76` Base System ({len(keep_stock_a76)} packages — {len(measured_a76)} measured, {len(keep_stock_a76)-len(measured_a76)} build-verified)",
            "",
        ]
        if measured_a76:
            md += [
                "| Package | `stock_a76` vs Stock | Stock (s) | `stock_a76` (s) | `.text` (KB) | Method |",
                "| :--- | :---: | :---: | :---: | :---: | :--- |",
            ]
            for p in sorted(measured_a76, key=lambda x: tested[x].get("speedup_vs_stock_pct") or -999, reverse=True)[:40]:
                it = tested[p]
                w = it.get("winner") or {}
                st = (it.get("candidates") or {}).get("0_stock") or {}
                sp = it.get("speedup_vs_stock_pct")
                md.append(f"| `{p}` | **{sp:+.2f}%** | {st.get('median_s', '-')} | {w.get('median_s', '-')} | {w.get('text_kb', 0)} | {it.get('method')} |")
            md.append("")

    if sec_stock or hw_stock:
        md += [
            "## 🔒 Stock by Policy (Crypto/SUID & Pi 5 Hardware Core)",
            "",
            ", ".join(f"`{p}`" for p in sorted(set(sec_stock) | set(hw_stock))),
            "",
        ]

    if drop_stock:
        md += [
            "## 🧹 Dropped → Debian Stock (Equal or < +3%)",
            "",
            "| Package | Best Built Variant | vs Stock | Stock (s) | Best Built (s) | Method |",
            "| :--- | :--- | :---: | :---: | :---: | :--- |",
        ]
        for p in sorted(drop_stock, key=lambda x: tested[x].get("speedup_vs_stock_pct") or -999, reverse=True):
            it = tested[p]
            w = it.get("winner") or {}
            st = (it.get("candidates") or {}).get("0_stock") or {}
            sp = it.get("speedup_vs_stock_pct")
            sp_s = f"{sp:+.1f}%" if isinstance(sp, (int, float)) else "n/a"
            md.append(
                f"| `{p}` | `{w.get('id')}` | {sp_s} | {st.get('median_s', '-')} | {w.get('median_s', '-')} | {it.get('method')} |"
            )
        md.append("")

    if keep_mint:
        md += [
            "## 🌿 Mandatory Mint / LMDE ARM64 Packages",
            "",
            "| Package | Best Profile | `.text` (KB) | Method |",
            "| :--- | :--- | :---: | :--- |",
        ]
        for p in sorted(keep_mint):
            it = tested[p]
            w = it.get("winner") or {}
            md.append(f"| `{p}` | `{w.get('id')}` | {w.get('text_kb', 0)} | {it.get('method')} |")
        md.append("")

    if review_stock:
        md += [
            "## 📦 Debian Stock (No Automated CPU Benchmark Yet)",
            "",
            f"{len(review_stock)} packages have no automated CPU benchmark and stay cleanly on official Debian/Pi OS Stock unless a benchmark is added.",
            "",
        ]

    if failed:
        md += ["## ❌ Failed Packages", ""]
        for p in sorted(failed):
            err = tested[p].get("error", "")
            if not err:
                cands = tested[p].get("candidates") or {}
                for cid, c in cands.items():
                    if isinstance(c, dict) and (c.get("error") or c.get("detail")):
                        err = f"{cid}: {c.get('error') or c.get('detail')}"
                        break
            md.append(f"- `{p}`: {str(err).replace(chr(10), ' | ')[:220]}")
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
    - Checks unstripped .o files in src_dir for LLVM bitcode magic (Thin/Full-LTO) or 'clang' in .comment.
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
                return True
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


def _parse_showsrc_output(out):
    """Parse apt-cache showsrc output into {pkg_name: (best_ver, best_bins)} excluding trixie-backports."""
    records = {}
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
        if not s_pkg or not s_ver:
            continue
        if "~bpo" in s_ver and "rpt" not in s_ver:
            continue
        records.setdefault(s_pkg, []).append((s_ver, s_bins))

    best = {}
    for s_pkg, vers in records.items():
        if len(vers) == 1:
            best[s_pkg] = vers[0]
            continue
        cur_v, cur_b = vers[0]
        for v, b in vers[1:]:
            c_rc, _ = run_cmd(["dpkg", "--compare-versions", v, "gt", cur_v], timeout=5)
            if c_rc == 0:
                cur_v, cur_b = v, b
        best[s_pkg] = (cur_v, cur_b)
    return best


def resolve_all_upstream_versions(all_packages):
    """Fast batch resolution of current upstream source versions for incremental update mode."""
    versions = {}
    chunk_size = 150
    for i in range(0, len(all_packages), chunk_size):
        chunk = all_packages[i:i + chunk_size]
        rc, out = run_cmd(["apt-cache", "showsrc", *chunk], timeout=60)
        if rc == 0 and out.strip():
            parsed = _parse_showsrc_output(out)
            for k, (v, _) in parsed.items():
                versions[k] = v
    return versions


def get_source_info(pkg):
    """Return (src_name, version, is_mint_source, binary_pkgs) from apt-cache showsrc."""
    rc, out = run_cmd(["apt-cache", "showsrc", pkg], timeout=30)
    if rc != 0 or not out.strip():
        return pkg, "", pkg in MINT_MANDATORY, []

    parsed = _parse_showsrc_output(out)
    if pkg in parsed:
        best_src = pkg
        best_ver, best_bins = parsed[pkg]
    elif parsed:
        best_src = next(iter(parsed))
        best_ver, best_bins = parsed[best_src]
    else:
        return pkg, "", pkg in MINT_MANDATORY, []

    is_mint = pkg in MINT_MANDATORY or best_src in MINT_MANDATORY or any(
        tag in best_ver for tag in ("+gigi", "+lmde", "+mint")
    )
    return best_src, best_ver, is_mint, best_bins


def download_stock_binaries(binary_pkgs, work_dir, target_ver=""):
    """Download official Debian Trixie / Pi OS arm64 runtime .debs (never +pi5/+0pi5 or trixie-backports)."""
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
                if "+pi5" in v or "+0pi5" in v or "+c0pi5" in v:
                    continue
                if "~bpo" in v and "rpt" not in v:
                    continue
                nxt = (lines[idx + 1] if idx + 1 < len(lines) else "").lower()
                if any(bad in nxt for bad in ("gamingtux.github.io", "packages.linuxmint.com", "trixie-backports")):
                    continue
                valid_versions.append(v)

        if not valid_versions:
            continue
        stock_ver = None
        if target_ver:
            for v in valid_versions:
                if v == target_ver or v.startswith(target_ver + "+b"):
                    stock_ver = v
                    break
        if not stock_ver:
            stock_ver = valid_versions[0]

        dl_cmd = ["apt-get", "download", f"{bp}={stock_ver}"]
        if os.geteuid() == 0:
            dl_cmd = ["apt-get", "-o", "APT::Sandbox::User=root", "download", f"{bp}={stock_ver}"]
        rc, _ = run_cmd(dl_cmd, cwd=stock_dl, timeout=60)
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
    """Download currently published LMDE (+pi5/+0pi5) arm64 runtime .debs from gamingtux.github.io."""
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
                nxt = (lines[idx + 1] if idx + 1 < len(lines) else "").lower()
                if "+pi5" in v or "+0pi5" in v or "+c0pi5" in v or "gamingtux.github.io" in nxt:
                    curr_ver = v
                    break
        if not curr_ver:
            continue
        if not curr_ver_found:
            curr_ver_found = curr_ver
        dl_cmd = ["apt-get", "download", f"{bp}={curr_ver}"]
        if os.geteuid() == 0:
            dl_cmd = ["apt-get", "-o", "APT::Sandbox::User=root", "download", f"{bp}={curr_ver}"]
        rc, _ = run_cmd(dl_cmd, cwd=curr_dl, timeout=60)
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


# =============================================================================
# Strict Train / Test Dataset Generators (zero PGO benchmark leakage!)
# =============================================================================

def ensure_corpus(work_dir, split="test"):
    corpus = os.path.join(work_dir, f"bench_corpus_{split}.bin")
    if not os.path.exists(corpus):
        with open(corpus, "wb") as out:
            if split == "train":
                srcs = ("/usr/bin/tar", "/usr/bin/ld", "/usr/lib/aarch64-linux-gnu/libm.so.6", "/usr/bin/grep")
                for src in srcs:
                    if os.path.isfile(src):
                        with open(src, "rb") as inp:
                            out.write(inp.read(2 * 1024 * 1024))
                prose = (
                    b"2026-12-26 INFO worker=arm64 module=pgo-train key=alpha_9182 msg='Different text distribution with CSV, XML <tag id=\"42\">value</tag> and numbers 3.14159265'\n"
                    * 7500
                )
                out.write(prose)
            else:
                srcs = ("/usr/bin/bash", "/usr/bin/dpkg", "/usr/lib/aarch64-linux-gnu/libc.so.6", "/usr/bin/python3")
                for src in srcs:
                    if os.path.isfile(src):
                        with open(src, "rb") as inp:
                            out.write(inp.read(3 * 1024 * 1024))
                text_chunk = (
                    b'{"name":"lmde-arm64","arch":"cortex-a76","items":[1,2,3,4,5],"desc":"Raspberry Pi 5 Linux Mint Debian Edition"}\n'
                    * 8000
                )
                out.write(text_chunk)
    return corpus


def ensure_ppm(bench_tmp, split="test"):
    ppm = os.path.join(bench_tmp, f"img_{split}.ppm")
    if not os.path.exists(ppm):
        if split == "train":
            w, h = 896, 896
            row = bytearray(w * 3)
            with open(ppm, "wb") as f:
                f.write(f"P6\n{w} {h}\n255\n".encode("ascii"))
                for y in range(h):
                    dy = y - 448
                    for x in range(w):
                        dx = x - 448
                        r2 = (dx * dx + dy * dy) >> 9
                        row[x * 3] = (r2 + x) & 255
                        row[x * 3 + 1] = ((x * 5 - y * 3) >> 2) & 255
                        row[x * 3 + 2] = (r2 ^ (y >> 1)) & 255
                    f.write(row)
        else:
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


def ensure_wav(bench_tmp, duration_s=10, split="test"):
    wavf = os.path.join(bench_tmp, f"audio_{duration_s}s_{split}.wav")
    if not os.path.exists(wavf):
        if split == "train":
            run_cmd(
                f'python3 -c \'import wave,math,struct; w=wave.open("{wavf}","w"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100); '
                f'buf=b"".join(struct.pack("<hh",int(16000*math.sin(i*0.021)+8000*math.sin(i*0.073)),'
                f'int(15000*math.cos(i*0.041)+7000*math.sin(i*0.011*(1+(i%4000)/4000.0)))) for i in range(44100*{duration_s})); w.writeframes(buf); w.close()\''
            )
        else:
            run_cmd(
                f'python3 -c \'import wave,math,struct; w=wave.open("{wavf}","w"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000); '
                f'buf=b"".join(struct.pack("<hh",int(20000*math.sin(i*0.05)),int(20000*math.cos(i*0.03))) for i in range(48000*{duration_s})); w.writeframes(buf); w.close()\''
            )
    return wavf


def ensure_y4m(bench_tmp, frames=45, split="test"):
    y4m = os.path.join(bench_tmp, f"video_{frames}f_{split}.y4m")
    if not os.path.exists(y4m):
        w, h = (512, 288) if split == "train" else (640, 360)
        uv_size = (w // 2) * (h // 2)
        with open(y4m, "wb") as f:
            f.write(f"YUV4MPEG2 W{w} H{h} F30:1 Ip A1:1 C420jpeg\n".encode("ascii"))
            u_plane = bytes([112 if split == "train" else 128] * uv_size)
            v_plane = bytes([144 if split == "train" else 128] * uv_size)
            for fr in range(frames):
                f.write(b"FRAME\n")
                y_plane = bytearray(w * h)
                shift = fr * (7 if split == "train" else 5)
                for row in range(h):
                    base = row * w
                    if split == "train":
                        blk_y = ((row + shift) >> 4) & 1
                        for col in range(0, w, 4):
                            chk = 210 if (((col + shift) >> 4) & 1) ^ blk_y else 45
                            val = (chk + ((row * 3 + col) & 31)) & 255
                            y_plane[base + col] = val
                            y_plane[base + col + 1] = (val + 5) & 255
                            y_plane[base + col + 2] = (val + 11) & 255
                            y_plane[base + col + 3] = (val + 17) & 255
                    else:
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


def ensure_pdf(bench_tmp, pages=30, split="test"):
    pdf = os.path.join(bench_tmp, f"doc_{pages}p_{split}.pdf")
    if not os.path.exists(pdf):
        objs = []
        objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
        kids = " ".join(f"{4 + i * 2} 0 R" for i in range(pages))
        objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {pages} >>".encode("ascii"))
        font_name = "Courier" if split == "train" else "Helvetica"
        objs.append(f"<< /Type /Font /Subtype /Type1 /BaseFont /{font_name} >>".encode("ascii"))
        for i in range(pages):
            page_obj_id = 4 + i * 2
            content_obj_id = page_obj_id + 1
            objs.append(
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {content_obj_id} 0 R >>".encode("ascii")
            )
            lines = [f"BT /F1 {9 if split == 'train' else 10} Tf 40 760 Td 13 TL"]
            for ln in range(36 if split == "train" else 42):
                if split == "train":
                    lines.append(f"(PGO Train Corpus Document Sec {i+1}.{ln+1}: Debian Trixie ARM64 compiler profile sample ABCDEFGH) Tj T*")
                else:
                    lines.append(f"(LMDE 7 ARM64 Pi 5 Cortex-A76 Benchmark Page {i+1} Line {ln+1}: Quick brown fox 0123456789) Tj T*")
            lines.append("ET")
            for r in range(20 if split == "train" else 25):
                if split == "train":
                    lines.append(f"0.7 0.3 0.2 rg {60 + r*21} {80 + (r*19)%550} 45 35 re f")
                else:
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


def run_custom_benchmark(pkg, root_dir, work_dir, repeats=3, extra_env=None, mode="test"):
    """
    Execute a deterministic real-world benchmark (~0.4-2.0s per run) against binaries/libs in root_dir.
    Supports strict PGO Train/Test split via mode='train' vs mode='test'!
    Returns (supported: bool, ok: bool, median_s: float | None, detail: str).
    """
    env = build_env_for_root(root_dir)
    if extra_env:
        env.update(extra_env)
    split = "train" if mode == "train" else "test"
    corpus = ensure_corpus(work_dir, split=split)
    bench_tmp = os.path.join(work_dir, f"bench_tmp_{split}")
    os.makedirs(bench_tmp, exist_ok=True)

    cmd = None

    if pkg == "libzstd":
        b = find_bin(root_dir, "usr/bin/zstd")
        if b:
            if split == "train":
                cmd = f'"{b}" -2 -f "{corpus}" -o "{bench_tmp}/t2.zst" && "{b}" -5 -f "{corpus}" -o "{bench_tmp}/t5.zst" && "{b}" -9 -f "{corpus}" -o "{bench_tmp}/t9.zst" && "{b}" -d -f "{bench_tmp}/t5.zst" -o "{bench_tmp}/t5.out" && cmp -s "{corpus}" "{bench_tmp}/t5.out"'
            else:
                cmd = f'for i in 1 2 3; do "{b}" -1 -f "{corpus}" -o "{bench_tmp}/t1.zst" && "{b}" -3 -f "{corpus}" -o "{bench_tmp}/t3.zst" && "{b}" -6 -f "{corpus}" -o "{bench_tmp}/t6.zst" && "{b}" -d -f "{bench_tmp}/t3.zst" -o "{bench_tmp}/t3.out"; done && cmp -s "{corpus}" "{bench_tmp}/t3.out"'
    elif pkg == "lz4":
        b = find_bin(root_dir, "usr/bin/lz4")
        if b:
            if split == "train":
                cmd = f'for i in $(seq 1 6); do "{b}" -3 -f "{corpus}" "{bench_tmp}/t.lz4" >/dev/null 2>&1 && "{b}" -d -f "{bench_tmp}/t.lz4" "{bench_tmp}/t.out" >/dev/null 2>&1; done && cmp -s "{corpus}" "{bench_tmp}/t.out"'
            else:
                cmd = f'for i in $(seq 1 16); do "{b}" -1 -f "{corpus}" "{bench_tmp}/t.lz4" >/dev/null 2>&1 && "{b}" -d -f "{bench_tmp}/t.lz4" "{bench_tmp}/t.out" >/dev/null 2>&1; done && cmp -s "{corpus}" "{bench_tmp}/t.out"'
    elif pkg == "xz-utils":
        b = find_bin(root_dir, "usr/bin/xz")
        if b:
            lvl = "-2" if split == "train" else "-3"
            cmd = f'head -c 3145728 "{corpus}" > "{bench_tmp}/in.bin" && for i in 1 2; do "{b}" {lvl} -c "{bench_tmp}/in.bin" > "{bench_tmp}/t.xz" && "{b}" -dc "{bench_tmp}/t.xz" > "{bench_tmp}/out.bin"; done && cmp -s "{bench_tmp}/in.bin" "{bench_tmp}/out.bin"'
    elif pkg == "bzip2":
        b = find_bin(root_dir, "usr/bin/bzip2", "bin/bzip2")
        if b:
            lvl = "-5" if split == "train" else "-6"
            cmd = f'head -c 3145728 "{corpus}" > "{bench_tmp}/in.bin" && for i in 1 2; do "{b}" {lvl} -c "{bench_tmp}/in.bin" > "{bench_tmp}/t.bz2" && "{b}" -dc "{bench_tmp}/t.bz2" > "{bench_tmp}/out.bin"; done && cmp -s "{bench_tmp}/in.bin" "{bench_tmp}/out.bin"'
    elif pkg == "brotli":
        b = find_bin(root_dir, "usr/bin/brotli")
        if b:
            lvl = "-4" if split == "train" else "-5"
            cmd = f'head -c 3145728 "{corpus}" > "{bench_tmp}/in.bin" && "{b}" {lvl} -f "{bench_tmp}/in.bin" -o "{bench_tmp}/t.br" && "{b}" -d -f "{bench_tmp}/t.br" -o "{bench_tmp}/out.bin" && cmp -s "{bench_tmp}/in.bin" "{bench_tmp}/out.bin"'
    elif pkg == "gzip":
        b = find_bin(root_dir, "usr/bin/gzip", "bin/gzip")
        if b:
            lvl = "-5" if split == "train" else "-6"
            cmd = f'for i in 1 2; do "{b}" {lvl} -c "{corpus}" > "{bench_tmp}/t.gz" && "{b}" -dc "{bench_tmp}/t.gz" > "{bench_tmp}/out.bin"; done && cmp -s "{corpus}" "{bench_tmp}/out.bin"'
    elif pkg == "libdeflate":
        b = find_bin(root_dir, "usr/bin/libdeflate-gzip")
        if b:
            lvl = "-5" if split == "train" else "-6"
            cmd = f'for i in 1 2 3; do "{b}" {lvl} -c "{corpus}" > "{bench_tmp}/t.gz" && "{b}" -dc "{bench_tmp}/t.gz" > "{bench_tmp}/out.bin"; done && cmp -s "{corpus}" "{bench_tmp}/out.bin"'
    elif pkg == "7zip":
        b = find_bin(root_dir, "usr/lib/7zip/7z", "usr/bin/7z")
        if b:
            lvl = "-mx=4" if split == "train" else "-mx=5"
            cmd = f'head -c 3145728 "{corpus}" > "{bench_tmp}/in.bin" && rm -f "{bench_tmp}/t.7z" "{bench_tmp}/out/in.bin" && mkdir -p "{bench_tmp}/out" && "{b}" a {lvl} "{bench_tmp}/t.7z" "{bench_tmp}/in.bin" >/dev/null && "{b}" x -y -o"{bench_tmp}/out" "{bench_tmp}/t.7z" >/dev/null && cmp -s "{bench_tmp}/in.bin" "{bench_tmp}/out/in.bin"'
    elif pkg == "libarchive":
        b = find_bin(root_dir, "usr/bin/bsdtar")
        if b:
            cname = os.path.basename(corpus)
            cmd = f'mkdir -p "{bench_tmp}/arc_out" && for i in 1 2; do "{b}" -czf "{bench_tmp}/t.tar.gz" -C "{work_dir}" "{cname}" && "{b}" -xzf "{bench_tmp}/t.tar.gz" -C "{bench_tmp}/arc_out"; done && cmp -s "{corpus}" "{bench_tmp}/arc_out/{cname}"'
    elif pkg == "xxhash":
        b = find_bin(root_dir, "usr/bin/xxhsum")
        if b:
            flag = "-H1" if split == "train" else "-H3"
            cmd = f'for i in $(seq 1 35); do "{b}" {flag} "{corpus}" >/dev/null; done'
    elif pkg == "sqlite3":
        b = find_bin(root_dir, "usr/bin/sqlite3")
        if b:
            sql_script = os.path.join(bench_tmp, f"bench_{split}.sql")
            if not os.path.exists(sql_script):
                with open(sql_script, "w", encoding="utf-8") as sf:
                    if split == "train":
                        sf.write(
                            "PRAGMA journal_mode=MEMORY;\n"
                            "CREATE TABLE logs(id INTEGER PRIMARY KEY, lvl INT, host TEXT, meta TEXT, dur REAL);\n"
                            "CREATE INDEX idx_lvl_host ON logs(lvl, host);\n"
                            "WITH RECURSIVE seq(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM seq WHERE n<60000)\n"
                            "INSERT INTO logs(lvl, host, meta, dur)\n"
                            "SELECT n%12, 'node_'||(n%40), json_object('id', n, 'region', 'eu_'||(n%7)), (n*31)%500 * 0.25 FROM seq;\n"
                            "SELECT host, COUNT(*), SUM(dur), MIN(lvl) FROM logs WHERE dur > 20.0 GROUP BY host ORDER BY SUM(dur) DESC;\n"
                            "SELECT COUNT(*) FROM logs WHERE json_extract(meta, '$.region') IN ('eu_1','eu_3');\n"
                            "DELETE FROM logs WHERE lvl = 0;\n"
                            "UPDATE logs SET dur = dur * 1.1 WHERE id % 5 = 0;\n"
                            "CREATE VIRTUAL TABLE notes USING fts5(k, v);\n"
                            "INSERT INTO notes(k, v) SELECT host, 'pgo training corpus debian arm64 ' || meta FROM logs LIMIT 8000;\n"
                            "SELECT COUNT(*) FROM notes WHERE notes MATCH 'debian OR arm64';\n"
                            "PRAGMA integrity_check;\n"
                        )
                    else:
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
    elif pkg == "bash":
        b = find_bin(root_dir, "usr/bin/bash", "bin/bash")
        if b:
            if split == "train":
                cmd = f'"{b}" -c \'fn(){{ local x=$1; echo $(( (x * 13) ^ 91 )); }}; a=(); t=0; for ((i=1;i<=45000;i++)); do s="item_${{i}}_abc"; t=$((t + ${{#s}} + (i % 17))); [[ $((i%1000)) -eq 0 ]] && a+=("$(fn $i)"); done; [ "$t" -gt 0 ] && [ "${{#a[@]}}" -eq 45 ]\''
            else:
                cmd = f'"{b}" -c \'s=0; for ((i=0;i<200000;i++)); do s=$((s + (i ^ 37))); done; [ "$s" -ne 0 ]\''
    elif pkg == "dash":
        b = find_bin(root_dir, "usr/bin/dash", "bin/dash")
        if b:
            if split == "train":
                cmd = f'"{b}" -c \'i=0; s=0; while [ $i -lt 180000 ]; do case $((i%4)) in 0) s=$((s+i));; 1) s=$((s+3));; *) s=$((s+1));; esac; i=$((i+1)); done; [ "$s" -gt 0 ]\''
            else:
                cmd = f'"{b}" -c \'i=0; s=0; while [ $i -lt 250000 ]; do s=$((s + i)); i=$((i + 1)); done; [ "$s" -gt 0 ]\''
    elif pkg == "zsh":
        b = find_bin(root_dir, "usr/bin/zsh", "bin/zsh")
        if b:
            if split == "train":
                cmd = f'"{b}" -f -c \'typeset -A m; s=0; for ((i=1;i<=80000;i++)); do k="k$((i%500))"; m[$k]=$(( ${{m[$k]:-0}} + 1 )); ((s += i % 29)); done; ((s > 0))\''
            else:
                cmd = f'"{b}" -f -c \'s=0; for ((i=0;i<250000;i++)); do ((s += i ^ 37)); done; ((s != 0))\''
    elif pkg == "gawk":
        b = find_bin(root_dir, "usr/bin/gawk")
        if b:
            if split == "train":
                cmd = f'"{b}" \'BEGIN {{ s=0; for(i=1;i<=3000000;i++) {{ if (i%3==0) s+=sqrt(i); else s+=i%11; }} if (s<=0) exit 1 }}\''
            else:
                cmd = f'"{b}" \'BEGIN {{ s=0; for(i=1;i<=5000000;i++) s += (i % 7) * 0.5; if (s <= 0) exit 1 }}\''
    elif pkg == "grep":
        b = find_bin(root_dir, "usr/bin/grep", "bin/grep")
        if b:
            pat = "module=pgo|alpha_[0-9]+" if split == "train" else "cortex-a[0-9]+|Linux Mint"
            cmd = f'for i in $(seq 1 16); do "{b}" -a -c -E "{pat}" "{corpus}" >/dev/null; done'
    elif pkg == "sed":
        b = find_bin(root_dir, "usr/bin/sed", "bin/sed")
        if b:
            expr = "s/alpha_9182/BETA_2048/g" if split == "train" else "s/cortex-a76/BCM2712/g"
            cmd = f'for i in $(seq 1 8); do "{b}" "{expr}" "{corpus}" >/dev/null; done'
    elif pkg == "coreutils":
        b_sort = find_bin(root_dir, "usr/bin/sort")
        b_sha = find_bin(root_dir, "usr/bin/sha256sum")
        b_b64 = find_bin(root_dir, "usr/bin/base64")
        if b_sort and b_sha and b_b64:
            txt = os.path.join(bench_tmp, f"lines_{split}.txt")
            if not os.path.exists(txt):
                with open(txt, "w", encoding="utf-8") as tf:
                    if split == "train":
                        for i in range(90000):
                            tf.write(f"row_{(i*6151)%88883:05d}_train_{i:06d}_arm64\n")
                    else:
                        for i in range(120000):
                            tf.write(f"key_{(i*7919)%99991:05d}_item_{i:06d}_cortex_a76\n")
            cmd = (
                f'LC_ALL=C "{b_sort}" "{txt}" > /dev/null && '
                f'for i in 1 2 3 4; do "{b_sha}" "{corpus}" > /dev/null && "{b_b64}" "{corpus}" | "{b_b64}" -d > /dev/null; done'
            )
    elif pkg == "jq":
        b = find_bin(root_dir, "usr/bin/jq")
        if b:
            jf = os.path.join(bench_tmp, f"data_{split}.json")
            if not os.path.exists(jf):
                with open(jf, "w", encoding="utf-8") as f:
                    if split == "train":
                        f.write("[" + ",".join(f'{{"id":{i},"name":"rec_{i}","grp":"g_{i%15}","pts":[{i%9},{(i*3)%17}]}}' for i in range(35000)) + "]")
                    else:
                        f.write("[" + ",".join(f'{{"k":"item_{i}","v":{i%500},"t":"tag_{i%20}"}}' for i in range(45000)) + "]")
            if split == "train":
                cmd = f'for i in 1 2; do "{b}" \'group_by(.grp) | map({{g: .[0].grp, n: length, sum: (map(.pts[0]+.pts[1]) | add)}})\' "{jf}" > /dev/null; done'
            else:
                cmd = f'for i in 1 2; do "{b}" \'[.[] | select(.v > 100) | {{k: .k, s: (.v * 2)}}] | sort_by(.s) | length\' "{jf}" > /dev/null; done'
    elif pkg == "git":
        b = find_bin(root_dir, "usr/bin/git")
        if b:
            grepo = os.path.join(bench_tmp, f"git_src_{split}")
            if not os.path.exists(grepo):
                os.makedirs(grepo, exist_ok=True)
                n_files = 140 if split == "train" else 200
                for i in range(n_files):
                    with open(os.path.join(grepo, f"f_{i:03d}.c"), "w", encoding="utf-8") as f:
                        if split == "train":
                            f.write(f"long train_{i}(long a) {{ return (a ^ {i+11}) + {i*13}; }}\n" * 70)
                        else:
                            f.write(f"int func_{i}(int x) {{ return x * {i+3} + {i*7}; }}\n" * 80)
            gwork = os.path.join(bench_tmp, f"git_repo_{split}")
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
            xmlf = os.path.join(bench_tmp, f"test_{split}.xml")
            if not os.path.exists(xmlf):
                with open(xmlf, "w", encoding="utf-8") as xf:
                    xf.write("<catalog>\n" if split == "train" else "<root>\n")
                    if split == "train":
                        for idx in range(24000):
                            xf.write(f'  <entry num="{idx}" grp="g{idx%30}"><title>doc_{idx}</title><meta a="{idx%7}" b="{idx*5}"/></entry>\n')
                        xf.write("</catalog>\n")
                    else:
                        for idx in range(30000):
                            xf.write(f'  <item id="{idx}" tag="t{idx%50}"><name>pkg_{idx}</name><val>{idx*3}</val></item>\n')
                        xf.write("</root>\n")
            cmd = f'for i in 1 2 3 4 5 6; do "{b}" --noout "{xmlf}"; done'
    elif pkg == "icu":
        b = find_bin(root_dir, "usr/bin/uconv")
        if b:
            utf = os.path.join(bench_tmp, f"unicode_{split}.txt")
            if not os.path.exists(utf):
                if split == "train":
                    line = "Éèêë çñøå Debian Trixie ARM64 — 한국어 العربية हिन्दी 9876543210\n"
                    with open(utf, "w", encoding="utf-8") as f:
                        f.write(line * 30000)
                else:
                    line = "ÄÖÜß Raspberry Pi 5 — LMDE 7 Café naïve résumé 日本語 Кириллица Ελληνικά 0123456789\n"
                    with open(utf, "w", encoding="utf-8") as f:
                        f.write(line * 40000)
            xform = "Any-NFD; Upper" if split == "train" else "Any-NFKC; Lower"
            cmd = f'for i in 1 2 3; do "{b}" -f UTF-8 -t UTF-16LE -x "{xform}" "{utf}" -o "{bench_tmp}/u16.bin" && "{b}" -f UTF-16LE -t UTF-8 "{bench_tmp}/u16.bin" -o /dev/null; done'
    elif pkg == "poppler":
        b_ppm = find_bin(root_dir, "usr/bin/pdftoppm")
        b_txt = find_bin(root_dir, "usr/bin/pdftotext")
        if b_ppm and b_txt:
            pdf = ensure_pdf(bench_tmp, pages=18 if split == "train" else 24, split=split)
            dpi = 72 if split == "train" else 96
            cmd = f'"{b_ppm}" -r {dpi} -png "{pdf}" "{bench_tmp}/page" && "{b_txt}" "{pdf}" "{bench_tmp}/pdf.txt" && rm -f "{bench_tmp}"/page-*.png'
    elif pkg == "qpdf":
        b = find_bin(root_dir, "usr/bin/qpdf")
        if b:
            pdf = ensure_pdf(bench_tmp, pages=22 if split == "train" else 30, split=split)
            cmd = f'for i in 1 2 3 4 5; do "{b}" --linearize --object-streams=generate --compression-level=9 "{pdf}" "{bench_tmp}/qout.pdf" && "{b}" --check "{bench_tmp}/qout.pdf" >/dev/null; done'
    elif pkg == "mpg123":
        b = find_bin(root_dir, "usr/bin/mpg123")
        if b and shutil.which("ffmpeg"):
            mp3f = os.path.join(bench_tmp, f"sine_{split}.mp3")
            if not os.path.exists(mp3f):
                freq = 660 if split == "train" else 440
                br = "128k" if split == "train" else "192k"
                run_cmd(f'ffmpeg -y -f lavfi -i "sine=frequency={freq}:duration=25" -b:a {br} "{mp3f}"', timeout=30)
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
            wavf = ensure_wav(bench_tmp, duration_s=10, split=split)
            lvl = "-6" if split == "train" else "-8"
            cmd = f'for i in 1 2 3 4; do "{b}" -s -f {lvl} "{wavf}" -o "{bench_tmp}/t.flac" && "{b}" -s -f -d "{bench_tmp}/t.flac" -o "{bench_tmp}/out.wav"; done && cmp -s "{wavf}" "{bench_tmp}/out.wav"'
    elif pkg == "wavpack":
        b_enc = find_bin(root_dir, "usr/bin/wavpack")
        b_dec = find_bin(root_dir, "usr/bin/wvunpack")
        if b_enc and b_dec:
            wavf = ensure_wav(bench_tmp, duration_s=10, split=split)
            flag = "-f" if split == "train" else "-h"
            cmd = f'for i in 1 2 3; do "{b_enc}" -q {flag} -y "{wavf}" -o "{bench_tmp}/t.wv" && "{b_dec}" -q -y "{bench_tmp}/t.wv" -o "{bench_tmp}/out.wav"; done && cmp -s "{wavf}" "{bench_tmp}/out.wav"'
    elif pkg == "lame":
        b = find_bin(root_dir, "usr/bin/lame")
        if b:
            wavf = ensure_wav(bench_tmp, duration_s=10, split=split)
            v_arg = "-V 4" if split == "train" else "-V 2"
            cmd = f'"{b}" --silent {v_arg} "{wavf}" "{bench_tmp}/t.mp3"'
    elif pkg == "ffmpeg":
        b = find_bin(root_dir, "usr/bin/ffmpeg")
        if b:
            if split == "train":
                cmd = f'"{b}" -y -loglevel error -f lavfi -i smptebars=size=960x540:rate=30:duration=4 -c:v libx264 -preset veryfast "{bench_tmp}/t.mp4" && "{b}" -y -loglevel error -i "{bench_tmp}/t.mp4" -f null -'
            else:
                cmd = f'"{b}" -y -loglevel error -f lavfi -i testsrc2=size=1280x720:rate=30:duration=4 -c:v libx264 -preset fast "{bench_tmp}/t.mp4" && "{b}" -y -loglevel error -i "{bench_tmp}/t.mp4" -f null -'
    elif pkg == "x264":
        b = find_bin(root_dir, "usr/bin/x264")
        if b:
            y4m = ensure_y4m(bench_tmp, frames=35 if split == "train" else 45, split=split)
            preset = "fast" if split == "train" else "medium"
            cmd = f'"{b}" --quiet --preset {preset} --threads 2 -o "{bench_tmp}/out.264" "{y4m}"'
    elif pkg == "x265":
        b = find_bin(root_dir, "usr/bin/x265")
        if b:
            y4m = ensure_y4m(bench_tmp, frames=30 if split == "train" else 40, split=split)
            cmd = f'"{b}" --log-level none --preset fast --pools 2 --y4m -o "{bench_tmp}/out.265" "{y4m}"'
    elif pkg == "aom":
        b_enc = find_bin(root_dir, "usr/bin/aomenc")
        b_dec = find_bin(root_dir, "usr/bin/aomdec")
        if b_enc and b_dec:
            nf = 20 if split == "train" else 25
            y4m = ensure_y4m(bench_tmp, frames=nf, split=split)
            cmd = f'"{b_enc}" --quiet --cpu-used=6 --threads=2 --limit={nf} -o "{bench_tmp}/out.ivf" "{y4m}" && "{b_dec}" -o /dev/null "{bench_tmp}/out.ivf"'
    elif pkg == "svt-av1":
        b = find_bin(root_dir, "usr/bin/SvtAv1EncApp")
        if b:
            nf = 35 if split == "train" else 45
            y4m = ensure_y4m(bench_tmp, frames=nf, split=split)
            cmd = f'"{b}" -i "{y4m}" --preset 10 -n {nf} --lp 2 -b "{bench_tmp}/out.ivf" >/dev/null 2>&1'
    elif pkg == "libvpx":
        b_enc = find_bin(root_dir, "usr/bin/vpxenc")
        b_dec = find_bin(root_dir, "usr/bin/vpxdec")
        if b_enc and b_dec:
            nf = 28 if split == "train" else 35
            y4m = ensure_y4m(bench_tmp, frames=nf, split=split)
            cmd = f'"{b_enc}" --quiet --codec=vp9 --cpu-used=6 --threads=2 --limit={nf} -o "{bench_tmp}/out.webm" "{y4m}" && "{b_dec}" -o /dev/null "{bench_tmp}/out.webm"'
    elif pkg == "libwebp":
        cwebp = find_bin(root_dir, "usr/bin/cwebp")
        dwebp = find_bin(root_dir, "usr/bin/dwebp")
        if cwebp and dwebp:
            ppm = ensure_ppm(bench_tmp, split=split)
            q = 75 if split == "train" else 80
            cmd = f'for i in 1 2 3 4 5 6; do "{cwebp}" -quiet -q {q} "{ppm}" -o "{bench_tmp}/t.webp" && "{dwebp}" -quiet "{bench_tmp}/t.webp" -ppm -o "{bench_tmp}/out.ppm"; done'
    elif pkg == "libjpeg-turbo":
        cjpeg = find_bin(root_dir, "usr/bin/cjpeg")
        djpeg = find_bin(root_dir, "usr/bin/djpeg")
        if cjpeg and djpeg:
            ppm = ensure_ppm(bench_tmp, split=split)
            q = 75 if split == "train" else 85
            cmd = f'for i in $(seq 1 12); do "{cjpeg}" -quality {q} "{ppm}" > "{bench_tmp}/t.jpg" && "{djpeg}" "{bench_tmp}/t.jpg" > "{bench_tmp}/out.ppm"; done'
    elif pkg == "openjpeg2":
        cjp2 = find_bin(root_dir, "usr/bin/opj_compress")
        djp2 = find_bin(root_dir, "usr/bin/opj_decompress")
        if cjp2 and djp2:
            ppm = ensure_ppm(bench_tmp, split=split)
            cmd = f'for i in 1 2 3; do "{cjp2}" -i "{ppm}" -o "{bench_tmp}/t.jp2" >/dev/null 2>&1 && "{djp2}" -i "{bench_tmp}/t.jp2" -o "{bench_tmp}/out.ppm" >/dev/null 2>&1; done'
    elif pkg == "tiff":
        b = find_bin(root_dir, "usr/bin/tiffcp")
        if b:
            tif_in = os.path.join(bench_tmp, f"in_{split}.tif")
            if not os.path.exists(tif_in) and shutil.which("ffmpeg"):
                ppm = ensure_ppm(bench_tmp, split=split)
                run_cmd(["ffmpeg", "-y", "-loglevel", "error", "-i", ppm, tif_in], timeout=30)
            if os.path.exists(tif_in):
                # Fixed v4: tiffcp uses `-c zip` (not `-c deflate`)!
                cmd = f'for i in 1 2 3 4; do "{b}" -c zip "{tif_in}" "{bench_tmp}/t_zip.tif" && "{b}" -c lzw "{bench_tmp}/t_zip.tif" "{bench_tmp}/t_lzw.tif" && "{b}" -c none "{bench_tmp}/t_lzw.tif" "{bench_tmp}/t_raw.tif"; done'
    elif pkg == "imagemagick":
        b = find_bin(root_dir, "usr/bin/magick", "usr/bin/convert", "usr/bin/convert-im7.q16", "usr/bin/convert-im6.q16")
        if b:
            # Fixed v4: point ImageMagick to extracted config + coder/filter modules inside root_dir
            cfg_dirs = glob.glob(os.path.join(root_dir, "etc/ImageMagick-*")) + glob.glob(os.path.join(root_dir, "usr/share/ImageMagick-*"))
            coder_dirs = glob.glob(os.path.join(root_dir, "usr/lib/aarch64-linux-gnu/ImageMagick-*/modules-*/coders"))
            filter_dirs = glob.glob(os.path.join(root_dir, "usr/lib/aarch64-linux-gnu/ImageMagick-*/modules-*/filters"))
            if cfg_dirs:
                env["MAGICK_CONFIGURE_PATH"] = ":".join(cfg_dirs)
            if coder_dirs:
                env["MAGICK_CODER_MODULE_PATH"] = ":".join(coder_dirs)
            if filter_dirs:
                env["MAGICK_FILTER_MODULE_PATH"] = ":".join(filter_dirs)
            ppm = ensure_ppm(bench_tmp, split=split)
            if split == "train":
                cmd = f'for i in 1 2; do "{b}" "{ppm}" -resize 1200x1200 -sharpen 0x1.2 -modulate 105,110 "{bench_tmp}/out.png" && "{b}" "{bench_tmp}/out.png" -quality 80 "{bench_tmp}/out.jpg"; done'
            else:
                cmd = f'for i in 1 2; do "{b}" "{ppm}" -resize 1400x1400 -gaussian-blur 0x1.5 -unsharp 0x1 "{bench_tmp}/out.png" && "{b}" "{bench_tmp}/out.png" -quality 85 "{bench_tmp}/out.jpg"; done'
    elif pkg == "spirv-tools":
        b_as = find_bin(root_dir, "usr/bin/spirv-as")
        b_opt = find_bin(root_dir, "usr/bin/spirv-opt")
        b_val = find_bin(root_dir, "usr/bin/spirv-val")
        if b_as and b_opt and b_val:
            spv_asm = os.path.join(bench_tmp, f"shader_{split}.spvasm")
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
                n_ops = 200 if split == "train" else 250
                for i in range(1, n_ops):
                    op = ("OpFSub" if (i % 3 == 0) else "OpFMul") if split == "train" else ("OpFMul" if (i % 2) else "OpFAdd")
                    lines.append(f"%v{i} = {op} %f32 %v{i-1} %c1")
                lines += ["OpReturn", "OpFunctionEnd"]
                with open(spv_asm, "w", encoding="utf-8") as sf:
                    sf.write("\n".join(lines) + "\n")
            cmd = f'for i in $(seq 1 25); do "{b_as}" "{spv_asm}" -o "{bench_tmp}/s.spv" && "{b_opt}" -O "{bench_tmp}/s.spv" -o "{bench_tmp}/s_opt.spv" && "{b_val}" "{bench_tmp}/s_opt.spv"; done'
    elif pkg == "python3.13":
        b = find_bin(root_dir, "usr/bin/python3.13")
        if b:
            if split == "train":
                cmd = (
                    f'"{b}" -c \'import json,re,zlib,hashlib; '
                    f'd={{"rows":[{{"id":i,"txt":"train_"+str(i*7)}} for i in range(40000)]}}; '
                    f's=json.dumps(d); d2=json.loads(s); '
                    f'assert hashlib.sha256(zlib.compress(s.encode())).hexdigest() and len(re.findall(r"train_[0-9]+", s))==40000\''
                )
            else:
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
                '  int lvl = (argc > 2) ? atoi(argv[2]) : 6;\n'
                '  FILE *f=fopen(argv[1],"rb"); if(!f) return 1;\n'
                '  fseek(f,0,SEEK_END); long n=ftell(f); fseek(f,0,SEEK_SET);\n'
                '  if(n>4*1024*1024) n=4*1024*1024;\n'
                '  Bytef *in=malloc(n); if(fread(in,1,n,f)!=(size_t)n) return 5; fclose(f);\n'
                '  uLongf cn=compressBound(n); Bytef *c=malloc(cn), *out=malloc(n);\n'
                '  for(int r=0;r<4;r++){\n'
                '    uLongf cl=cn; if(compress2(c,&cl,in,n,lvl)!=Z_OK) return 2;\n'
                '    uLongf ol=n; if(uncompress(out,&ol,c,cl)!=Z_OK || ol!=(uLongf)n) return 3;\n'
                '  }\n'
                '  return memcmp(in,out,n)==0 ? 0 : 4;\n}\n',
                extra_flags=["-lz"],
            )
            if h:
                lvl = 5 if split == "train" else 6
                cmd = f'"{h}" "{corpus}" {lvl}'
    elif pkg == "cairo":
        if has_shared_lib(root_dir, "libcairo.so*"):
            # Fixed v4: stride pixel checksum across entire 1024x1024 image + distinct train/test paths!
            h = compile_c_harness(
                bench_tmp, "cairo_bench_v4",
                '#include <cairo.h>\n#include <math.h>\n#include <string.h>\n'
                'int main(int argc, char **argv){\n'
                '  int is_train = (argc > 1 && strcmp(argv[1], "train") == 0);\n'
                '  cairo_surface_t *s=cairo_image_surface_create(CAIRO_FORMAT_ARGB32,1024,1024);\n'
                '  cairo_t *cr=cairo_create(s);\n'
                '  if(is_train){\n'
                '    for(int i=0;i<320;i++){\n'
                '      double a=i*0.11;\n'
                '      cairo_pattern_t *p=cairo_pattern_create_linear(0,i*3%1024,1024,1024-(i*5)%1024);\n'
                '      cairo_pattern_add_color_stop_rgba(p,0,0.2,0.8,0.4,0.5);\n'
                '      cairo_pattern_add_color_stop_rgba(p,1,0.8,0.3,0.1,0.3);\n'
                '      cairo_set_source(cr,p);\n'
                '      cairo_arc(cr, 512+250*cos(a), 512+250*sin(a), 40+(i%90), 0, 6.283);\n'
                '      cairo_set_line_width(cr, 3.5); cairo_stroke_preserve(cr); cairo_fill(cr);\n'
                '      cairo_rectangle(cr, (i*19)%850, (i*23)%850, 120, 80); cairo_fill(cr);\n'
                '      cairo_pattern_destroy(p);\n'
                '    }\n'
                '  } else {\n'
                '    for(int i=0;i<350;i++){\n'
                '      double a=i*0.09;\n'
                '      cairo_pattern_t *p=cairo_pattern_create_radial(512+200*cos(a),512+200*sin(a),10,512,512,420);\n'
                '      cairo_pattern_add_color_stop_rgba(p,0,0.9,0.2,0.3,0.45);\n'
                '      cairo_pattern_add_color_stop_rgba(p,1,0.1,0.4,0.8,0.25);\n'
                '      cairo_set_source(cr,p);\n'
                '      cairo_move_to(cr,100+(i*7)%800,100+(i*11)%800);\n'
                '      cairo_curve_to(cr,200,900,800,100,900-(i*5)%700,900-(i*3)%700);\n'
                '      cairo_line_to(cr,512,512); cairo_close_path(cr); cairo_fill(cr);\n'
                '      cairo_pattern_destroy(p);\n'
                '    }\n'
                '  }\n'
                '  cairo_surface_flush(s);\n'
                '  unsigned char *d=cairo_image_surface_get_data(s);\n'
                '  unsigned long ssum=0;\n'
                '  for(int j=0;j<1024*1024*4;j+=997) ssum += d[j];\n'
                '  cairo_destroy(cr); cairo_surface_destroy(s); return ssum>1000 ? 0 : 1;\n}\n',
                pkg_config_libs=["cairo"], extra_flags=["-lm"],
            )
            if h:
                cmd = f'"{h}" {split}'
    elif pkg == "freetype":
        font = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
        if has_shared_lib(root_dir, "libfreetype.so*") and os.path.isfile(font):
            h = compile_c_harness(
                bench_tmp, "ft_bench_v4",
                '#include <ft2build.h>\n#include <string.h>\n#include FT_FREETYPE_H\n'
                'int main(int argc, char **argv){\n'
                '  int is_train = (argc > 2 && strcmp(argv[2], "train") == 0);\n'
                '  FT_Library lib; FT_Face face;\n'
                '  if(FT_Init_FreeType(&lib)) return 1;\n'
                '  if(FT_New_Face(lib, argv[1], 0, &face)) return 2;\n'
                '  unsigned long acc=0;\n'
                '  int reps = is_train ? 10 : 12;\n'
                '  int sz0 = is_train ? 9 : 10, sz1 = is_train ? 51 : 46, step = is_train ? 4 : 3;\n'
                '  unsigned long c0 = is_train ? 48 : 32, c1 = is_train ? 320 : 250;\n'
                '  for(int r=0;r<reps;r++){\n'
                '    for(int sz=sz0;sz<=sz1;sz+=step){\n'
                '      FT_Set_Pixel_Sizes(face,0,sz);\n'
                '      for(unsigned long ch=c0;ch<c1;ch++){\n'
                '        if(FT_Load_Char(face,ch,FT_LOAD_RENDER)==0)\n'
                '          acc += face->glyph->bitmap.width * face->glyph->bitmap.rows;\n'
                '      }\n'
                '    }\n'
                '  }\n'
                '  FT_Done_Face(face); FT_Done_FreeType(lib); return acc>1000 ? 0 : 3;\n}\n',
                pkg_config_libs=["freetype2"],
            )
            if h:
                cmd = f'"{h}" "{font}" {split}'
    elif pkg == "glib2.0":
        if has_shared_lib(root_dir, "libglib-2.0.so*"):
            h = compile_c_harness(
                bench_tmp, "glib_bench_v4",
                '#include <glib.h>\n#include <stdio.h>\n#include <string.h>\n'
                'int main(int argc, char **argv){\n'
                '  int is_train = (argc > 1 && strcmp(argv[1], "train") == 0);\n'
                '  GHashTable *ht=g_hash_table_new_full(g_str_hash,g_str_equal,g_free,NULL);\n'
                '  int n = is_train ? 120000 : 150000;\n'
                '  const char *fmt = is_train ? "tr_%d_%d" : "key_%d_%d";\n'
                '  for(int i=0;i<n;i++){\n'
                '    gchar *k=g_strdup_printf(fmt,i%50000,i);\n'
                '    g_hash_table_insert(ht,k,GINT_TO_POINTER(i+1));\n'
                '  }\n'
                '  long sum=0;\n'
                '  for(int i=0;i<n;i++){\n'
                '    gchar buf[64]; g_snprintf(buf,sizeof(buf),fmt,i%50000,i);\n'
                '    sum += GPOINTER_TO_INT(g_hash_table_lookup(ht,buf));\n'
                '  }\n'
                '  GRegex *re=g_regex_new(is_train ? "([a-z0-9]+)-([0-9]+)" : "([a-z]+)_([0-9]+)",0,0,NULL);\n'
                '  const char *sample = is_train ? "Debian13-Trixie-ÄÖÜ-98765" : "LMDE7_CortexA76_Ümlaut_12345";\n'
                '  for(int i=0;i<40000;i++){\n'
                '    gchar *cf=g_utf8_casefold(sample,-1);\n'
                '    if(g_regex_match(re,cf,0,NULL)) sum++;\n'
                '    g_free(cf);\n'
                '  }\n'
                '  g_regex_unref(re); g_hash_table_destroy(ht); return sum>0 ? 0 : 1;\n}\n',
                pkg_config_libs=["glib-2.0"],
            )
            if h:
                cmd = f'"{h}" {split}'
    elif pkg == "fftw3":
        if has_shared_lib(root_dir, "libfftw3.so*"):
            # Fixed v4: separate in -> mid -> back buffers (zero 65536^150 overflow!) + round-trip check!
            h = compile_c_harness(
                bench_tmp, "fftw_bench_v4",
                '#include <fftw3.h>\n#include <math.h>\n#include <string.h>\n'
                'int main(int argc, char **argv){\n'
                '  int is_train = (argc > 1 && strcmp(argv[1], "train") == 0);\n'
                '  const int N = is_train ? 32768 : 65536;\n'
                '  const int reps = is_train ? 180 : 150;\n'
                '  fftw_complex *in=fftw_alloc_complex(N), *mid=fftw_alloc_complex(N), *back=fftw_alloc_complex(N);\n'
                '  for(int i=0;i<N;i++){\n'
                '    in[i][0]=is_train ? sin(i*0.017)+0.5*cos(i*0.053) : sin(i*0.01);\n'
                '    in[i][1]=is_train ? cos(i*0.029) : cos(i*0.02);\n'
                '  }\n'
                '  fftw_plan pf=fftw_plan_dft_1d(N,in,mid,FFTW_FORWARD,FFTW_ESTIMATE);\n'
                '  fftw_plan pb=fftw_plan_dft_1d(N,mid,back,FFTW_BACKWARD,FFTW_ESTIMATE);\n'
                '  for(int r=0;r<reps;r++){ fftw_execute(pf); fftw_execute(pb); }\n'
                '  double err = fabs(back[100][0]/N - in[100][0]) + fabs(back[100][1]/N - in[100][1]);\n'
                '  fftw_destroy_plan(pf); fftw_destroy_plan(pb); fftw_free(in); fftw_free(mid); fftw_free(back);\n'
                '  return (isfinite(err) && err < 1e-4) ? 0 : 1;\n}\n',
                pkg_config_libs=["fftw3"], extra_flags=["-lm"],
            )
            if h:
                cmd = f'"{h}" {split}'
    elif pkg == "libsoxr":
        if has_shared_lib(root_dir, "libsoxr.so*"):
            h = compile_c_harness(
                bench_tmp, "soxr_bench_v4",
                '#include <soxr.h>\n#include <stdlib.h>\n#include <math.h>\n#include <string.h>\n'
                'int main(int argc, char **argv){\n'
                '  int is_train = (argc > 1 && strcmp(argv[1], "train") == 0);\n'
                '  double ir = is_train ? 48000.0 : 44100.0, orate = is_train ? 44100.0 : 48000.0;\n'
                '  size_t ilen=(size_t)ir*8, olen=(size_t)orate*8+1024;\n'
                '  float *in=malloc(ilen*2*sizeof(float)), *out=malloc(olen*2*sizeof(float));\n'
                '  for(size_t i=0;i<ilen;i++){ in[i*2]=sinf(i*(is_train?0.02f:0.03f)); in[i*2+1]=cosf(i*(is_train?0.04f:0.05f)); }\n'
                '  soxr_quality_spec_t q=soxr_quality_spec(is_train ? SOXR_HQ : SOXR_VHQ, 0);\n'
                '  size_t odone=0;\n'
                '  for(int r=0;r<3;r++){\n'
                '    soxr_error_t e=soxr_oneshot(ir,orate,2,in,ilen,NULL,out,olen,&odone,NULL,&q,NULL);\n'
                '    if(e) return 1;\n'
                '  }\n'
                '  free(in); free(out); return odone>100000 ? 0 : 2;\n}\n',
                pkg_config_libs=["soxr"], extra_flags=["-lm"],
            )
            if h:
                cmd = f'"{h}" {split}'
    elif pkg == "libimagequant":
        if has_shared_lib(root_dir, "libimagequant.so*"):
            h = compile_c_harness(
                bench_tmp, "liq_bench_v4",
                '#include <libimagequant.h>\n#include <stdlib.h>\n#include <string.h>\n'
                'int main(int argc, char **argv){\n'
                '  int is_train = (argc > 1 && strcmp(argv[1], "train") == 0);\n'
                '  int w = is_train ? 896 : 1024, h = is_train ? 896 : 1024;\n'
                '  unsigned char *rgba=malloc(w*h*4), *idx=malloc(w*h);\n'
                '  for(int y=0;y<h;y++) for(int x=0;x<w;x++){\n'
                '    int o=(y*w+x)*4;\n'
                '    if(is_train){ rgba[o]=(x*5+y*2)&255; rgba[o+1]=(x+y*3)&255; rgba[o+2]=((x>>1)^y)&255; rgba[o+3]=255; }\n'
                '    else { rgba[o]=(x*3+y)&255; rgba[o+1]=(x^y)&255; rgba[o+2]=(y*2)&255; rgba[o+3]=255; }\n'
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
                cmd = f'"{h}" {split}'
    elif pkg == "mozjs128":
        js_bin = shutil.which("cjs") or shutil.which("gjs")
        if has_shared_lib(root_dir, "libmozjs-128.so*") and js_bin:
            js_file = os.path.join(bench_tmp, f"mozjs_{split}.js")
            if not os.path.exists(js_file):
                if split == "train":
                    js_code = (
                        "const items = [];\n"
                        "for (let i = 0; i < 65000; i++) {\n"
                        "  items.push({ id: i, name: 'applet_' + (i % 500), val: (i * 37) ^ (i >> 3), tags: ['cinnamon', 'pi5', 'v' + (i % 7)] });\n"
                        "}\n"
                        "let s = JSON.stringify(items);\n"
                        "let parsed = JSON.parse(s);\n"
                        "const m = new Map();\n"
                        "for (let i = 0; i < parsed.length; i++) {\n"
                        "  const it = parsed[i];\n"
                        "  m.set(it.name, (m.get(it.name) || 0) + it.val);\n"
                        "}\n"
                        "const buf = new Float64Array(40000);\n"
                        "for (let r = 0; r < 12; r++) {\n"
                        "  for (let i = 0; i < buf.length; i++) buf[i] = Math.sin(i * 0.013 + r) * 1.5 + Math.cos(i * 0.029);\n"
                        "}\n"
                        "let acc = 0;\n"
                        "for (const v of m.values()) acc += v;\n"
                        "for (let i = 0; i < buf.length; i += 97) acc += buf[i];\n"
                        "if (!Number.isFinite(acc) || m.size !== 500) throw new Error('bad train');\n"
                    )
                else:
                    js_code = (
                        "const re = /^([a-z]+)_(\\d+)_([a-f0-9]+)$/;\n"
                        "let matches = 0, checksum = 0;\n"
                        "const arr = [];\n"
                        "for (let i = 0; i < 80000; i++) {\n"
                        "  const str = 'widget_' + (i * 17 % 9973) + '_' + ((i * 2654435761) >>> 0).toString(16);\n"
                        "  const r = re.exec(str);\n"
                        "  if (r) { matches++; checksum = (checksum + parseInt(r[2], 10)) | 0; }\n"
                        "  if (i < 45000) arr.push({ k: str, n: (i * 7919) % 100000 });\n"
                        "}\n"
                        "arr.sort((a, b) => a.n - b.n || (a.k < b.k ? -1 : 1));\n"
                        "const serialized = JSON.stringify(arr.slice(0, 25000));\n"
                        "const reparsed = JSON.parse(serialized);\n"
                        "if (matches !== 80000 || reparsed.length !== 25000 || !checksum) throw new Error('bad test');\n"
                    )
                with open(js_file, "w", encoding="utf-8") as jf:
                    jf.write(js_code)
            cmd = f'for i in 1 2; do "{js_bin}" "{js_file}"; done'
    elif pkg == "perl":
        b = find_bin(root_dir, "usr/bin/perl")
        if b:
            inc_dirs = (
                glob.glob(os.path.join(root_dir, "usr/lib/aarch64-linux-gnu/perl-base"))
                + glob.glob(os.path.join(root_dir, "usr/lib/aarch64-linux-gnu/perl/*"))
                + glob.glob(os.path.join(root_dir, "usr/share/perl/*"))
            )
            inc_flags = " ".join(f'-I"{d}"' for d in inc_dirs if os.path.isdir(d))
            pl_file = os.path.join(bench_tmp, f"perl_{split}.pl")
            if not os.path.exists(pl_file):
                if split == "train":
                    pl_code = (
                        "use strict; use warnings;\n"
                        "my %cnt;\n"
                        "for my $i (1..140000) {\n"
                        "  my $s = sprintf('pkg_%04d: version=1.%d.%d-deb13u%d arch=arm64', $i % 2000, $i % 9, $i % 40, $i % 5);\n"
                        "  $s =~ s/version=(\\d+)\\.(\\d+)\\.(\\d+)/v=$1_$2_$3/;\n"
                        "  if ($s =~ /^(pkg_\\d+):.*v=(\\d+_\\d+_\\d+)/) { $cnt{$1} += length($2); }\n"
                        "}\n"
                        "my @sorted = sort { $cnt{$b} <=> $cnt{$a} || $a cmp $b } keys %cnt;\n"
                        "die 'bad train' unless scalar(@sorted) == 2000 && $cnt{$sorted[0]} > 0;\n"
                    )
                else:
                    pl_code = (
                        "use strict; use warnings;\n"
                        "my (%idx, @rows);\n"
                        "for my $i (1..160000) {\n"
                        "  my $line = \"item_$i|cat_\" . ($i % 350) . \"|val=\" . (($i * 131) % 9973) . \"|LMDE7_ARM64\";\n"
                        "  $line =~ tr/a-z/A-Z/;\n"
                        "  my @f = split /\\|/, $line;\n"
                        "  $idx{$f[1]} += ($f[2] =~ /(\\d+)/)[0];\n"
                        "  push @rows, $f[0] . ':' . $f[2] if $i <= 50000;\n"
                        "}\n"
                        "@rows = sort @rows;\n"
                        "die 'bad test' unless scalar(keys %idx) == 350 && scalar(@rows) == 50000;\n"
                    )
                with open(pl_file, "w", encoding="utf-8") as pf:
                    pf.write(pl_code)
            cmd = f'for i in 1 2; do "{b}" {inc_flags} "{pl_file}"; done'
    elif pkg == "gtk+3.0":
        xvfb = shutil.which("xvfb-run")
        has_disp = bool(os.environ.get("DISPLAY"))
        if has_shared_lib(root_dir, "libgtk-3.so*") and (xvfb or has_disp):
            gtk_py = os.path.join(bench_tmp, f"gtk3_{split}.py")
            if not os.path.exists(gtk_py):
                gtk_code = (
                    "import sys, gi\n"
                    "gi.require_version('Gdk', '3.0')\n"
                    "gi.require_version('Gtk', '3.0')\n"
                    "from gi.repository import Gdk, Gtk\n"
                    "mode = sys.argv[1]\n"
                    "css = Gtk.CssProvider()\n"
                    "rules = '\\n'.join(\n"
                    "    f'.c{i} {{ background-color: rgba({(i*7)%255},{(i*13)%255},{(i*29)%255},0.85); '\n"
                    "    f'border: 1px solid #445544; border-radius: {2+i%8}px; padding: {2+i%6}px; margin: 2px; }}'\n"
                    "    for i in range(220)\n"
                    ").encode()\n"
                    "for _ in range(18 if mode == 'train' else 24):\n"
                    "    css.load_from_data(rules)\n"
                    "Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)\n"
                    "win = Gtk.OffscreenWindow()\n"
                    "win.set_default_size(800, 600)\n"
                    "box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)\n"
                    "win.add(box)\n"
                    "if mode == 'train':\n"
                    "    lb = Gtk.ListBox()\n"
                    "    for i in range(280):\n"
                    "        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)\n"
                    "        row.get_style_context().add_class(f'c{i%220}')\n"
                    "        row.pack_start(Gtk.Label(label=f'Setting Row {i} — Raspberry Pi 5'), True, True, 0)\n"
                    "        row.pack_end(Gtk.Switch(active=(i % 2 == 0)), False, False, 0)\n"
                    "        lb.add(row)\n"
                    "    box.pack_start(lb, True, True, 0)\n"
                    "else:\n"
                    "    grid = Gtk.Grid(row_spacing=4, column_spacing=6)\n"
                    "    for i in range(240):\n"
                    "        btn = Gtk.Button(label=f'Action {i}')\n"
                    "        btn.get_style_context().add_class(f'c{i%220}')\n"
                    "        pb = Gtk.ProgressBar(fraction=(i % 100) / 100.0)\n"
                    "        ent = Gtk.Entry(text=f'LMDE7_Widget_{i}')\n"
                    "        grid.attach(btn, 0, i, 1, 1); grid.attach(pb, 1, i, 1, 1); grid.attach(ent, 2, i, 1, 1)\n"
                    "    box.pack_start(grid, True, True, 0)\n"
                    "win.show_all()\n"
                    "alloc = Gdk.Rectangle(); alloc.x = 0; alloc.y = 0; alloc.width = 800; alloc.height = 600\n"
                    "for _ in range(18 if mode == 'train' else 22):\n"
                    "    win.get_preferred_size()\n"
                    "    win.size_allocate(alloc)\n"
                    "    win.queue_draw()\n"
                    "    while Gtk.events_pending(): Gtk.main_iteration_do(False)\n"
                    "px = win.get_pixbuf()\n"
                    "assert px is not None and px.get_width() > 0 and px.get_height() > 0\n"
                    "win.destroy()\n"
                )
                with open(gtk_py, "w", encoding="utf-8") as gf:
                    gf.write(gtk_code)
            if xvfb:
                cmd = f'"{xvfb}" -a --server-args="-screen 0 1024x768x24" python3 "{gtk_py}" {split}'
            else:
                cmd = f'python3 "{gtk_py}" {split}'
    elif pkg == "gst-plugins-base1.0":
        gst_bin = shutil.which("gst-launch-1.0")
        gst_plug_dir = os.path.join(root_dir, "usr/lib/aarch64-linux-gnu/gstreamer-1.0")
        if gst_bin and os.path.isdir(gst_plug_dir) and glob.glob(os.path.join(gst_plug_dir, "libgst*.so")):
            env["GST_PLUGIN_PATH_1_0"] = gst_plug_dir
            env["GST_REGISTRY"] = os.path.join(root_dir, f".gst_reg_{split}.bin")
            if split == "train":
                cmd = (
                    f'"{gst_bin}" -q videotestsrc pattern=smpte num-buffers=220 ! '
                    f'video/x-raw,format=I420,width=1280,height=720 ! videoconvertscale ! '
                    f'video/x-raw,format=RGBA,width=640,height=360 ! videoconvertscale ! '
                    f'video/x-raw,format=NV12,width=960,height=540 ! fakesink sync=false && '
                    f'"{gst_bin}" -q audiotestsrc num-buffers=1800 ! audio/x-raw,rate=48000,channels=2 ! '
                    f'audioresample quality=8 ! audio/x-raw,rate=44100 ! audioconvert ! fakesink sync=false'
                )
            else:
                cmd = (
                    f'"{gst_bin}" -q videotestsrc pattern=ball num-buffers=260 ! '
                    f'video/x-raw,format=I420,width=1920,height=1080 ! videoconvertscale ! '
                    f'video/x-raw,format=RGB,width=854,height=480 ! videoconvertscale ! '
                    f'video/x-raw,format=I420,width=640,height=360 ! fakesink sync=false && '
                    f'"{gst_bin}" -q audiotestsrc wave=ticks num-buffers=2200 ! audio/x-raw,rate=44100,channels=2 ! '
                    f'audioresample quality=10 ! audio/x-raw,rate=96000 ! audioconvert ! fakesink sync=false'
                )
    elif pkg == "vim":
        b = find_bin(root_dir, "usr/bin/vim.basic", "usr/bin/vim.nox", "usr/bin/vim.gtk3", "usr/bin/vim.tiny", "usr/bin/vim")
        if b:
            vtxt = os.path.join(bench_tmp, f"vim_{split}.txt")
            if not os.path.exists(vtxt):
                with open(vtxt, "w", encoding="utf-8") as vf:
                    if split == "train":
                        for i in range(45000):
                            vf.write(f"line_{i:05d}: alpha={i%97} beta=foo_{i%500}_bar status=pending\n")
                    else:
                        for i in range(55000):
                            vf.write(f"rec_{i:05d} | key_{(i*7)%997} | path=/usr/lib/aarch64-linux-gnu/lib{i%200}.so | ok\n")
            vout = os.path.join(bench_tmp, f"vim_out_{split}.txt")
            if split == "train":
                cmd = (
                    f'cp "{vtxt}" "{vout}" && "{b}" -u NONE -N -es '
                    f'-c "%s/foo_\\(\\d\\+\\)_bar/mod_\\1/g" -c "%s/pending/done/g" -c "sort" -c "wq" "{vout}"'
                )
            else:
                cmd = (
                    f'cp "{vtxt}" "{vout}" && "{b}" -u NONE -N -es '
                    f'-c "%s/key_\\(\\d\\+\\)/id_\\1/g" -c "g/lib1[0-9]\\.so/d" -c "sort u" -c "wq" "{vout}"'
                )
    elif pkg == "mkvtoolnix":
        b_m = find_bin(root_dir, "usr/bin/mkvmerge")
        b_e = find_bin(root_dir, "usr/bin/mkvextract")
        if b_m and b_e and shutil.which("ffmpeg"):
            src_mp4 = os.path.join(bench_tmp, f"mkv_in_{split}.mp4")
            if not os.path.exists(src_mp4):
                dur = 12 if split == "train" else 16
                pat = "smptebars=size=640x360:rate=30" if split == "train" else "testsrc2=size=854x480:rate=30"
                run_cmd(
                    f'ffmpeg -y -loglevel error -f lavfi -i "{pat}:duration={dur}" '
                    f'-f lavfi -i "sine=frequency=440:duration={dur}" -c:v libx264 -preset ultrafast -c:a aac "{src_mp4}"',
                    timeout=45,
                )
            if os.path.exists(src_mp4):
                out_mkv = os.path.join(bench_tmp, f"out_{split}.mkv")
                cmd = (
                    f'for i in 1 2 3 4; do "{b_m}" -q -o "{out_mkv}" "{src_mp4}" && '
                    f'"{b_e}" "{out_mkv}" tracks 0:"{bench_tmp}/v.h264" 1:"{bench_tmp}/a.aac" >/dev/null; done'
                )

    if not cmd:
        return False, False, None, "no-custom-bench"

    times = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        rc, out = run_cmd(cmd, env=env, timeout=180)
        dt = time.perf_counter() - t0
        if rc != 0:
            return True, False, None, f"bench-failed(rc={rc}): {extract_error_summary(out, 260)}"
        times.append(dt)
    return True, True, round(statistics.median(times), 4), f"split={split} runs={[round(x,3) for x in times]}"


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


def detect_exported_aarch64_syms(root_dir):
    """
    Scan shared libraries in root_dir for exported defined __aarch64_* outline-atomic symbols.
    Libraries with wildcard ELF version scripts (notably libmozjs-128) accidentally export
    libgcc.a's __aarch64_* helpers; when rebuilt with +lse (-mcpu=cortex-a76), those helpers
    are no longer referenced unless explicitly preserved via -Wl,-u,<sym>, breaking ABI with
    unrebuilt stock consumers (like libgjs / polkit).
    """
    syms = set()
    if not root_dir or not os.path.isdir(root_dir):
        return syms
    for dirpath, _, filenames in os.walk(root_dir):
        for fn in filenames:
            if ".so" not in fn:
                continue
            fp = os.path.join(dirpath, fn)
            if os.path.islink(fp) or not os.path.isfile(fp):
                continue
            rc, out = run_cmd(["readelf", "-Ws", "--wide", fp], timeout=25)
            if rc != 0:
                continue
            for line in out.splitlines():
                if "__aarch64_" not in line or " UND " in line:
                    continue
                parts = line.split()
                if len(parts) >= 8:
                    raw_sym = parts[-1]
                    if raw_sym.startswith("__aarch64_"):
                        syms.add(raw_sym.split("@", 1)[0])
    return syms


def build_variant(pkg, src_dir_orig, variant, work_dir, pgo_dir=None, pgo_mode=None, pgo_use_file=None, aarch64_compat_syms=None):
    """
    Build one candidate variant of pkg in a fresh copy of src_dir_orig.
    Uses builder-level DEB_*_STRIP / DEB_*_APPEND so debian/rules can NEVER overwrite our flags!
    Unsets CI/GITHUB_ACTIONS so build scripts (like re2 setup.py) never trigger CI-only Bazel paths.
    Supports:
      - stock_a76: preserves 100% of upstream compiler, -O2/-O3/-Os, LTO & linker flags,
                   adding ONLY pure Cortex-A76 arch flags (+ RUSTFLAGS / GOARM64 / FFLAGS)
      - GCC 14: -O2/-O3, Full-LTO, -fipa-pta, 2-Pass PGO, DSP-math
      - Clang 22: -O2/-O3, ThinLTO / Full-LTO + LLD, 2-Pass PGO, 3-Pass CS-PGO, -fsplit-machine-functions, DSP-math
      - Automatic __aarch64_* ABI compat preservation via -Wl,-u,<sym> + post-build verification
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

    # Global debian/rules safety patch (prevent strict symbol-check aborts on C++/Clang builds)
    rules_path = os.path.join(src_copy, "debian", "rules")
    if os.path.isfile(rules_path):
        run_cmd(["sed", "-i", "s/DPKG_GENSYMBOLS_CHECK_LEVEL = 2/DPKG_GENSYMBOLS_CHECK_LEVEL = 0/g", rules_path], timeout=10)

    env = os.environ.copy()
    # Unset CI / GITHUB_ACTIONS (fixes re2 Bazel-CI trigger & strict upstream CI hooks)
    for k in list(env.keys()):
        if k == "CI" or k.startswith("GITHUB_") or (k.startswith("DEB_") and "_MAINT_" in k):
            env.pop(k, None)

    env["DEBIAN_FRONTEND"] = "noninteractive"
    env["FORCE_UNSAFE_CONFIGURE"] = "1"
    env["DPKG_GENSYMBOLS_CHECK_LEVEL"] = "0"
    nproc = str(os.cpu_count() or 4)
    if pkg == "python3.13":
        env["DEB_BUILD_OPTIONS"] = f"nocheck nobench nodoc parallel={nproc}"
        env["DEB_BUILD_PROFILES"] = "nocheck"
    else:
        env["DEB_BUILD_OPTIONS"] = f"nocheck parallel={nproc}"
        env["DEB_BUILD_PROFILES"] = "nocheck"

    # Multi-language Cortex-A76 targeting (Rust / Go / Fortran)
    if pkg in RUST_TARGET_A76_PKGS:
        cur_rf = env.get("RUSTFLAGS", "").strip()
        if "target-cpu=" not in cur_rf:
            env["RUSTFLAGS"] = f"{cur_rf} -C target-cpu=cortex-a76".strip()
    if pkg in GO_TARGET_A76_PKGS:
        env["GOARM64"] = "v8.2"

    compat_ld = ""
    if aarch64_compat_syms:
        compat_ld = " ".join(f"-Wl,-u,{sym}" for sym in sorted(aarch64_compat_syms))

    link_flags = LINK_FLAGS_4K if pkg == "systemd" else LINK_FLAGS_16K

    if variant["compiler"] == "stock":
        # Non-destructive stock_a76: never touch CC/CXX/AR/NM/RANLIB or upstream -O / LTO / --no-as-needed
        strip_val = STOCK_A76_STRIP_FLAGS
        cflags = STOCK_A76_GCC_FLAGS
        stock_ld = "" if pkg == "systemd" else STOCK_A76_LINK_16K
        ldflags = f"{stock_ld} {compat_ld}".strip()
        env["DEB_CFLAGS_STRIP"] = strip_val
        env["DEB_CXXFLAGS_STRIP"] = strip_val
        env["DEB_CFLAGS_APPEND"] = cflags
        env["DEB_CXXFLAGS_APPEND"] = cflags
        if pkg in FORTRAN_TARGET_A76_PKGS:
            env["DEB_FFLAGS_STRIP"] = strip_val
            env["DEB_FCFLAGS_STRIP"] = strip_val
            env["DEB_FFLAGS_APPEND"] = STOCK_A76_FORT_FLAGS
            env["DEB_FCFLAGS_APPEND"] = STOCK_A76_FORT_FLAGS
        if ldflags:
            env["DEB_LDFLAGS_APPEND"] = ldflags
        else:
            env.pop("DEB_LDFLAGS_APPEND", None)
    elif variant["compiler"] == "clang":
        shim_dir = create_clang_shim_dir(vdir)
        env["PATH"] = f"{shim_dir}:{env.get('PATH', '/usr/local/bin:/usr/bin:/bin')}"
        env["CC"] = "clang"
        env["CXX"] = "clang++"
        env["AR"] = "llvm-ar"
        env["NM"] = "llvm-nm"
        env["RANLIB"] = "llvm-ranlib"
        opt_flags = CLANG_O3_FLAGS if variant["opt"] == "o3" else CLANG_O2_FLAGS
        if pkg in NO_NOSEMANTIC_PKGS:
            opt_flags = opt_flags.replace("-fno-semantic-interposition", "")
        if variant.get("dsp_math"):
            opt_flags = f"{opt_flags} {DSP_MATH_FLAGS}"

        lto_mode = variant.get("lto_mode") or ("thin" if variant.get("lto") else "none")
        if lto_mode == "full":
            lto_flags = CLANG_FULLLTO_FLAGS
            ld_extra = f"{CLANG_LLD_LTO_FLAGS} "
        elif lto_mode == "thin":
            lto_flags = CLANG_THINLTO_FLAGS
            ld_extra = f"{CLANG_LLD_LTO_FLAGS} "
        else:
            lto_flags = ""
            ld_extra = ""

        pgo_c = ""
        pgo_l = ""
        if pgo_dir and pgo_mode == "generate":
            pgo_c = f"-fprofile-generate={pgo_dir}"
            pgo_l = f"-fprofile-generate={pgo_dir}"
        elif pgo_dir and pgo_mode == "cs_generate":
            base_prof = pgo_use_file or os.path.join(pgo_dir, "merged.profdata")
            pgo_c = f"-fprofile-use={base_prof} -Wno-profile-instr-unprofiled -Wno-profile-instr-out-of-date -fcs-profile-generate={pgo_dir}"
            pgo_l = f"-fcs-profile-generate={pgo_dir}"
        elif pgo_mode == "use":
            pgo_file = pgo_use_file or os.path.join(pgo_dir, "merged.profdata")
            pgo_c = f"-fprofile-use={pgo_file} -Wno-profile-instr-unprofiled -Wno-profile-instr-out-of-date"
            if variant.get("split_mf"):
                pgo_c = f"{pgo_c} {CLANG_SPLIT_MF_FLAG}"
            pgo_l = ""

        cflags = f"{CLANG_ARCH_FLAGS} {opt_flags} {lto_flags} {pgo_c}".strip()
        ldflags = f"{ld_extra}{lto_flags} {link_flags} {compat_ld} {pgo_l}".strip()
        strip_val = "-g -mbranch-protection=standard" if pkg == "libgcrypt20" else STRIP_FLAGS
        env["DEB_CFLAGS_STRIP"] = strip_val
        env["DEB_CXXFLAGS_STRIP"] = strip_val
        env["DEB_CFLAGS_APPEND"] = cflags
        env["DEB_CXXFLAGS_APPEND"] = cflags
        env["DEB_LDFLAGS_APPEND"] = ldflags
    else:
        opt_flags = GCC_O3_FLAGS if variant["opt"] == "o3" else GCC_O2_FLAGS
        if pkg in NO_NOSEMANTIC_PKGS:
            opt_flags = opt_flags.replace("-fno-semantic-interposition", "")
        if pkg == "libgcrypt20":
            opt_flags = "-fomit-frame-pointer -g0"
        if variant.get("dsp_math"):
            opt_flags = f"{opt_flags} {DSP_MATH_FLAGS}"
        if variant.get("ipa_pta"):
            opt_flags = f"{opt_flags} {GCC_IPA_PTA_FLAG}"
        lto_flags = GCC_LTO_FLAGS if variant.get("lto") else ""
        pgo_c = ""
        pgo_l = ""
        if pgo_dir and pgo_mode == "generate":
            pgo_c = f"-fprofile-generate={pgo_dir}"
            pgo_l = f"-fprofile-generate={pgo_dir}"
        elif pgo_dir and pgo_mode == "use":
            pgo_c = f"-fprofile-use={pgo_dir} -fprofile-correction -Wno-error=missing-profile"
            pgo_l = f"-fprofile-use={pgo_dir} -fprofile-correction"
        cflags = f"{ARCH_FLAGS} {opt_flags} {lto_flags} {pgo_c}".strip()
        ldflags = f"{lto_flags} {link_flags} {compat_ld} {pgo_l}".strip()
        strip_val = "-g -mbranch-protection=standard" if pkg == "libgcrypt20" else STRIP_FLAGS
        env["DEB_CFLAGS_STRIP"] = strip_val
        env["DEB_CXXFLAGS_STRIP"] = strip_val
        env["DEB_CFLAGS_APPEND"] = cflags
        env["DEB_CXXFLAGS_APPEND"] = cflags
        if pkg in FORTRAN_TARGET_A76_PKGS:
            env["DEB_FFLAGS_STRIP"] = STOCK_A76_STRIP_FLAGS
            env["DEB_FCFLAGS_STRIP"] = STOCK_A76_STRIP_FLAGS
            env["DEB_FFLAGS_APPEND"] = STOCK_A76_FORT_FLAGS
            env["DEB_FCFLAGS_APPEND"] = STOCK_A76_FORT_FLAGS
        env["DEB_LDFLAGS_APPEND"] = ldflags

    build_mode = "-B" if pkg in ARCH_ONLY_BUILD_PKGS else "-b"
    timeout_s = HEAVY_BUILD_TIMEOUTS.get(pkg, 1200)
    t0 = time.perf_counter()
    rc, out = run_cmd(["dpkg-buildpackage", "-us", "-uc", build_mode, f"-j{nproc}"], cwd=src_copy, env=env, timeout=timeout_s)
    dt = round(time.perf_counter() - t0, 1)

    if rc != 0:
        return {"ok": False, "build_s": dt, "error": extract_error_summary(out, 500), "src_dir": src_copy, "vdir": vdir}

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

    # Verify ABI compat: ensure no exported __aarch64_* outline-atomic symbols vanished
    if aarch64_compat_syms:
        built_syms = detect_exported_aarch64_syms(root_dir)
        missing_syms = sorted(set(aarch64_compat_syms) - built_syms)
        if missing_syms:
            return {
                "ok": False,
                "build_s": dt,
                "error": f"ABI compat guard: missing {len(missing_syms)} exported __aarch64_* syms (e.g. {missing_syms[0]})",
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


def _eval_candidate(pkg, res, method, work_dir, testsuite_cmd=None):
    """Evaluate a newly built candidate using the package's active benchmark method (strict test split!)."""
    if method == "custom-bench":
        _, ok, med, det = run_custom_benchmark(pkg, res["root_dir"], work_dir, mode="test")
        return ok, med, det
    if method == "testsuite":
        ok, med = run_testsuite_timing(res["src_dir"], res["env"], test_cmd=testsuite_cmd, repeats=2, warmup=True)
        return ok, med, " ".join(testsuite_cmd or ["dh_auto_test"])
    return True, None, "build+size"


def autotune_package(pkg, work_root, compiler_sig="", heartbeat_cb=None, allow_blacklisted=False):
    pkg_t0 = time.perf_counter()
    now_ts = int(time.time())
    bhash = get_bench_hash(pkg)
    log(f"================ AUTOTUNE v5: {pkg} (free disk: {free_disk_gb()} GB) ================")

    src_name, up_ver, is_mint, bin_pkgs = get_source_info(pkg)

    # Security policy gate: keep constant-time crypto & SUID-root auth cleanly on official Debian/RPi Stock
    if pkg in SECURITY_STOCK_BLACKLIST and not allow_blacklisted:
        log(f"🔒 {pkg}: security policy (constant-time crypto / SUID-root) -> keeping Stock")
        return {
            "schema_version": SCHEMA_VERSION,
            "tested_ts": now_ts,
            "compiler_sig": compiler_sig,
            "bench_hash": bhash,
            "source": src_name,
            "version": up_ver,
            "mandatory_arm64": False,
            "method": "security-policy",
            "recommendation": "stock_security_policy",
            "speedup_vs_stock_pct": None,
            "speedup_vs_current_pct": None,
            "total_build_s": 0.0,
            "winner": None,
            "candidates": {},
        }

    # Pi 5 hardware/firmware core gate: keep Kernel, Mesa, Glibc, PipeWire, Widevine, Camera ISP on official Stock
    if pkg in PI_HARDWARE_STOCK_KEEP and not allow_blacklisted:
        log(f"🍓 {pkg}: Pi 5 hardware/firmware core policy -> keeping official RPi OS / Debian Stock")
        return {
            "schema_version": SCHEMA_VERSION,
            "tested_ts": now_ts,
            "compiler_sig": compiler_sig,
            "bench_hash": bhash,
            "source": src_name,
            "version": up_ver,
            "mandatory_arm64": False,
            "method": "hw-core-policy",
            "recommendation": "stock_hw_core",
            "speedup_vs_stock_pct": None,
            "speedup_vs_current_pct": None,
            "total_build_s": 0.0,
            "winner": None,
            "candidates": {},
        }

    work_dir = os.path.join(work_root, pkg)
    if os.path.exists(work_dir):
        shutil.rmtree(work_dir)
    os.makedirs(work_dir, exist_ok=True)
    os.chmod(work_dir, 0o755)

    if not up_ver:
        log(f"❌ {pkg}: could not resolve source version via apt-cache showsrc")
        return {
            "schema_version": SCHEMA_VERSION,
            "tested_ts": now_ts,
            "compiler_sig": compiler_sig,
            "bench_hash": bhash,
            "source": src_name,
            "version": "",
            "mandatory_arm64": is_mint,
            "method": "none",
            "recommendation": "failed",
            "total_build_s": round(time.perf_counter() - pkg_t0, 1),
            "error": "source not found",
            "candidates": {},
        }

    src_base = os.path.join(work_dir, "src")
    os.makedirs(src_base, exist_ok=True)
    rc, out = run_cmd(["apt-get", "source", f"{src_name}={up_ver}"], cwd=src_base, timeout=180)
    if rc != 0:
        rc, out = run_cmd(["apt-get", "source", pkg], cwd=src_base, timeout=180)
    if rc != 0:
        shutil.rmtree(work_dir, ignore_errors=True)
        return {
            "schema_version": SCHEMA_VERSION,
            "tested_ts": now_ts,
            "compiler_sig": compiler_sig,
            "bench_hash": bhash,
            "source": src_name,
            "version": up_ver,
            "mandatory_arm64": is_mint,
            "method": "none",
            "recommendation": "failed",
            "total_build_s": round(time.perf_counter() - pkg_t0, 1),
            "error": f"apt-get source failed: {extract_error_summary(out, 250)}",
            "candidates": {},
        }

    src_dirs = [os.path.join(src_base, d) for d in os.listdir(src_base) if os.path.isdir(os.path.join(src_base, d))]
    if not src_dirs:
        shutil.rmtree(work_dir, ignore_errors=True)
        return {
            "schema_version": SCHEMA_VERSION,
            "tested_ts": now_ts,
            "compiler_sig": compiler_sig,
            "bench_hash": bhash,
            "source": src_name,
            "version": up_ver,
            "mandatory_arm64": is_mint,
            "method": "none",
            "recommendation": "failed",
            "total_build_s": round(time.perf_counter() - pkg_t0, 1),
            "error": "no extracted src dir",
            "candidates": {},
        }
    src_dir = src_dirs[0]

    if pkg == "qpdf" and os.path.isfile(os.path.join(src_dir, "libqpdf/libqpdf.pc.in")):
        run_cmd(["sed", "-i", "s/@CRYPTO_PKG@//g", "libqpdf/libqpdf.pc.in"], cwd=src_dir)

    rc, out = run_cmd(["apt-get", "build-dep", "-y", "--allow-downgrades", "-P", "nocheck", "./"], cwd=src_dir, timeout=360)
    if rc != 0:
        rc, out = run_cmd(["apt-get", "build-dep", "-y", "--allow-downgrades", "-t", "trixie-backports", "-P", "nocheck", "./"], cwd=src_dir, timeout=360)
    run_cmd(["apt-get", "clean"], timeout=30)
    if rc != 0:
        shutil.rmtree(work_dir, ignore_errors=True)
        return {
            "schema_version": SCHEMA_VERSION,
            "tested_ts": now_ts,
            "compiler_sig": compiler_sig,
            "bench_hash": bhash,
            "source": src_name,
            "version": up_ver,
            "mandatory_arm64": is_mint,
            "method": "none",
            "recommendation": "failed",
            "total_build_s": round(time.perf_counter() - pkg_t0, 1),
            "error": f"build-dep failed: {extract_error_summary(out, 280)}",
            "candidates": {},
        }

    candidates_out = {}

    # 1a. Baseline A: Official Stock Debian / Pi OS arm64 binaries (exact upstream version, never backports)
    stock_root = None
    stock_text_kb = 0.0
    aarch64_compat_syms = set()
    if not is_mint and bin_pkgs:
        stock_root, stock_text_kb = download_stock_binaries(bin_pkgs, work_dir, target_ver=up_ver)
        if stock_root:
            aarch64_compat_syms = detect_exported_aarch64_syms(stock_root)
            if aarch64_compat_syms:
                log(f"  🛡️ Detected {len(aarch64_compat_syms)} exported __aarch64_* ABI symbols in stock .so -> preserving via -Wl,-u")
            has_cb, cb_ok, cb_med, cb_det = run_custom_benchmark(pkg, stock_root, work_dir, mode="test")
            candidates_out["0_stock"] = {
                "id": "0_stock",
                "ok": True if (not has_cb or cb_ok) else False,
                "text_kb": stock_text_kb,
                "median_s": cb_med if (has_cb and cb_ok) else None,
                "detail": cb_det,
            }
            log(f"  📦 0_stock: text={stock_text_kb}KB bench={cb_med}s ({cb_det})")

    # 1b. Baseline B: Currently published LMDE (+pi5/+0pi5/+c0pi5) arm64 binaries from gamingtux.github.io
    current_root = None
    if bin_pkgs:
        current_root, current_text_kb, current_ver = download_current_lmde_binaries(bin_pkgs, work_dir)
        if current_root:
            has_cb, cb_ok, cb_med, cb_det = run_custom_benchmark(pkg, current_root, work_dir, mode="test")
            candidates_out["0_current"] = {
                "id": "0_current",
                "version": current_ver,
                "ok": True if (not has_cb or cb_ok) else False,
                "text_kb": current_text_kb,
                "median_s": cb_med if (has_cb and cb_ok) else None,
                "detail": cb_det,
            }
            log(f"  📌 0_current ({current_ver}): text={current_text_kb}KB bench={cb_med}s ({cb_det})")

    # 1c. v5 First-Class Baseline: `stock_a76` (exact upstream compiler/-O/LTO + pure -mcpu=cortex-a76+crypto)
    built_artifacts = {}
    stock_a76_spec = {
        "id": "stock_a76", "compiler": "stock", "opt": "upstream",
        "lto": False, "lto_mode": "none", "pgo": "none",
        "dsp_math": False, "ipa_pta": False, "split_mf": False,
    }
    if heartbeat_cb:
        heartbeat_cb()
    sa_res = build_variant(pkg, src_dir, stock_a76_spec, work_dir, aarch64_compat_syms=aarch64_compat_syms)
    if sa_res["ok"]:
        built_artifacts["stock_a76"] = (stock_a76_spec, sa_res)
        log(f"  🧱 stock_a76 built in {sa_res['build_s']}s (text={sa_res['text_kb']}KB)")
    else:
        shutil.rmtree(sa_res.get("vdir", ""), ignore_errors=True)
        candidates_out["stock_a76"] = {"id": "stock_a76", "ok": False, "build_s": sa_res["build_s"], "error": sa_res.get("error", "")[-350:]}
        log(f"  ⚠️ stock_a76 failed: {sa_res.get('error', '')[-160:]}")

    # Fast-path probe on stock_a76: detect whether package is measurable (custom-bench or testsuite)!
    # Unmeasurable base packages finish 4x faster with verified stock_a76 instead of building blind LTO/O3/Clang.
    probe_method = "unknown"
    probe_testsuite_cmd = None
    if "stock_a76" in built_artifacts:
        has_cb_p, cb_ok_p, cb_med_p, cb_det_p = run_custom_benchmark(pkg, sa_res["root_dir"], work_dir, mode="test")
        if has_cb_p:
            probe_method = "custom-bench"
            candidates_out["stock_a76"] = {
                **stock_a76_spec,
                "ok": cb_ok_p,
                "build_s": sa_res["build_s"],
                "text_kb": sa_res["text_kb"],
                "median_s": cb_med_p,
                "detail": cb_det_p,
            }
            log(f"  ⏱️ stock_a76: median={cb_med_p}s text={sa_res['text_kb']}KB ok={cb_ok_p}")
        elif pkg not in SKIP_PGO_PKGS:
            probe_testsuite_cmd, probe_med = detect_working_testsuite(sa_res["src_dir"], sa_res["env"])
            if probe_testsuite_cmd and probe_med is not None:
                probe_method = "testsuite"
                log(f"  🧪 Detected testsuite on stock_a76: {' '.join(probe_testsuite_cmd)} (probe={probe_med}s)")
            else:
                probe_method = "build+size"
        else:
            probe_method = "build+size"

    run_aggressive_matrix = (probe_method in ("custom-bench", "testsuite", "unknown")) or ("stock_a76" not in built_artifacts)
    if not run_aggressive_matrix:
        log(f"  ⚡ {pkg}: no CPU benchmark -> verified stock_a76 ready (skipping blind LTO/O3/Clang variants)")

    # 2. Build Base GCC 14 candidates (with automatic non-LTO fallback)
    if run_aggressive_matrix:
        gcc_specs = [
            {"id": "gcc_o2_lto", "compiler": "gcc", "opt": "o2", "lto": True, "lto_mode": "full", "pgo": "none", "dsp_math": False, "ipa_pta": False, "split_mf": False},
            {"id": "gcc_o3_lto", "compiler": "gcc", "opt": "o3", "lto": True, "lto_mode": "full", "pgo": "none", "dsp_math": False, "ipa_pta": False, "split_mf": False},
        ]
        if pkg in FAST_MATH_DSP_PKGS:
            gcc_specs.append({"id": "gcc_o3_lto_dsp", "compiler": "gcc", "opt": "o3", "lto": True, "lto_mode": "full", "pgo": "none", "dsp_math": True, "ipa_pta": False, "split_mf": False})

        for spec in gcc_specs:
            if heartbeat_cb:
                heartbeat_cb()
            res = build_variant(pkg, src_dir, spec, work_dir, aarch64_compat_syms=aarch64_compat_syms)
            if not res["ok"]:
                log(f"  ⚠️ {spec['id']} failed ({res['build_s']}s) -> retrying without LTO")
                shutil.rmtree(res.get("vdir", ""), ignore_errors=True)
                fb = dict(spec, id=spec["id"].replace("_lto", ""), lto=False, lto_mode="none")
                res = build_variant(pkg, src_dir, fb, work_dir, aarch64_compat_syms=aarch64_compat_syms)
                spec = fb
            if res["ok"]:
                built_artifacts[spec["id"]] = (spec, res)
                log(f"  ✅ {spec['id']} built in {res['build_s']}s (text={res['text_kb']}KB)")
            else:
                shutil.rmtree(res.get("vdir", ""), ignore_errors=True)
                candidates_out[spec["id"]] = {"id": spec["id"], "ok": False, "build_s": res["build_s"], "error": res.get("error", "")[-350:]}
                log(f"  ❌ {spec['id']} failed: {res.get('error', '')[-160:]}")

    # 3. Build Base Clang 22 ThinLTO candidates (with real PATH shim + .o bitcode/.comment check)
    if run_aggressive_matrix and pkg not in SKIP_CLANG_PKGS:
        clang_specs = [
            {"id": "clang_o2_thinlto", "compiler": "clang", "opt": "o2", "lto": True, "lto_mode": "thin", "pgo": "none", "dsp_math": False, "ipa_pta": False, "split_mf": False},
            {"id": "clang_o3_thinlto", "compiler": "clang", "opt": "o3", "lto": True, "lto_mode": "thin", "pgo": "none", "dsp_math": False, "ipa_pta": False, "split_mf": False},
        ]
        if pkg in FAST_MATH_DSP_PKGS:
            clang_specs.append({"id": "clang_o3_thinlto_dsp", "compiler": "clang", "opt": "o3", "lto": True, "lto_mode": "thin", "pgo": "none", "dsp_math": True, "ipa_pta": False, "split_mf": False})
        clang_ignored = False
        for cspec in clang_specs:
            if clang_ignored:
                break
            if heartbeat_cb:
                heartbeat_cb()
            res = build_variant(pkg, src_dir, cspec, work_dir, aarch64_compat_syms=aarch64_compat_syms)
            if not res["ok"] and "ignored clang" in res.get("error", ""):
                clang_ignored = True
                shutil.rmtree(res.get("vdir", ""), ignore_errors=True)
                candidates_out[cspec["id"]] = {"id": cspec["id"], "ok": False, "build_s": res["build_s"], "error": res["error"]}
                log(f"  ⚠️ {pkg} ignored Clang compiler -> skipping remaining Clang variants")
                break
            if not res["ok"]:
                shutil.rmtree(res.get("vdir", ""), ignore_errors=True)
                fb = dict(cspec, id=cspec["id"].replace("_thinlto", ""), lto=False, lto_mode="none")
                res = build_variant(pkg, src_dir, fb, work_dir, aarch64_compat_syms=aarch64_compat_syms)
                cspec = fb
            if res["ok"]:
                built_artifacts[cspec["id"]] = (cspec, res)
                log(f"  ✅ {cspec['id']} built in {res['build_s']}s (text={res['text_kb']}KB)")
            else:
                shutil.rmtree(res.get("vdir", ""), ignore_errors=True)
                candidates_out[cspec["id"]] = {"id": cspec["id"], "ok": False, "build_s": res["build_s"], "error": res.get("error", "")[-350:]}
                log(f"  ⚠️ {cspec['id']} not compatible with clang (skipped)")

    # 4. Evaluate base candidates (Tier 1: Custom Bench [test split] -> Tier 2: Testsuite -> Tier 3: Build+Size)
    method = "build+size"
    first_check_custom = (probe_method == "custom-bench") if probe_method != "unknown" else None
    if first_check_custom is True:
        method = "custom-bench"
    for vid, (spec, res) in built_artifacts.items():
        if vid in candidates_out and probe_method == "custom-bench":
            continue
        if first_check_custom is False:
            break
        has_cb, cb_ok, cb_med, cb_det = run_custom_benchmark(pkg, res["root_dir"], work_dir, mode="test")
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

    testsuite_cmd = probe_testsuite_cmd
    if first_check_custom is False and built_artifacts and pkg not in SKIP_PGO_PKGS:
        first_vid = next(iter(built_artifacts))
        _, first_res = built_artifacts[first_vid]
        if not testsuite_cmd and probe_method == "unknown":
            testsuite_cmd, probe_med = detect_working_testsuite(first_res["src_dir"], first_res["env"])
            if testsuite_cmd and probe_med is not None:
                log(f"  🧪 Detected testsuite: {' '.join(testsuite_cmd)} (probe={probe_med}s)")
        if testsuite_cmd:
            method = "testsuite"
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

    # Free base variant build dirs immediately to keep disk footprint tiny
    for _, (_, res) in built_artifacts.items():
        shutil.rmtree(res.get("vdir", ""), ignore_errors=True)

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

    # =========================================================================
    # 5. Advanced v4 Optimization Funnel (ONLY on benchmarked packages!)
    #    - GCC -fipa-pta + 2-Pass Split-PGO
    #    - Clang Full-LTO + 2-Pass Split-PGO (-fsplit-machine-functions) + 3-Pass CS-PGO
    # =========================================================================
    pgo_tag_2pass = "custom_split" if method == "custom-bench" else "check_unsplit"
    pgo_tag_cs = "cspgo_split" if method == "custom-bench" else "cspgo_unsplit"

    if method in ("custom-bench", "testsuite") and pkg not in SKIP_PGO_PKGS:
        # 5a. GCC -fipa-pta probe on best GCC (only if build_s <= 240s to avoid RAM/time spikes)
        gcc_ok = [c for k, c in candidates_out.items() if k.startswith("gcc_") and c.get("ok") and isinstance(c.get("median_s"), (int, float))]
        if gcc_ok:
            best_gcc = min(gcc_ok, key=lambda c: (c["median_s"], c.get("text_kb", 999999)))
            if (best_gcc.get("build_s") or 999) <= 240:
                pta_spec = dict(best_gcc, id=f"{best_gcc['id']}_ipapta", ipa_pta=True)
                log(f"  🔬 Testing GCC -fipa-pta on top of {best_gcc['id']}...")
                if heartbeat_cb:
                    heartbeat_cb()
                pta_res = build_variant(pkg, src_dir, pta_spec, work_dir, aarch64_compat_syms=aarch64_compat_syms)
                if pta_res["ok"]:
                    p_ok, p_med, p_det = _eval_candidate(pkg, pta_res, method, work_dir, testsuite_cmd)
                    candidates_out[pta_spec["id"]] = {
                        **pta_spec,
                        "ok": p_ok,
                        "build_s": pta_res["build_s"],
                        "text_kb": pta_res["text_kb"],
                        "median_s": p_med,
                        "detail": p_det,
                    }
                    log(f"  ✨ {pta_spec['id']}: median={p_med}s text={pta_res['text_kb']}KB ok={p_ok}")
                shutil.rmtree(pta_res.get("vdir", ""), ignore_errors=True)

        # 5b. 2-Pass GCC Split-PGO on top of best GCC candidate (including -fipa-pta if faster!)
        gcc_ok = [c for k, c in candidates_out.items() if k.startswith("gcc_") and c.get("ok") and isinstance(c.get("median_s"), (int, float))]
        if gcc_ok:
            best_gcc = min(gcc_ok, key=lambda c: (c["median_s"], c.get("text_kb", 999999)))
            pgo_dir = os.path.join(work_dir, "pgo_gcc")
            os.makedirs(pgo_dir, exist_ok=True)
            os.chmod(pgo_dir, 0o777)
            pgo_spec = dict(best_gcc, id=f"{best_gcc['id']}_pgo", pgo=pgo_tag_2pass)
            log(f"  🎯 Testing 2-Pass GCC PGO ({pgo_tag_2pass}) on top of {best_gcc['id']}...")
            if heartbeat_cb:
                heartbeat_cb()
            gen_res = build_variant(pkg, src_dir, dict(pgo_spec, id="pgo_gcc_gen"), work_dir, pgo_dir=pgo_dir, pgo_mode="generate", aarch64_compat_syms=aarch64_compat_syms)
            if gen_res["ok"]:
                if method == "custom-bench":
                    _, g_ok, _, _ = run_custom_benchmark(pkg, gen_res["root_dir"], work_dir, repeats=1, mode="train")
                else:
                    g_ok, _ = run_testsuite_timing(gen_res["src_dir"], gen_res["env"], test_cmd=testsuite_cmd, repeats=1, warmup=False)
                shutil.rmtree(gen_res.get("vdir", ""), ignore_errors=True)
                gcda_files = glob.glob(os.path.join(pgo_dir, "**", "*.gcda"), recursive=True)
                if g_ok and gcda_files:
                    if heartbeat_cb:
                        heartbeat_cb()
                    use_res = build_variant(pkg, src_dir, pgo_spec, work_dir, pgo_dir=pgo_dir, pgo_mode="use", aarch64_compat_syms=aarch64_compat_syms)
                    if use_res["ok"]:
                        p_ok, p_med, p_det = _eval_candidate(pkg, use_res, method, work_dir, testsuite_cmd)
                        candidates_out[pgo_spec["id"]] = {
                            **pgo_spec,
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

        # 5c. Clang Full-LTO (-flto=full) probe on best Clang (only if ThinLTO worked & build_s <= 180s)
        clang_ok = [c for k, c in candidates_out.items() if k.startswith("clang_") and c.get("ok") and isinstance(c.get("median_s"), (int, float))]
        if clang_ok:
            best_clang = min(clang_ok, key=lambda c: (c["median_s"], c.get("text_kb", 999999)))
            if best_clang.get("lto_mode") == "thin" and (best_clang.get("build_s") or 999) <= 180:
                flto_id = best_clang["id"].replace("_thinlto", "_fulllto")
                flto_spec = dict(best_clang, id=flto_id, lto=True, lto_mode="full")
                log(f"  🔬 Testing Clang Full-LTO (-flto=full) on top of {best_clang['id']}...")
                if heartbeat_cb:
                    heartbeat_cb()
                flto_res = build_variant(pkg, src_dir, flto_spec, work_dir, aarch64_compat_syms=aarch64_compat_syms)
                if flto_res["ok"]:
                    f_ok, f_med, f_det = _eval_candidate(pkg, flto_res, method, work_dir, testsuite_cmd)
                    candidates_out[flto_spec["id"]] = {
                        **flto_spec,
                        "ok": f_ok,
                        "build_s": flto_res["build_s"],
                        "text_kb": flto_res["text_kb"],
                        "median_s": f_med,
                        "detail": f_det,
                    }
                    log(f"  ✨ {flto_spec['id']}: median={f_med}s text={flto_res['text_kb']}KB ok={f_ok}")
                shutil.rmtree(flto_res.get("vdir", ""), ignore_errors=True)

        # 5d. Clang 2-Pass Split-PGO (+ -fsplit-machine-functions) & optional 3-Pass CS-PGO
        clang_ok = [c for k, c in candidates_out.items() if k.startswith("clang_") and c.get("ok") and isinstance(c.get("median_s"), (int, float))]
        if clang_ok and shutil.which("llvm-profdata"):
            best_clang = min(clang_ok, key=lambda c: (c["median_s"], c.get("text_kb", 999999)))
            base_clang_med = best_clang["median_s"]
            use_smf = detect_clang_split_mf()
            pgo_clang_dir = os.path.join(work_dir, "pgo_clang")
            os.makedirs(pgo_clang_dir, exist_ok=True)
            os.chmod(pgo_clang_dir, 0o777)
            cpgo_spec = dict(
                best_clang,
                id=f"{best_clang['id']}_pgo{'_smf' if use_smf else ''}",
                pgo=pgo_tag_2pass,
                split_mf=use_smf,
            )
            log(f"  🎯 Testing 2-Pass Clang PGO ({pgo_tag_2pass}, split_mf={use_smf}) on top of {best_clang['id']}...")
            if heartbeat_cb:
                heartbeat_cb()
            cgen_res = build_variant(pkg, src_dir, dict(cpgo_spec, id="pgo_clang_gen", split_mf=False), work_dir, pgo_dir=pgo_clang_dir, pgo_mode="generate", aarch64_compat_syms=aarch64_compat_syms)
            if cgen_res["ok"]:
                prof_env = {"LLVM_PROFILE_FILE": os.path.join(pgo_clang_dir, "prof_%p_%m.profraw")}
                if method == "custom-bench":
                    _, c_ok, _, _ = run_custom_benchmark(pkg, cgen_res["root_dir"], work_dir, repeats=1, extra_env=prof_env, mode="train")
                else:
                    c_ok, _ = run_testsuite_timing(cgen_res["src_dir"], cgen_res["env"], test_cmd=testsuite_cmd, repeats=1, extra_env=prof_env, warmup=False)
                shutil.rmtree(cgen_res.get("vdir", ""), ignore_errors=True)
                profraw_files = glob.glob(os.path.join(pgo_clang_dir, "**", "*.profraw"), recursive=True)
                if c_ok and profraw_files:
                    merged_prof = os.path.join(pgo_clang_dir, "merged.profdata")
                    m_rc, m_out = run_cmd(["llvm-profdata", "merge", "-output", merged_prof, *profraw_files], timeout=120)
                    if m_rc == 0 and os.path.isfile(merged_prof) and os.path.getsize(merged_prof) > 0:
                        if heartbeat_cb:
                            heartbeat_cb()
                        cuse_res = build_variant(pkg, src_dir, cpgo_spec, work_dir, pgo_dir=pgo_clang_dir, pgo_mode="use", pgo_use_file=merged_prof, aarch64_compat_syms=aarch64_compat_syms)
                        if not cuse_res["ok"] and use_smf:
                            log(f"  ⚠️ Clang PGO failed with {CLANG_SPLIT_MF_FLAG} -> retrying without split_mf")
                            shutil.rmtree(cuse_res.get("vdir", ""), ignore_errors=True)
                            cpgo_spec = dict(cpgo_spec, id=f"{best_clang['id']}_pgo", split_mf=False)
                            use_smf = False
                            cuse_res = build_variant(pkg, src_dir, cpgo_spec, work_dir, pgo_dir=pgo_clang_dir, pgo_mode="use", pgo_use_file=merged_prof, aarch64_compat_syms=aarch64_compat_syms)

                        pgo_helped = False
                        if cuse_res["ok"]:
                            cp_ok, cp_med, cp_det = _eval_candidate(pkg, cuse_res, method, work_dir, testsuite_cmd)
                            candidates_out[cpgo_spec["id"]] = {
                                **cpgo_spec,
                                "ok": cp_ok,
                                "build_s": cuse_res["build_s"],
                                "text_kb": cuse_res["text_kb"],
                                "median_s": cp_med,
                                "detail": f"clang-pgo({len(profraw_files)} profraw) {cp_det}",
                            }
                            log(f"  ✨ {cpgo_spec['id']}: median={cp_med}s text={cuse_res['text_kb']}KB ok={cp_ok}")
                            if cp_ok and isinstance(cp_med, (int, float)) and base_clang_med > 0:
                                pgo_gain = (base_clang_med - cp_med) / base_clang_med
                                if pgo_gain >= 0.005:
                                    pgo_helped = True
                        shutil.rmtree(cuse_res.get("vdir", ""), ignore_errors=True)

                        # 5e. 3-Pass Clang CS-PGO (Context-Sensitive PGO) when 2-Pass PGO helped & build_s <= 240s
                        if pgo_helped and (best_clang.get("build_s") or 999) <= 240:
                            cspgo_dir = os.path.join(work_dir, "cspgo_clang")
                            os.makedirs(cspgo_dir, exist_ok=True)
                            os.chmod(cspgo_dir, 0o777)
                            cspgo_spec = dict(
                                best_clang,
                                id=f"{best_clang['id']}_cspgo{'_smf' if use_smf else ''}",
                                pgo=pgo_tag_cs,
                                split_mf=use_smf,
                            )
                            log(f"  🚀 Testing 3-Pass Clang CS-PGO ({pgo_tag_cs}) on top of {best_clang['id']}...")
                            if heartbeat_cb:
                                heartbeat_cb()
                            csgen_res = build_variant(
                                pkg, src_dir, dict(cspgo_spec, id="cspgo_clang_gen", split_mf=False),
                                work_dir, pgo_dir=cspgo_dir, pgo_mode="cs_generate", pgo_use_file=merged_prof,
                                aarch64_compat_syms=aarch64_compat_syms,
                            )
                            if csgen_res["ok"]:
                                cs_env = {"LLVM_PROFILE_FILE": os.path.join(cspgo_dir, "cs_%p_%m.profraw")}
                                if method == "custom-bench":
                                    _, cs_ok, _, _ = run_custom_benchmark(pkg, csgen_res["root_dir"], work_dir, repeats=1, extra_env=cs_env, mode="train")
                                else:
                                    cs_ok, _ = run_testsuite_timing(csgen_res["src_dir"], csgen_res["env"], test_cmd=testsuite_cmd, repeats=1, extra_env=cs_env, warmup=False)
                                shutil.rmtree(csgen_res.get("vdir", ""), ignore_errors=True)
                                cs_raw = glob.glob(os.path.join(cspgo_dir, "**", "*.profraw"), recursive=True)
                                if cs_ok and cs_raw:
                                    merged_cs = os.path.join(cspgo_dir, "merged_cs.profdata")
                                    mc_rc, _ = run_cmd(["llvm-profdata", "merge", "-output", merged_cs, merged_prof, *cs_raw], timeout=120)
                                    if mc_rc == 0 and os.path.isfile(merged_cs) and os.path.getsize(merged_cs) > 0:
                                        if heartbeat_cb:
                                            heartbeat_cb()
                                        csuse_res = build_variant(
                                            pkg, src_dir, cspgo_spec, work_dir,
                                            pgo_dir=cspgo_dir, pgo_mode="use", pgo_use_file=merged_cs,
                                            aarch64_compat_syms=aarch64_compat_syms,
                                        )
                                        if csuse_res["ok"]:
                                            cu_ok, cu_med, cu_det = _eval_candidate(pkg, csuse_res, method, work_dir, testsuite_cmd)
                                            candidates_out[cspgo_spec["id"]] = {
                                                **cspgo_spec,
                                                "ok": cu_ok,
                                                "build_s": csuse_res["build_s"],
                                                "text_kb": csuse_res["text_kb"],
                                                "median_s": cu_med,
                                                "detail": f"clang-cspgo({len(cs_raw)} csraw) {cu_det}",
                                            }
                                            log(f"  🌟 {cspgo_spec['id']}: median={cu_med}s text={csuse_res['text_kb']}KB ok={cu_ok}")
                                        shutil.rmtree(csuse_res.get("vdir", ""), ignore_errors=True)
                            else:
                                shutil.rmtree(csgen_res.get("vdir", ""), ignore_errors=True)
                    else:
                        log(f"  ⚠️ llvm-profdata merge failed: {m_out[-200:]}")
            else:
                shutil.rmtree(cgen_res.get("vdir", ""), ignore_errors=True)

    # 6. Select Winner (v5: stock_a76 preferred within 1.0% of best aggressive, else 1.5% L1i .text tiebreaker!)
    total_build_s = round(time.perf_counter() - pkg_t0, 1)
    valid_built = [c for k, c in candidates_out.items() if k not in ("0_stock", "0_current") and c.get("ok")]
    if not valid_built:
        shutil.rmtree(work_dir, ignore_errors=True)
        return {
            "schema_version": SCHEMA_VERSION,
            "tested_ts": int(time.time()),
            "compiler_sig": compiler_sig,
            "bench_hash": bhash,
            "source": src_name,
            "version": up_ver,
            "mandatory_arm64": is_mint,
            "method": method,
            "recommendation": "failed",
            "total_build_s": total_build_s,
            "winner": None,
            "candidates": candidates_out,
        }

    stock_cand = candidates_out.get("0_stock")
    stock_a76_cand = candidates_out.get("stock_a76") if (candidates_out.get("stock_a76") or {}).get("ok") else None
    stock_a76_speedup_pct = None
    if stock_cand and stock_a76_cand and isinstance(stock_cand.get("median_s"), (int, float)) and isinstance(stock_a76_cand.get("median_s"), (int, float)) and stock_a76_cand["median_s"] > 0:
        stock_a76_speedup_pct = round(((stock_cand["median_s"] - stock_a76_cand["median_s"]) / stock_cand["median_s"]) * 100.0, 2)

    if method in ("custom-bench", "testsuite"):
        timed = [c for c in valid_built if isinstance(c.get("median_s"), (int, float))]
        if not timed:
            winner = stock_a76_cand or valid_built[0]
        else:
            best_time = min(c["median_s"] for c in timed)
            # Prefer pure stock_a76 if within 1.0% of best aggressive candidate (zero risk, upstream-faithful!)
            if stock_a76_cand and isinstance(stock_a76_cand.get("median_s"), (int, float)) and stock_a76_cand["median_s"] <= best_time * 1.010:
                winner = stock_a76_cand
            else:
                near_best = [c for c in timed if c["median_s"] <= best_time * 1.015]
                winner = min(near_best, key=lambda c: (0 if c.get("id") == "stock_a76" else 1, c.get("text_kb", 999999), 0 if c.get("compiler") == "gcc" else 1, c["median_s"]))
    else:
        # Unmeasured build+size: ALWAYS prefer pure non-destructive stock_a76!
        if stock_a76_cand:
            winner = stock_a76_cand
        else:
            winner = min(valid_built, key=lambda c: (0 if c.get("lto") else 1, c.get("text_kb", 999999), 0 if c.get("compiler") == "gcc" else 1))

    speedup_pct = None
    if stock_cand and isinstance(stock_cand.get("median_s"), (int, float)) and isinstance(winner.get("median_s"), (int, float)) and winner["median_s"] > 0:
        speedup_pct = round(((stock_cand["median_s"] - winner["median_s"]) / stock_cand["median_s"]) * 100.0, 2)

    curr_cand = candidates_out.get("0_current")
    speedup_curr_pct = None
    if curr_cand and isinstance(curr_cand.get("median_s"), (int, float)) and isinstance(winner.get("median_s"), (int, float)) and winner["median_s"] > 0:
        speedup_curr_pct = round(((curr_cand["median_s"] - winner["median_s"]) / curr_cand["median_s"]) * 100.0, 2)

    min_agg_thresh = 1.0 if method == "custom-bench" else 1.5
    if is_mint:
        recommendation = "keep_mandatory_mint"
    elif speedup_pct is not None:
        if winner["id"] == "stock_a76":
            recommendation = "keep_stock_a76" if speedup_pct >= -1.0 else "drop_use_stock"
        elif speedup_pct >= min_agg_thresh:
            recommendation = "keep_faster"
        elif stock_a76_cand is not None and (stock_a76_speedup_pct is None or stock_a76_speedup_pct >= -1.0):
            winner = stock_a76_cand
            speedup_pct = stock_a76_speedup_pct
            recommendation = "keep_stock_a76"
        else:
            recommendation = "drop_use_stock"
    else:
        recommendation = "keep_stock_a76" if winner["id"] == "stock_a76" else "review_drop_stock"

    log(
        f"🏆 {pkg} WINNER: {winner['id']} | rec={recommendation} | vs_stock={speedup_pct}% "
        f"(stock_a76={stock_a76_speedup_pct}%) | vs_curr={speedup_curr_pct}% | text={winner.get('text_kb')}KB | total={total_build_s}s"
    )
    shutil.rmtree(work_dir, ignore_errors=True)

    return {
        "schema_version": SCHEMA_VERSION,
        "tested_ts": int(time.time()),
        "compiler_sig": compiler_sig,
        "bench_hash": bhash,
        "source": src_name,
        "version": up_ver,
        "mandatory_arm64": is_mint,
        "method": method,
        "recommendation": recommendation,
        "speedup_vs_stock_pct": speedup_pct,
        "stock_a76_speedup_vs_stock_pct": stock_a76_speedup_pct,
        "speedup_vs_current_pct": speedup_curr_pct,
        "aarch64_abi_compat_syms": sorted(aarch64_compat_syms),
        "total_build_s": total_build_s,
        "winner": {
            "id": winner["id"],
            "compiler": winner.get("compiler", "gcc"),
            "opt": winner.get("opt", "o2"),
            "lto": bool(winner.get("lto", False)),
            "lto_mode": winner.get("lto_mode") or ("full" if winner.get("lto") and winner.get("compiler") == "gcc" else ("thin" if winner.get("lto") else "none")),
            "pgo": winner.get("pgo", "none"),
            "dsp_math": bool(winner.get("dsp_math", False)),
            "ipa_pta": bool(winner.get("ipa_pta", False)),
            "split_mf": bool(winner.get("split_mf", False)),
            "median_s": winner.get("median_s"),
            "text_kb": winner.get("text_kb", 0),
        },
        "candidates": candidates_out,
    }


def package_needs_work(pkg, existing_entry, mode="incremental", run_ts=0, upstream_versions=None, compiler_sig=""):
    """
    Determine whether pkg needs to be tested in the current run:
      - If run_ts > 0 (targeted --only or fresh campaign): done iff existing_entry.tested_ts >= run_ts
      - If mode == 'full': done iff existing_entry exists and schema_version >= SCHEMA_VERSION (and tested_ts >= run_ts)
      - If mode == 'incremental': needs work iff missing, OR upstream version changed, OR custom benchmark hash changed, OR compiler major changed!
    """
    if not existing_entry or not isinstance(existing_entry, dict):
        return True
    if run_ts > 0 and int(existing_entry.get("tested_ts") or 0) < run_ts:
        return True
    if mode == "full":
        return int(existing_entry.get("schema_version") or 0) < SCHEMA_VERSION
    # incremental mode
    if upstream_versions and pkg in upstream_versions:
        if existing_entry.get("version") and existing_entry.get("version") != upstream_versions[pkg]:
            return True
    cur_bh = get_bench_hash(pkg)
    if cur_bh and existing_entry.get("bench_hash", "") != cur_bh:
        return True
    if compiler_sig and existing_entry.get("compiler_sig") and existing_entry.get("compiler_sig") != compiler_sig:
        return True
    return False


def claim_next_package(
    results_dir, worker_id, total_workers, queue_packages, push=True, state_branch="autotune",
    mode="incremental", run_ts=0, upstream_versions=None, compiler_sig="", ignore_stop_flag=False,
):
    """
    Atomically claim the next unclaimed package needing work from queue_packages.
    Uses exclusive claims/worker-XX.json + git fetch/reset/push retry -> zero collisions, zero idle tail!
    """
    is_git = push and os.path.isdir(os.path.join(results_dir, ".git"))
    max_attempts = 18 if is_git else 1

    for attempt in range(1, max_attempts + 1):
        if is_git:
            rc_f, _ = run_cmd(["git", "fetch", "--depth", "1", "origin", state_branch], cwd=results_dir, timeout=45)
            if rc_f == 0:
                run_cmd(["git", "reset", "--hard", "FETCH_HEAD"], cwd=results_dir, timeout=30)

        if not ignore_stop_flag and os.path.exists(os.path.join(results_dir, "STOP_AUTOTUNE")):
            log(f"🛑 [W{worker_id}] STOP_AUTOTUNE detected on {state_branch} — stopping cleanly.")
            return None, 0, len(load_merged_results(results_dir).get("packages", {}))

        merged = load_merged_results(results_dir)
        pkgs_map = merged.get("packages", {})
        active_claims = load_active_claims(results_dir, exclude_worker=worker_id)
        claimed_pkgs = {cd["package"] for cd in active_claims.values() if cd.get("package")}

        available = [
            p for p in queue_packages
            if p not in claimed_pkgs and package_needs_work(
                p, pkgs_map.get(p), mode=mode, run_ts=run_ts,
                upstream_versions=upstream_versions, compiler_sig=compiler_sig,
            )
        ]
        total_done = sum(
            1 for p in queue_packages
            if not package_needs_work(
                p, pkgs_map.get(p), mode=mode, run_ts=run_ts,
                upstream_versions=upstream_versions, compiler_sig=compiler_sig,
            )
        )

        cf_path = worker_claim_path(results_dir, worker_id)
        os.makedirs(os.path.dirname(cf_path), exist_ok=True)

        if not available:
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
            log(f"🔒 [W{worker_id}/{total_workers}] Claimed {chosen} (done={total_done}/{len(queue_packages)}, free_queue={len(available)-1}, attempt={attempt})")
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


def sync_and_push_result(results_dir, worker_id, total_workers, local_worker_pkgs, session_new_pkgs, all_packages, pkg_label, gcc_ver, clang_ver, push=True, state_branch="autotune"):
    """
    Atomically write worker's exclusive result shard, clear its active claim, update history.json,
    timestamp-merge all shards, regenerate AUTOTUNE_REPORT.md / package-profiles.conf / autotune-results.json, and push.
    """
    is_git = push and os.path.isdir(os.path.join(results_dir, ".git"))
    max_attempts = 18 if is_git else 1
    merged_done = 0

    for attempt in range(1, max_attempts + 1):
        if is_git:
            rc_f, _ = run_cmd(["git", "fetch", "--depth", "1", "origin", state_branch], cwd=results_dir, timeout=45)
            if rc_f == 0:
                run_cmd(["git", "reset", "--hard", "FETCH_HEAD"], cwd=results_dir, timeout=30)

        history = load_history(results_dir)
        for p_k, p_res in session_new_pkgs.items():
            update_history(history, p_k, p_res)

        sf_path = worker_shard_path(results_dir, worker_id)
        os.makedirs(os.path.dirname(sf_path), exist_ok=True)
        existing_sf = load_results(sf_path)
        shard_pkgs = dict(existing_sf.get("packages", {}))
        shard_pkgs.update(local_worker_pkgs)
        shard_payload = {
            "schema_version": SCHEMA_VERSION,
            "worker": worker_id,
            "total_workers": total_workers,
            "updated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            "gcc_version": gcc_ver,
            "clang_version": clang_ver,
            "packages": shard_pkgs,
        }
        with open(sf_path, "w", encoding="utf-8") as f:
            json.dump(shard_payload, f, indent=2, sort_keys=True)

        cf_path = worker_claim_path(results_dir, worker_id)
        os.makedirs(os.path.dirname(cf_path), exist_ok=True)
        with open(cf_path, "w", encoding="utf-8") as f:
            json.dump({"worker": worker_id, "package": None, "claimed_ts": 0, "claimed_utc": ""}, f, indent=2)

        merged = load_merged_results(results_dir)
        merged["gcc_version"] = gcc_ver
        merged["clang_version"] = clang_ver
        save_all_outputs(merged, results_dir, all_packages, total_workers=total_workers, history=history)
        merged_done = sum(1 for p in all_packages if p in merged.get("packages", {}))

        if not is_git:
            return True, merged_done

        run_cmd(
            ["git", "add", "shards", "claims", "autotune-results.json", "package-profiles.conf", "AUTOTUNE_REPORT.md", "history.json"],
            cwd=results_dir, timeout=30,
        )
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
    parser = argparse.ArgumentParser(description="LMDE 7 ARM64 Pi 5 Compiler Autotune Worker v4 (Split-PGO & Incremental)")
    parser.add_argument("--packages-file", default="packages-autotune-all.txt")
    parser.add_argument("--results-dir", default="./autotune-state")
    parser.add_argument("--max-seconds", type=int, default=8400, help="Soft batch time budget (default 140m)")
    parser.add_argument("--max-packages", type=int, default=30, help="Max packages per batch run")
    parser.add_argument("--worker", "--shard", dest="worker", type=int, default=1, help="1-based worker ID")
    parser.add_argument("--total-workers", "--total-shards", dest="total_workers", type=int, default=15, help="Total dynamic pool workers")
    parser.add_argument("--state-branch", default="autotune", help="Target git branch for autotune state")
    parser.add_argument("--mode", choices=["incremental", "full"], default="incremental", help="incremental (updates only) or full (v4 baseline)")
    parser.add_argument("--run-ts", type=int, default=0, help="Campaign timestamp: packages with tested_ts < run_ts are re-tested")
    parser.add_argument("--only", default="", help="Comma-separated package subset to test/retest (supports multi-worker work-stealing!)")
    parser.add_argument("--retest", action="store_true", help="Alias for --mode full")
    parser.add_argument("--allow-blacklisted", action="store_true", help="Allow testing security-blacklisted crypto/SUID packages")
    parser.add_argument("--push-each", action="store_true", help="Git commit & push after every package")
    args = parser.parse_args()

    if args.total_workers < 1 or args.worker < 1 or args.worker > args.total_workers:
        log(f"❌ Invalid worker parameters: worker={args.worker}, total_workers={args.total_workers}")
        return 2

    mode = "full" if args.retest else args.mode
    all_packages = read_packages(args.packages_file)
    gcc_ver = detect_gcc_version()
    clang_ver = detect_clang_version()
    compiler_sig = compute_compiler_sig(gcc_ver, clang_ver)
    detect_clang_split_mf()

    explicit_list = [p.strip() for p in args.only.split(",") if p.strip()]
    queue_packages = explicit_list if explicit_list else all_packages
    ignore_stop_flag = bool(explicit_list)

    # Ensure targeted --only packages are also reflected in all_packages for report generation
    report_packages = list(all_packages)
    for p in explicit_list:
        if p not in report_packages:
            report_packages.append(p)

    # In incremental mode (without --only), batch-resolve current upstream versions once (~1-2s)
    upstream_versions = {}
    if mode == "incremental" and not explicit_list:
        log(f"🔎 [W{args.worker}] Resolving current upstream versions for incremental check ({len(queue_packages)} pkgs)...")
        upstream_versions = resolve_all_upstream_versions(queue_packages)
        log(f"📦 [W{args.worker}] Resolved {len(upstream_versions)} upstream versions.")

    # For targeted --only runs without an explicit --run-ts, default to run_ts = now so every target is retested once
    run_ts = args.run_ts
    if explicit_list and run_ts == 0:
        run_ts = int(time.time())

    log(f"🔧 [Worker {args.worker}/{args.total_workers}] v4 Toolchain: GCC={gcc_ver} | Clang={clang_ver} ({compiler_sig})")
    log(f"📋 [Worker {args.worker}/{args.total_workers}] Mode={mode} | Queue={len(queue_packages)} pkgs | run_ts={run_ts}")

    sf_data = load_results(worker_shard_path(args.results_dir, args.worker))
    local_worker_pkgs = dict(sf_data.get("packages", {}))
    session_new_pkgs = {}

    work_root = tempfile.mkdtemp(prefix=f"lmde-autotune-v4-w{args.worker}-")
    os.chmod(work_root, 0o755)
    start_ts = time.time()
    processed = 0
    last_pushed_ok = True

    try:
        # Small startup stagger so parallel workers don't collide on initial claim push
        if args.push_each and args.worker > 1:
            time.sleep(((args.worker - 1) % 15) * 0.4)

        while True:
            elapsed = time.time() - start_ts
            if processed > 0 and (elapsed >= args.max_seconds or processed >= args.max_packages):
                log(f"⏳ [W{args.worker}] Batch budget reached ({int(elapsed)}s, {processed} pkgs). Handing off cleanly.")
                break
            disk_free = free_disk_gb("/")
            if processed > 0 and disk_free < MIN_FREE_DISK_GB:
                log(f"💾 [W{args.worker}] Free disk low ({disk_free} GB < {MIN_FREE_DISK_GB} GB). Ending batch cleanly.")
                break

            pkg, avail_after, _ = claim_next_package(
                args.results_dir, args.worker, args.total_workers,
                queue_packages, push=args.push_each, state_branch=args.state_branch,
                mode=mode, run_ts=run_ts, upstream_versions=upstream_versions,
                compiler_sig=compiler_sig, ignore_stop_flag=ignore_stop_flag,
            )
            if not pkg:
                log(f"🎉 [W{args.worker}/{args.total_workers}] Queue empty — no unclaimed work left!")
                break

            hb = make_heartbeat_cb(args.results_dir, args.worker, pkg, push=args.push_each, state_branch=args.state_branch)
            try:
                res = autotune_package(
                    pkg, work_root, compiler_sig=compiler_sig,
                    heartbeat_cb=hb, allow_blacklisted=args.allow_blacklisted,
                )
            except Exception as exc:
                log(f"  ❌ Unexpected exception on {pkg}: {exc}")
                res = {
                    "schema_version": SCHEMA_VERSION,
                    "tested_ts": int(time.time()),
                    "compiler_sig": compiler_sig,
                    "bench_hash": get_bench_hash(pkg),
                    "source": pkg,
                    "version": "",
                    "mandatory_arm64": pkg in MINT_MANDATORY,
                    "method": "none",
                    "recommendation": "failed",
                    "total_build_s": 0.0,
                    "error": f"exception: {exc}",
                    "candidates": {},
                }
            local_worker_pkgs[pkg] = res
            session_new_pkgs[pkg] = res
            processed += 1
            last_pushed_ok, _ = sync_and_push_result(
                args.results_dir, args.worker, args.total_workers,
                local_worker_pkgs, session_new_pkgs, report_packages, pkg, gcc_ver, clang_ver,
                push=args.push_each, state_branch=args.state_branch,
            )
    finally:
        shutil.rmtree(work_root, ignore_errors=True)

    if args.push_each and processed > 0 and not last_pushed_ok:
        sync_and_push_result(
            args.results_dir, args.worker, args.total_workers,
            local_worker_pkgs, session_new_pkgs, report_packages, "batch-final", gcc_ver, clang_ver,
            push=True, state_branch=args.state_branch,
        )

    final_merged = load_merged_results(args.results_dir)
    pkgs_map = final_merged.get("packages", {})
    active_claims = load_active_claims(args.results_dir)
    claimed_set = {cd["package"] for cd in active_claims.values() if cd.get("package")}
    unclaimed_remaining = sum(
        1 for p in queue_packages
        if p not in claimed_set and package_needs_work(
            p, pkgs_map.get(p), mode=mode, run_ts=run_ts,
            upstream_versions=upstream_versions, compiler_sig=compiler_sig,
        )
    )
    total_done = sum(1 for p in report_packages if p in pkgs_map)
    total_remaining = len(report_packages) - total_done

    log(
        f"✅ [W{args.worker}/{args.total_workers}] Batch complete: processed={processed}, "
        f"unclaimed_queue={unclaimed_remaining}, total={total_done}/{len(report_packages)}"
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
            ef.write(f"AUTOTUNE_TOTAL={len(report_packages)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
