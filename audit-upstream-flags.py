#!/usr/bin/env python3
"""
LMDE 7 ARM64 (Raspberry Pi 5 / BCM2712 Cortex-A76) Upstream Build-Flag Auditor
==============================================================================
Inspects EVERY source package in the LMDE 7 ARM64 base system across:
  1. Raspberry Pi OS Trixie (archive.raspberrypi.com)
  2. Linux Mint Debian Edition 7 "Gigi" (packages.linuxmint.com)
  3. Debian 13 "Trixie" (deb.debian.org)

Downloads only the tiny debian packaging metadata (*.debian.tar.* / *.diff.gz /
native *.tar.* when small) in parallel, extracts debian/rules & debian/control
in memory, and determines the exact original compiler, optimization flags,
build system, and non-destructive `stock_a76` target flags for every package.
"""

import concurrent.futures
import gzip
import io
import json
import lzma
import os
import re
import sys
import tarfile
import time
import urllib.request
from collections import Counter

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = "/tmp/lmde-upstream-audit-cache"
os.makedirs(CACHE_DIR, exist_ok=True)

# Security policy: Constant-time crypto libraries, TLS/SSH/GPG, WiFi crypto & critical SUID-root stay Stock
SECURITY_STOCK_BLACKLIST = {
    "openssl", "libsodium", "nettle", "gnutls28", "libgcrypt20", "mbedtls", "nss",
    "krb5", "libxcrypt", "libssh", "libssh2", "openssh", "openvpn", "p11-kit",
    "cyrus-sasl2", "gpgme1.0", "libassuan", "libgpg-error", "libksba", "pinentry",
    "rust-sequoia-sq", "rust-sequoia-sqv", "pycryptodome", "python-bcrypt",
    "python-cryptography", "keepassxc", "gnupg2",
    "sudo", "pam", "python-pam", "shadow", "apparmor", "cryptsetup", "audit",
    "libseccomp", "keyutils", "ppp", "wpa",
}

# Pi 5 hardware / firmware / low-level core packages that stay on official RPi OS / Debian Stock
PI_HARDWARE_STOCK_KEEP = {
    "linux", "linux-rpi", "mesa", "glibc", "pipewire", "raspi-firmware",
    "widevine", "libcamera", "libpisp", "initramfs-tools", "flashrom",
    "raspi-utils", "lg-gpio", "rpi-eeprom", "pi-greeter", "zenoty",
    "firmware-nonfree", "bluez-firmware", "kms++",
}

# Mint packages built natively (no upstream arm64 binaries exist)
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

REPOS = {
    "debian": {
        "base_url": "http://deb.debian.org/debian",
        "sources_urls": ["http://deb.debian.org/debian/dists/trixie/main/source/Sources.xz"],
        "cache_prefix": "trixie-debian",
    },
    "raspi": {
        "base_url": "http://archive.raspberrypi.com/debian",
        "sources_urls": ["http://archive.raspberrypi.com/debian/dists/trixie/main/source/Sources.gz"],
        "cache_prefix": "trixie-raspi",
    },
    "mint": {
        "base_url": "http://packages.linuxmint.com",
        "sources_urls": [
            "http://packages.linuxmint.com/dists/gigi/main/source/Sources.gz",
            "http://packages.linuxmint.com/dists/gigi/upstream/source/Sources.gz",
            "http://packages.linuxmint.com/dists/gigi/import/source/Sources.gz",
            "http://packages.linuxmint.com/dists/gigi/backport/source/Sources.gz",
        ],
        "cache_prefix": "gigi-mint",
    },
}


def fetch_bytes(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": "LMDE-ARM64-UpstreamAudit/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_cached(url, cache_name):
    path = os.path.join(CACHE_DIR, cache_name)
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        data = fetch_bytes(url, timeout=45)
        with open(path, "wb") as f:
            f.write(data)
    return path


def parse_sources_index(path, base_url, origin_name):
    opener = lzma.open if path.endswith(".xz") else gzip.open
    entries = {}
    with opener(path, "rt", encoding="utf-8", errors="replace") as f:
        cur = {}
        last_k = None
        for line in f:
            line = line.rstrip("\n")
            if not line:
                if "Package" in cur:
                    pkg = cur["Package"]
                    cur["_origin"] = origin_name
                    cur["_base_url"] = base_url
                    entries[pkg] = cur
                cur = {}
                last_k = None
            elif line[0] in " \t" and last_k:
                cur[last_k] += "\n" + line.strip()
            elif ":" in line:
                k, v = line.split(":", 1)
                cur[k] = v.strip()
                last_k = k
        if "Package" in cur:
            cur["_origin"] = origin_name
            cur["_base_url"] = base_url
            entries[cur["Package"]] = cur
    return entries


def parse_files_field(entry):
    """Return list of (size_bytes, filename) from Checksums-Sha256 or Files."""
    raw = entry.get("Checksums-Sha256") or entry.get("Files") or ""
    files = []
    for line in raw.splitlines():
        parts = line.split()
        if len(parts) >= 3:
            try:
                sz = int(parts[1])
                fn = parts[2]
                files.append((sz, fn))
            except ValueError:
                pass
    return files


def extract_debian_files(entry):
    """Download packaging tarball/diff and extract debian/rules & debian/control text."""
    directory = entry.get("Directory", "")
    base_url = entry["_base_url"]
    files = parse_files_field(entry)
    if not directory or not files:
        return None, None, "no-files"

    # Prefer *.debian.tar.{xz,gz,bz2,zst}, then *.diff.gz, then small native *.tar.* (<= 8 MB)
    target = None
    for sz, fn in files:
        if ".debian.tar." in fn:
            target = (sz, fn, "debian_tar")
            break
    if not target:
        for sz, fn in files:
            if fn.endswith(".diff.gz"):
                target = (sz, fn, "diff_gz")
                break
    if not target:
        for sz, fn in files:
            if re.search(r"\.tar\.(xz|gz|bz2)$", fn) and ".orig." not in fn and sz <= 12 * 1024 * 1024:
                target = (sz, fn, "native_tar")
                break
    if not target:
        return None, None, "large-native-or-unknown"

    sz, fn, kind = target
    url = f"{base_url}/{directory}/{fn}"
    cache_file = os.path.join(CACHE_DIR, "pkg_" + re.sub(r"[^A-Za-z0-9._-]", "_", fn))
    try:
        if os.path.exists(cache_file) and os.path.getsize(cache_file) > 0:
            data = open(cache_file, "rb").read()
        else:
            data = fetch_bytes(url, timeout=30)
            with open(cache_file, "wb") as f:
                f.write(data)
    except Exception as e:
        return None, None, f"fetch-err:{type(e).__name__}"

    rules_txt = None
    control_txt = None
    try:
        if kind in ("debian_tar", "native_tar"):
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as tf:
                for m in tf.getmembers():
                    if not m.isfile():
                        continue
                    norm = m.name.lstrip("./")
                    if norm == "debian/rules" or norm.endswith("/debian/rules"):
                        rules_txt = tf.extractfile(m).read().decode("utf-8", errors="replace")
                    elif norm == "debian/control" or norm.endswith("/debian/control"):
                        control_txt = tf.extractfile(m).read().decode("utf-8", errors="replace")
                    if rules_txt is not None and control_txt is not None:
                        break
        elif kind == "diff_gz":
            diff_txt = gzip.decompress(data).decode("utf-8", errors="replace")
            # Extract added lines for debian/rules and debian/control
            cur_file = None
            rules_lines, ctrl_lines = [], []
            for line in diff_txt.splitlines():
                if line.startswith("+++ "):
                    cur_file = line[4:].split("\t")[0]
                elif cur_file and line.startswith("+") and not line.startswith("+++"):
                    if cur_file.endswith("/debian/rules"):
                        rules_lines.append(line[1:])
                    elif cur_file.endswith("/debian/control"):
                        ctrl_lines.append(line[1:])
            if rules_lines:
                rules_txt = "\n".join(rules_lines)
            if ctrl_lines:
                control_txt = "\n".join(ctrl_lines)
    except Exception as e:
        return None, None, f"parse-err:{type(e).__name__}"

    return rules_txt, control_txt, kind


def analyze_package(pkg, entry, rules_txt, control_txt, kind):
    bdeps = (entry.get("Build-Depends", "") + " " + entry.get("Build-Depends-Arch", "")).lower()
    rules = rules_txt or ""
    rules_nocomment = "\n".join(
        line for line in rules.splitlines() if not line.lstrip().startswith("#")
    )

    # Detect languages / compilers
    langs = []
    if re.search(r"\b(cargo|rustc|dh-cargo|dh-sequence-cargo)\b", bdeps):
        langs.append("rust")
    if re.search(r"\b(golang-go|golang-any|dh-golang)\b", bdeps):
        langs.append("go")
    if re.search(r"\b(gfortran|fortran-compiler)\b", bdeps):
        langs.append("fortran")
    if re.search(r"\b(clang|llvm)\b", bdeps) and re.search(r"(CC\s*[:?]?=\s*clang|clang\+\+|CXX\s*[:?]?=\s*clang)", rules_nocomment):
        langs.append("clang-native")
    if re.search(r"\b(cython3|python3-dev|python3-all-dev|dh-python)\b", bdeps):
        langs.append("python-ext")
    if re.search(r"\b(perl-xs-dev|libperl-dev)\b", bdeps):
        langs.append("perl-xs")
    if not langs or any(x in langs for x in ("python-ext", "perl-xs", "fortran")):
        langs.append("c/c++")

    # Detect build system
    bsys = "autotools/make"
    if re.search(r"\bmeson\b", bdeps) or "--buildsystem=meson" in rules_nocomment:
        bsys = "meson"
    elif re.search(r"\bcmake\b", bdeps) or "--buildsystem=cmake" in rules_nocomment:
        bsys = "cmake"
    elif "rust" in langs and "--buildsystem=cargo" in rules_nocomment:
        bsys = "cargo"
    elif "go" in langs:
        bsys = "golang"
    elif "--buildsystem=pybuild" in rules_nocomment or "pybuild" in bdeps:
        bsys = "pybuild"
    elif re.search(r"\bscons\b", bdeps):
        bsys = "scons"
    elif re.search(r"\bqmake\b", bdeps) or "--buildsystem=qmake" in rules_nocomment:
        bsys = "qmake"
    elif re.search(r"\bperl\b", bdeps) and "perl-xs" in langs:
        bsys = "perl-makemaker"

    # Extract explicit upstream flag customizations from debian/rules
    findings = []
    opt_levels = sorted(set(re.findall(r"(?:^|[\s=\"'])(-O[0123sgz]|-Ofast)\b", rules_nocomment)))
    if opt_levels:
        findings.append(f"rules_opt={','.join(opt_levels)}")

    maint_opts = re.findall(r"DEB_BUILD_MAINT_OPTIONS\s*[:+?]?=\s*([^\n]+)", rules_nocomment)
    if maint_opts:
        findings.append("maint_opts=" + " ; ".join(m.strip() for m in maint_opts)[:120])

    maint_cflags = re.findall(r"DEB_(?:CFLAGS|CXXFLAGS|LDFLAGS)_MAINT_(?:APPEND|SET|PREPEND|STRIP)\s*[:+?]?=\s*([^\n]+)", rules_nocomment)
    if maint_cflags:
        findings.append("maint_flags=" + " ; ".join(m.strip() for m in maint_cflags)[:140])

    explicit_arch = sorted(set(re.findall(r"(-march=[^\s\"']+| -mcpu=[^\s\"']+|-mtune=[^\s\"']+)", rules_nocomment)))
    if explicit_arch:
        findings.append("explicit_arch=" + ",".join(x.strip() for x in explicit_arch))

    has_upstream_lto = bool(re.search(r"optimize=\+lto|-flto", rules_nocomment))
    has_upstream_nolto = bool(re.search(r"optimize=-lto|-fno-lto", rules_nocomment))
    has_upstream_o3 = "-O3" in opt_levels
    has_upstream_clang = "clang-native" in langs
    ignores_buildflags = bool(re.search(r"^\s*CFLAGS\s*:?=\s*(?!.*dpkg-buildflags)", rules_nocomment, re.M))

    # Determine category & safety status
    origin = entry["_origin"]
    if pkg in SECURITY_STOCK_BLACKLIST:
        category = "stock_security"
        action = "keep_stock"
    elif pkg in PI_HARDWARE_STOCK_KEEP:
        category = "stock_hw_core"
        action = "keep_stock"
    elif pkg in MINT_MANDATORY or origin == "mint":
        category = "mint_mandatory"
        action = "build_mint"
    elif origin == "raspi":
        category = "rpi_override"
        action = "build_rpi_a76"
    else:
        category = "debian_base"
        action = "build_debian_a76"

    # Determine exact non-destructive stock_a76 profile flavor
    if has_upstream_clang:
        stock_a76_mode = "stock_a76_clang"
    elif "rust" in langs and "c/c++" not in langs:
        stock_a76_mode = "stock_a76_rust"
    elif "go" in langs and "c/c++" not in langs:
        stock_a76_mode = "stock_a76_go"
    elif "rust" in langs:
        stock_a76_mode = "stock_a76_c_rust"
    elif "fortran" in langs:
        stock_a76_mode = "stock_a76_c_fortran"
    else:
        stock_a76_mode = "stock_a76_gcc"

    return {
        "source": pkg,
        "origin": origin,
        "version": entry.get("Version", ""),
        "category": category,
        "action": action,
        "extract_kind": kind,
        "build_system": bsys,
        "langs": langs,
        "upstream_o3": has_upstream_o3,
        "upstream_lto": has_upstream_lto,
        "upstream_nolto": has_upstream_nolto,
        "upstream_clang": has_upstream_clang,
        "explicit_arch": explicit_arch,
        "ignores_buildflags_hint": ignores_buildflags,
        "stock_a76_mode": stock_a76_mode,
        "rules_findings": findings,
    }


def main():
    t0 = time.time()
    print("1. Loading Sources indices (Debian Trixie, Raspberry Pi OS Trixie, LMDE 7 Gigi)...")
    deb_src = {}
    for i, u in enumerate(REPOS["debian"]["sources_urls"]):
        p = fetch_cached(u, f"{REPOS['debian']['cache_prefix']}_{i}.xz")
        deb_src.update(parse_sources_index(p, REPOS["debian"]["base_url"], "debian"))

    rpi_src = {}
    for i, u in enumerate(REPOS["raspi"]["sources_urls"]):
        p = fetch_cached(u, f"{REPOS['raspi']['cache_prefix']}_{i}.gz")
        rpi_src.update(parse_sources_index(p, REPOS["raspi"]["base_url"], "raspi"))

    mint_src = {}
    for i, u in enumerate(REPOS["mint"]["sources_urls"]):
        p = fetch_cached(u, f"{REPOS['mint']['cache_prefix']}_{i}.gz")
        mint_src.update(parse_sources_index(p, REPOS["mint"]["base_url"], "mint"))

    # Read full base system list (packages-autotune-all.txt minus popcon apps, plus packages.txt)
    popcon = set()
    pop_path = os.path.join(ROOT_DIR, "packages-popcon.txt")
    if os.path.exists(pop_path):
        popcon = {l.split("#")[0].strip() for l in open(pop_path) if l.split("#")[0].strip()}

    base_pkgs = []
    seen = set()
    for fname in ("packages-autotune-all.txt", "packages.txt"):
        fpath = os.path.join(ROOT_DIR, fname)
        if not os.path.exists(fpath):
            continue
        for line in open(fpath):
            s = line.split("#")[0].strip()
            if s and s not in seen and s not in popcon:
                seen.add(s)
                base_pkgs.append(s)

    print(f"2. Resolving {len(base_pkgs)} base-system source packages (RPi > Mint > Debian priority)...")
    resolved = {}
    unresolved = []
    for pkg in base_pkgs:
        if pkg in rpi_src:
            resolved[pkg] = rpi_src[pkg]
        elif pkg in mint_src:
            resolved[pkg] = mint_src[pkg]
        elif pkg in deb_src:
            resolved[pkg] = deb_src[pkg]
        else:
            unresolved.append(pkg)

    print(f"   Resolved: {len(resolved)} | Unresolved: {len(unresolved)} {unresolved}")
    print(f"3. Extracting debian/rules & debian/control across {len(resolved)} packages (24 threads)...")

    audit = {}
    def worker(item):
        pkg, entry = item
        rules_txt, control_txt, kind = extract_debian_files(entry)
        return pkg, analyze_package(pkg, entry, rules_txt, control_txt, kind)

    with concurrent.futures.ThreadPoolExecutor(max_workers=24) as ex:
        futs = [ex.submit(worker, it) for it in resolved.items()]
        done = 0
        for fut in concurrent.futures.as_completed(futs):
            pkg, info = fut.result()
            audit[pkg] = info
            done += 1
            if done % 150 == 0 or done == len(resolved):
                print(f"   ... {done}/{len(resolved)} audited ({time.time()-t0:.1f}s)")

    out_path = os.path.join(ROOT_DIR, "upstream-flags-audit.json")
    summary = {
        "generated_utc": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        "total_audited": len(audit),
        "unresolved": unresolved,
        "counts_by_category": dict(Counter(v["category"] for v in audit.values())),
        "counts_by_origin": dict(Counter(v["origin"] for v in audit.values())),
        "counts_by_stock_a76_mode": dict(Counter(v["stock_a76_mode"] for v in audit.values())),
        "counts_by_build_system": dict(Counter(v["build_system"] for v in audit.values())),
        "packages": dict(sorted(audit.items())),
    }
    with open(out_path, "w") as f:
        json.dump(summary, f, indent=2, sort_keys=True)

    print(f"\n=== AUDIT COMPLETE in {time.time()-t0:.1f}s -> {out_path} ===")
    print("Categories:     ", summary["counts_by_category"])
    print("Origins:        ", summary["counts_by_origin"])
    print("stock_a76 modes:", summary["counts_by_stock_a76_mode"])
    print("Build systems:  ", summary["counts_by_build_system"])

    o3_pkgs = sorted(k for k, v in audit.items() if v["upstream_o3"])
    lto_pkgs = sorted(k for k, v in audit.items() if v["upstream_lto"])
    nolto_pkgs = sorted(k for k, v in audit.items() if v["upstream_nolto"])
    clang_pkgs = sorted(k for k, v in audit.items() if v["upstream_clang"])
    rust_pkgs = sorted(k for k, v in audit.items() if "rust" in v["langs"])
    go_pkgs = sorted(k for k, v in audit.items() if "go" in v["langs"])
    fort_pkgs = sorted(k for k, v in audit.items() if "fortran" in v["langs"])
    arch_pkgs = sorted((k, v["explicit_arch"]) for k, v in audit.items() if v["explicit_arch"])
    err_pkgs = sorted((k, v["extract_kind"]) for k, v in audit.items() if v["extract_kind"].startswith(("fetch-err", "parse-err", "no-files", "large-")))

    print(f"\nUpstream -O3 in debian/rules ({len(o3_pkgs)}):    {o3_pkgs}")
    print(f"Upstream +lto in debian/rules ({len(lto_pkgs)}):   {lto_pkgs}")
    print(f"Upstream -lto in debian/rules ({len(nolto_pkgs)}):   {nolto_pkgs}")
    print(f"Upstream Clang native ({len(clang_pkgs)}):         {clang_pkgs}")
    print(f"Upstream Rust/Cargo ({len(rust_pkgs)}):            {rust_pkgs}")
    print(f"Upstream Go ({len(go_pkgs)}):                      {go_pkgs}")
    print(f"Upstream Fortran ({len(fort_pkgs)}):               {fort_pkgs}")
    print(f"Explicit -march/-mcpu in rules ({len(arch_pkgs)}): {arch_pkgs}")
    print(f"Extraction notes ({len(err_pkgs)}):                {err_pkgs[:20]}")


if __name__ == "__main__":
    main()
