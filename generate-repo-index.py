#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""
LMDE 7 ARM64 Project Website & Interactive APT Catalog Generator
Generates a zero-dependency, self-contained Mint-Y Engineering Craft website
(index.html, favicon.svg, assets/screenshot.jpg, robots.txt, sitemap.xml)
inside <repo_dir> for GitHub Pages (https://gamingtux.github.io/lmde-arm64/).
"""

import datetime
import gzip
import html
import json
import os
from pathlib import Path
import re
import shutil
import struct
import sys

ROOT_DIR = Path(__file__).resolve().parent
SITE_URL = "https://gamingtux.github.io/lmde-arm64"
REPO_SLUG = "GamingTux/lmde-arm64"

# Curated Top-12 household-name system highlights (best & most recognizable packages — no endless wall!)
CURATED_HIGHLIGHTS = [
    ("icu", "Unicode & text engine (browsers, desktop & apps)", "Unicode- & Text-Engine (Browser, Desktop & Apps)"),
    ("ffmpeg", "Audio & video decoding and transcoding engine", "Audio- & Video-Codec-Engine"),
    ("gst-plugins-base1.0", "GStreamer desktop multimedia pipeline", "GStreamer Desktop-Multimedia-Pipeline"),
    ("bash", "Default system shell & boot scripts", "Standard-System-Shell & Startskripte"),
    ("coreutils", "Core Linux command-line utilities", "Zentrale Linux-Kommandozeilen-Tools"),
    ("sqlite3", "Browser profiles, desktop & app databases", "Browser-Profile, Desktop- & App-Datenbanken"),
    ("libzstd", "System, package & archive compression", "System-, Paket- & Archiv-Kompression"),
    ("aom", "AV1 video codec library", "AV1-Videocodec-Bibliothek"),
    ("harfbuzz", "System-wide font shaping engine", "Systemweite Schrift-Rendering-Engine"),
    ("apt", "Package manager & dependency resolver", "Paketverwaltung & Abhängigkeitsauflösung"),
    ("gtk+3.0", "Cinnamon & GTK desktop UI toolkit", "Cinnamon- & GTK-Desktop-Oberfläche"),
    ("glib2.0", "Core event loop & desktop runtime library", "Zentrale Event-Loop- & Desktop-Bibliothek"),
]

FAVICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
  <defs>
    <linearGradient id="mpBg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#87b85e"/><stop offset="100%" stop-color="#568934"/>
    </linearGradient>
    <linearGradient id="mpSoc" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#3a4137"/><stop offset="100%" stop-color="#222620"/>
    </linearGradient>
  </defs>
  <rect x="2" y="2" width="28" height="28" rx="7" fill="url(#mpBg)"/>
  <rect x="2.5" y="2.5" width="27" height="27" rx="6.5" fill="none" stroke="#ffffff" stroke-opacity="0.24"/>
  <g stroke="#e8f4dd" stroke-width="1.8" stroke-linecap="round">
    <line x1="12.5" y1="6.2" x2="12.5" y2="9"/><line x1="19.5" y1="6.2" x2="19.5" y2="9"/>
    <line x1="12.5" y1="23" x2="12.5" y2="25.8"/><line x1="19.5" y1="23" x2="19.5" y2="25.8"/>
    <line x1="6.2" y1="12.5" x2="9" y2="12.5"/><line x1="6.2" y1="19.5" x2="9" y2="19.5"/>
    <line x1="23" y1="12.5" x2="25.8" y2="12.5"/><line x1="23" y1="19.5" x2="25.8" y2="19.5"/>
  </g>
  <rect x="9" y="9" width="14" height="14" rx="3" fill="url(#mpSoc)" stroke="#e8f4dd" stroke-width="1.2"/>
  <path d="M12.5 13.5 h7 M14.2 13.5 v5.5 M17.8 13.5 v4.3 c0 0.9 0.5 1.2 1.3 1.2" fill="none" stroke="#b0e382" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
"""


def format_size(bytes_val):
    try:
        b = float(int(bytes_val))
        for unit in ("B", "KB", "MB", "GB"):
            if b < 1024 or unit == "GB":
                return f"{b:.1f} {unit}" if unit != "B" else f"{int(b)} B"
            b /= 1024.0
    except Exception:
        return str(bytes_val)


def read_jpeg_dimensions(path):
    """Pure-Python JPEG SOF parser so <img> and og:image always have exact dimensions (CLS=0)."""
    try:
        with open(path, "rb") as fp:
            if fp.read(2) != b"\xff\xd8":
                return 1024, 576
            while True:
                b = fp.read(1)
                if not b:
                    break
                while b == b"\xff":
                    b = fp.read(1)
                if not b:
                    break
                marker = b[0]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    _seg_len = fp.read(2)
                    _prec = fp.read(1)
                    h, w = struct.unpack(">HH", fp.read(4))
                    return int(w), int(h)
                if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                    continue
                seg_len_b = fp.read(2)
                if len(seg_len_b) < 2:
                    break
                seg_len = struct.unpack(">H", seg_len_b)[0]
                if seg_len < 2:
                    break
                fp.seek(seg_len - 2, os.SEEK_CUR)
    except OSError:
        pass
    return 1024, 576


def parse_packages_data(data):
    pkgs = []
    for block in data.strip().split("\n\n"):
        p = {}
        lines = block.split("\n")
        i = 0
        while i < len(lines):
            line = lines[i]
            if ":" in line and not line.startswith(" "):
                k, v = line.split(":", 1)
                k = k.strip().lower()
                v = v.strip()
                if k == "description":
                    p[k] = v
                    i += 1
                    while i < len(lines) and lines[i].startswith(" "):
                        i += 1
                    continue
                p[k] = v
            i += 1
        if "package" in p:
            pkgs.append(p)
    return pkgs


def get_packages(repo_dir):
    repo_path = Path(repo_dir)
    packages_gz = repo_path / "dists" / "gigi" / "main" / "binary-arm64" / "Packages.gz"
    packages_txt = repo_path / "dists" / "gigi" / "main" / "binary-arm64" / "Packages"

    if packages_gz.is_file():
        with gzip.open(packages_gz, "rt", encoding="utf-8", errors="ignore") as f:
            return parse_packages_data(f.read())
    if packages_txt.is_file():
        return parse_packages_data(packages_txt.read_text(encoding="utf-8", errors="ignore"))

    pool_dir = repo_path / "pool" / "main"
    pkgs = []
    if pool_dir.is_dir():
        for deb in sorted(pool_dir.iterdir()):
            if deb.name.endswith(".deb"):
                parts = deb.name[:-4].split("_")
                name = parts[0] if len(parts) > 0 else deb.name
                ver = parts[1] if len(parts) > 1 else ""
                arch = parts[2] if len(parts) > 2 else "arm64"
                pkgs.append({
                    "package": name,
                    "version": ver,
                    "architecture": arch,
                    "size": str(deb.stat().st_size),
                    "filename": f"pool/main/{deb.name}",
                    "description": "LMDE 7 ARM64 package",
                })
    return pkgs


def discover_local_tools():
    tools = set()
    pkgs_root = ROOT_DIR / "packages"
    if pkgs_root.is_dir():
        for ctrl in pkgs_root.glob("*/DEBIAN/control"):
            for line in ctrl.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("Package:"):
                    tools.add(line.split(":", 1)[1].strip())
                    break
    return tools or {"lmde-pi-settings", "lmde-pi-default-settings", "rpi-power-profiles", "rpi-suspend"}


def parse_package_profiles():
    """Parse whitespace-delimited package-profiles.conf into a dict keyed by source package."""
    conf = ROOT_DIR / "package-profiles.conf"
    profiles = {}
    if not conf.is_file():
        return profiles
    for raw_line in conf.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        toks = line.split()
        if len(toks) < 6:
            continue
        pkg = toks[0]
        rec = toks[1]
        winner = toks[2]
        comp = toks[3]
        opt = toks[4].upper()
        kv = {}
        for t in toks[5:]:
            if "=" in t:
                k, v = t.split("=", 1)
                kv[k] = v
        vs_raw = kv.get("vs_stock", "n/a")
        gain = None
        m = re.match(r"^[+]?(-?[0-9]+(?:\.[0-9]+)?)%$", vs_raw)
        if m:
            gain = round(float(m.group(1)), 2)
        profiles[pkg] = {
            "pkg": pkg,
            "rec": rec,
            "winner": winner,
            "comp": comp,
            "opt": opt,
            "lto": kv.get("lto", "none"),
            "pgo": kv.get("pgo", "none"),
            "dsp": kv.get("dsp", "0") == "1",
            "extra": kv.get("extra", "none"),
            "gain": gain,
            "method": kv.get("method", "custom-bench"),
        }
    return profiles


def _parse_extra_set(extra_str):
    return {t.strip() for t in (extra_str or "").split(",") if t.strip() and t.strip() != "none"}


def format_profile_pill(prof, is_mint=False):
    extras = _parse_extra_set(prof.get("extra", ""))
    if prof["comp"] == "stock" or prof["winner"] == "stock_a76":
        if "rustfat" in extras:
            r_tags = ["Rust", "Fat-LTO"]
            if prof["pgo"].startswith("rust_"):
                r_tags.append("PGO")
            if "bolt" in extras:
                r_tags.append("BOLT")
            return " · ".join(r_tags)
        if "bolt" in extras:
            return "Cortex-A76 · BOLT-22"
        return "Mint ARM64 · Cortex-A76" if is_mint else "Cortex-A76 · Upstream Flags"
    comp_lbl = "Clang 22" if prof["comp"] == "clang" else "GCC 14"
    pgo = prof["pgo"]
    lto = prof["lto"]
    tags = []
    if pgo.startswith("cspgo"):
        tags.append("CS-PGO")
    elif pgo == "custom_split":
        tags.append("Split-PGO")
    elif pgo.startswith("rust_"):
        tags.append("Rust-PGO")
    elif pgo != "none":
        tags.append("PGO")
    if "bolt" in extras:
        tags.append("BOLT")
    if "rustfat" in extras:
        tags.append("Fat-LTO")
    if lto == "full" and not tags:
        tags.append("Full-LTO")
    elif lto == "thin" and not tags:
        tags.append("ThinLTO")
    if prof["dsp"]:
        tags.append("DSP")
    elif "wpd" in extras:
        tags.append("WPD")
    elif "ipapta" in extras:
        tags.append("IPA-PTA")
    elif "bsym" in extras and len(tags) < 2:
        tags.append("Bsym")
    elif "vcheap" in extras and len(tags) < 2:
        tags.append("VCheap")
    if not tags:
        tags.append(prof["opt"])
    if is_mint:
        return f"Mint ARM64 · {comp_lbl} {' '.join(tags)}"
    return f"{comp_lbl} · {' · '.join(tags)}"


def build_benchmark_badges(prof):
    extras = _parse_extra_set(prof.get("extra", ""))
    if prof["comp"] == "stock" and "rustfat" in extras:
        badges = ["Rust", "Fat-LTO"]
        if prof["pgo"].startswith("rust_"):
            badges.append("Rust-PGO")
        if "bolt" in extras:
            badges.append("BOLT")
        return badges
    badges = ["Clang 22" if prof["comp"] == "clang" else ("Cortex-A76" if prof["comp"] == "stock" else "GCC 14")]
    if prof["lto"] == "full":
        badges.append("Full-LTO")
    elif prof["lto"] == "thin":
        badges.append("ThinLTO")
    pgo = prof["pgo"]
    if pgo.startswith("cspgo"):
        badges.append("CS-PGO")
    elif pgo == "custom_split":
        badges.append("Split-PGO")
    elif pgo.startswith("rust_"):
        badges.append("Rust-PGO")
    elif pgo != "none":
        badges.append("PGO")
    for tag, lbl in (
        ("bolt", "BOLT"),
        ("exttsp", "Ext-TSP"),
        ("splitmf", "SMF"),
        ("wpd", "WPD"),
        ("bsym", "Bsym"),
        ("ipapta", "IPA-PTA"),
        ("part1", "Part1"),
        ("vcheap", "VCheap"),
        ("unroll", "Unroll"),
        ("rustfat", "Fat-LTO"),
    ):
        if tag in extras:
            badges.append(lbl)
    if prof["dsp"]:
        badges.append("DSP")
    if len(badges) == 1:
        if prof["comp"] == "stock":
            badges.extend(["Upstream Flags", "RELR"])
        else:
            badges.append(f"-{prof['opt']}")
    return badges


def stage_static_assets(repo_dir):
    repo_path = Path(repo_dir)
    # 1. Favicon
    (repo_path / "favicon.svg").write_text(FAVICON_SVG, encoding="utf-8", newline="\n")

    # 2. Desktop screenshots (3-slide showcase)
    shot_w, shot_h = 1280, 800
    has_shot = False
    dst_dir = repo_path / "assets"
    for fname in ("screenshot.jpg", "screenshot-settings.jpg", "screenshot-apps.jpg"):
        src_shot = ROOT_DIR / "assets" / fname
        if src_shot.is_file():
            dst_dir.mkdir(parents=True, exist_ok=True)
            dst_shot = dst_dir / fname
            if (not dst_shot.exists()) or dst_shot.stat().st_size != src_shot.stat().st_size:
                shutil.copy2(src_shot, dst_shot)
            if fname == "screenshot.jpg":
                shot_w, shot_h = read_jpeg_dimensions(dst_shot)
                has_shot = True

    # 3. robots.txt & sitemap.xml
    (repo_path / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n",
        encoding="utf-8",
        newline="\n",
    )
    today_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    (repo_path / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f'  <url><loc>{SITE_URL}/</loc><lastmod>{today_iso}</lastmod><changefreq>daily</changefreq></url>\n'
        '</urlset>\n',
        encoding="utf-8",
        newline="\n",
    )
    return has_shot, shot_w, shot_h


def generate_html(repo_dir):
    repo_path = Path(repo_dir)
    repo_path.mkdir(parents=True, exist_ok=True)

    pkgs = get_packages(repo_path)
    pkgs.sort(key=lambda x: x.get("package", "").lower())
    profiles = parse_package_profiles()
    local_tools = discover_local_tools()
    has_shot, shot_w, shot_h = stage_static_assets(repo_path)

    total_pkgs = len(pkgs)
    total_bytes = sum(int(p.get("size", 0) or 0) for p in pkgs)
    total_size = format_size(total_bytes)
    now_dt = datetime.datetime.now(datetime.timezone.utc)
    now_utc = now_dt.strftime("%Y-%m-%d %H:%M UTC")
    now_iso = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    # Map every binary .deb cleanly back to Source + category + profile
    profile_table = {}
    pkg_rows_json = []
    src_sections = {}
    src_synopses = {}
    cat_counts = {"all": 0, "flagship": 0, "tuned": 0, "mint": 0, "tool": 0}
    unmapped = 0
    unique_sources = set()

    for p in pkgs:
        name = p.get("package", "")
        ver = p.get("version", "")
        arch = p.get("architecture", "arm64")
        size = int(p.get("size", 0) or 0)
        desc = p.get("description", "")
        fn = p.get("filename", f"pool/main/{name}_{ver}_{arch}.deb")
        raw_src = p.get("source", "")
        src = (raw_src.split()[0].strip() if raw_src else "") or name
        sec = p.get("section", "")
        maint = (p.get("maintainer", "") + " " + p.get("original-maintainer", "") + " " + p.get("homepage", "")).lower()

        unique_sources.add(src)
        if src not in src_sections and sec:
            src_sections[src] = sec
        if src not in src_synopses or name == src:
            src_synopses[src] = desc

        prof = profiles.get(src) or profiles.get(name)
        if not prof and src == "mint-info-gigi":
            prof = profiles.get("mint-info")

        if name in local_tools or src in local_tools:
            cat = "tool"
            pkey = "lmde_tool"
            profile_table.setdefault(pkey, {"comp": "hw", "pill": "LMDE Pi 5 Tool"})
            gain = None
        elif name == "firefox" or src == "firefox":
            cat = "flagship"
            pkey = "flagship_firefox"
            profile_table.setdefault(pkey, {"comp": "clang", "pill": "Clang 22 · CS-PGO · Cross-ThinLTO"})
            gain = 59.2
        elif src == "mesa":
            cat = "flagship"
            pkey = "flagship_mesa"
            profile_table.setdefault(pkey, {"comp": "clang", "pill": "Clang 22 · FullLTO · CS-PGO · BOLT-22"})
            gain = 24.5
        elif "lmde-pi5" in name and (name.startswith("linux-image-") or name.startswith("linux-headers-")):
            cat = "flagship"
            pkey = "flagship_kernel"
            profile_table.setdefault(pkey, {"comp": "clang", "pill": "LLVM ThinLTO · Cortex-A76 Kernel"})
            gain = 74.8
        elif prof and prof["rec"] == "keep_faster":
            cat = "tuned"
            pkey = f"{prof['winner']}|{prof['pgo']}|{prof['extra']}|{int(prof['dsp'])}"
            extras_set = _parse_extra_set(prof.get("extra", ""))
            ui_comp = "rust" if (prof["comp"] == "stock" and "rustfat" in extras_set) else ("gcc" if prof["comp"] == "stock" else prof["comp"])
            profile_table.setdefault(pkey, {"comp": ui_comp, "pill": format_profile_pill(prof, is_mint=False)})
            gain = prof["gain"]
        elif prof and prof["rec"] == "keep_stock_a76":
            cat = "tuned"
            pkey = "stock_a76"
            profile_table.setdefault(pkey, {"comp": "gcc", "pill": "Cortex-A76 · Upstream Flags"})
            gain = prof["gain"] if (isinstance(prof["gain"], (int, float)) and prof["gain"] >= 0.5) else None
        elif prof and prof["rec"] == "keep_mandatory_mint":
            cat = "mint"
            pkey = f"mint_{prof['winner']}|{prof['pgo']}|{prof['extra']}|{int(prof['dsp'])}"
            profile_table.setdefault(pkey, {"comp": "mint", "pill": format_profile_pill(prof, is_mint=True)})
            gain = None
        elif "linuxmint" in maint or "+gigi" in ver or "+lmde" in ver or "+mint" in ver:
            cat = "mint"
            pkey = "mint_stock_a76"
            profile_table.setdefault(pkey, {"comp": "mint", "pill": "Mint ARM64 · Cortex-A76"})
            gain = None
        else:
            unmapped += 1
            cat = "tuned"
            pkey = "stock_a76"
            profile_table.setdefault(pkey, {"comp": "gcc", "pill": "Cortex-A76 · Upstream Flags"})
            gain = None

        cat_counts["all"] += 1
        cat_counts[cat] += 1
        pkg_rows_json.append([name, ver, arch, size, fn, desc, src, cat, pkey, gain])

    # Compute overall v6 winner stats from package-profiles.conf, but only showcase Curated Top-12 highlights
    all_gains = []
    stock_a76_count = sum(1 for prof in profiles.values() if prof["rec"] == "keep_stock_a76")
    for pkg, prof in profiles.items():
        if prof["gain"] is None:
            continue
        is_strong_a76 = (prof["rec"] == "keep_stock_a76" and prof["gain"] >= 2.0)
        if prof["rec"] == "keep_faster" or is_strong_a76:
            all_gains.append(prof["gain"])
    all_gains.sort()
    total_winners = len(all_gains)
    median_gain = round(all_gains[len(all_gains) // 2], 1) if all_gains else 5.1
    mean_gain = round(sum(all_gains) / len(all_gains), 1) if all_gains else 8.2

    benchmarks_json = []
    for pkg, desc_en, desc_de in CURATED_HIGHLIGHTS:
        prof = profiles.get(pkg)
        if not prof or prof["gain"] is None:
            continue
        extras_set = _parse_extra_set(prof.get("extra", ""))
        if prof["comp"] == "clang":
            b_comp = "clang"
        elif prof["comp"] == "stock" and "rustfat" in extras_set:
            b_comp = "rust"
        else:
            b_comp = "gcc" if prof["comp"] == "gcc" else "stock_a76"
        benchmarks_json.append({
            "pkg": pkg,
            "gain": prof["gain"],
            "comp": b_comp,
            "badges": build_benchmark_badges(prof)[:4],
            "desc_en": desc_en,
            "desc_de": desc_de,
        })
    benchmarks_json.sort(key=lambda x: -x["gain"])

    mint_sources = sum(1 for prof in profiles.values() if prof["rec"] == "keep_mandatory_mint")
    tool_sources = len(local_tools)
    total_sources = len(unique_sources) or (len(profiles) + tool_sources)
    payload = {
        "meta": {
            "suite": "gigi",
            "updatedUtc": now_utc,
            "updatedIso": now_iso,
            "totalPkgs": total_pkgs,
            "totalSources": total_sources,
            "totalBytes": total_bytes,
            "totalSize": total_size,
            "counts": cat_counts,
            "winners": total_winners,
            "medianGain": median_gain,
            "meanGain": mean_gain,
            "stockA76Count": stock_a76_count,
            "mintSources": mint_sources,
            "toolSources": tool_sources,
        },
        "profiles": profile_table,
        "benchmarks": benchmarks_json,
        "packages": pkg_rows_json,
    }
    payload_json = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")

    og_image_tags = ""
    if has_shot:
        og_image_tags = f"""  <meta property="og:image" content="{SITE_URL}/assets/screenshot.jpg">
  <meta property="og:image:type" content="image/jpeg">
  <meta property="og:image:width" content="{shot_w}">
  <meta property="og:image:height" content="{shot_h}">
  <meta property="og:image:alt" content="LMDE 7 Cinnamon 6.6 desktop running natively on Raspberry Pi 5">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:image" content="{SITE_URL}/assets/screenshot.jpg">"""
    else:
        og_image_tags = '  <meta name="twitter:card" content="summary">'

    json_ld = json.dumps({
        "@context": "https://schema.org",
        "@type": "SoftwareApplication",
        "name": "LMDE 7 ARM64 for Raspberry Pi 5",
        "applicationCategory": "OperatingSystem",
        "operatingSystem": "Linux (Debian 13 Trixie / LMDE 7 Gigi ARM64)",
        "url": f"{SITE_URL}/",
        "downloadUrl": f"https://github.com/{REPO_SLUG}/releases/latest",
        "license": "https://opensource.org/licenses/MIT",
        "author": {"@type": "Person", "name": "GamingTux"},
    }, separators=(",", ":"))

    html_doc = f"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>LMDE 7 ARM64 — Linux Mint Cinnamon for Raspberry Pi 5, CM5 &amp; Pi 500</title>
  <meta name="description" content="Download Linux Mint for Raspberry Pi 5: LMDE 7 ARM64 Cinnamon (Debian 13) for Pi 5, CM5 &amp; Pi 500. Fast ready-to-flash image with direct security updates.">
  <meta name="theme-color" content="#111412">
  <link rel="canonical" href="{SITE_URL}/">
  <link rel="icon" type="image/svg+xml" href="favicon.svg">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="LMDE 7 ARM64 for Raspberry Pi 5">
  <meta property="og:title" content="LMDE 7 ARM64 — Linux Mint Cinnamon for Raspberry Pi 5, CM5 &amp; Pi 500">
  <meta property="og:description" content="Authentic Cinnamon 6.6 on Raspberry Pi 5 with {total_pkgs} GPG-signed ARM64 packages ({total_size}), +c0pi5 security-safe versioning, native Pi 5 settings app, and ready-to-flash Btrfs images.">
  <meta property="og:url" content="{SITE_URL}/">
  <meta property="og:locale" content="en_US">
  <meta property="og:locale:alternate" content="de_DE">
{og_image_tags}
  <script type="application/ld+json">{json_ld}</script>
  <script>
  (function(){{try{{var t=localStorage.getItem('lmde_theme');if(!t)t=matchMedia('(prefers-color-scheme:light)').matches?'light':'dark';document.documentElement.dataset.theme=t;var m=document.querySelector('meta[name="theme-color"]');if(m)m.content=t==='light'?'#f6f8f5':'#111412';}}catch(e){{}}}})();
  </script>
  <style>
    :root, [data-theme="dark"] {{
      color-scheme: dark;
      --bg: #111412; --bg-subtle: #151916; --surface: #181c19; --elevated: #202622; --code-bg: #0c0f0d;
      --border: #2a322c; --border-subtle: #202722; --border-strong: #3a453d;
      --text: #e7ece6; --text-sec: #a3afa4; --text-muted: #859387;
      --mint-fill: #78be47; --mint-hover: #88cc58; --mint-on-fill: #0c1509;
      --mint-text: #86c858; --mint-soft: rgba(120,190,71,.12); --mint-border: rgba(134,200,88,.30);
      --b-gcc-bg: #192431; --b-gcc-fg: #7db8f5; --b-gcc-bd: #283e56;
      --b-clg-bg: #152725; --b-clg-fg: #5ed4c6; --b-clg-bd: #234742;
      --b-opt-bg: #282114; --b-opt-fg: #eab354; --b-opt-bd: #493b1f;
      --b-mnt-bg: #1a2816; --b-mnt-fg: #8fd060; --b-mnt-bd: #2e4b25;
      --b-hw-bg:  #2a1a20; --b-hw-fg:  #e08fa5; --b-hw-bd:  #4d2b37;
      --warn-fg: #f0c46c; --err-bg: #2a1719; --err-fg: #f0949a; --err-bd: #59292e;
      --shadow-card: 0 1px 2px rgba(0,0,0,.35), 0 8px 24px rgba(0,0,0,.22);
      --shadow-desk: 0 24px 60px rgba(0,0,0,.62), 0 4px 16px rgba(0,0,0,.38);
      --nav-bg: rgba(17,20,18,.88);
    }}
    [data-theme="light"] {{
      color-scheme: light;
      --bg: #f6f8f5; --bg-subtle: #eef2ec; --surface: #ffffff; --elevated: #f0f4ee; --code-bg: #141915;
      --border: #d7dfd5; --border-subtle: #e4eae2; --border-strong: #b8c5b6;
      --text: #1a201b; --text-sec: #465248; --text-muted: #5c6a5e;
      --mint-fill: #2c7a3b; --mint-hover: #246731; --mint-on-fill: #ffffff;
      --mint-text: #2a6c30; --mint-soft: rgba(44,122,59,.10); --mint-border: rgba(44,122,59,.28);
      --b-gcc-bg: #eaf3fc; --b-gcc-fg: #1d5799; --b-gcc-bd: #c4dcf6;
      --b-clg-bg: #e6f6f4; --b-clg-fg: #0f6960; --b-clg-bd: #bce6e0;
      --b-opt-bg: #fdf4e3; --b-opt-fg: #8c5308; --b-opt-bd: #efd5a6;
      --b-mnt-bg: #ebf6e7; --b-mnt-fg: #2a6922; --b-mnt-bd: #c3e2ba;
      --b-hw-bg:  #fcebf0; --b-hw-fg:  #992b4c; --b-hw-bd:  #f0c5d3;
      --warn-fg: #8c5308; --err-bg: #fdedee; --err-fg: #9a212a; --err-bd: #ecb9bd;
      --shadow-card: 0 1px 2px rgba(20,32,22,.05), 0 6px 20px rgba(20,32,22,.06);
      --shadow-desk: 0 24px 52px rgba(18,28,20,.22), 0 4px 12px rgba(18,28,20,.12);
      --nav-bg: rgba(246,248,245,.90);
    }}
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      background: var(--bg); color: var(--text);
      font-family: "Inter", "Ubuntu", "Cantarell", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      line-height: 1.6; -webkit-font-smoothing: antialiased;
      transition: background-color 150ms ease, color 150ms ease;
    }}
    code, pre, .mono {{
      font-family: "JetBrains Mono", "DejaVu Sans Mono", ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace;
      font-variant-numeric: tabular-nums;
    }}
    a {{ color: var(--mint-text); text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    .wrap {{ max-width: 1180px; margin: 0 auto; padding: 0 clamp(1rem, 3vw, 1.75rem); }}
    .wrap-narrow {{ max-width: 880px; margin: 0 auto; padding: 0 clamp(1rem, 3vw, 1.75rem); }}
    .band {{ padding: clamp(3rem, 5.5vw, 4.75rem) 0; }}
    .band-alt {{ background: var(--bg-subtle); border-top: 1px solid var(--border-subtle); border-bottom: 1px solid var(--border-subtle); }}

    /* Navbar */
    .topbar {{
      position: sticky; top: 0; z-index: 40; height: 60px;
      background: var(--nav-bg); backdrop-filter: blur(10px);
      border-bottom: 1px solid var(--border-subtle);
    }}
    .topbar-inner {{ height: 100%; display: flex; align-items: center; justify-content: space-between; gap: 12px; }}
    .brand {{ display: inline-flex; align-items: center; gap: 10px; color: var(--text); font-weight: 700; font-size: 1rem; letter-spacing: -.01em; }}
    .brand:hover {{ text-decoration: none; }}
    .brand span {{ color: var(--mint-text); }}
    .nav-links {{ display: none; gap: 22px; font-size: .88rem; color: var(--text-sec); }}
    .nav-links a {{ color: inherit; }}
    .nav-links a:hover {{ color: var(--text); text-decoration: none; }}
    @media (min-width: 860px) {{ .nav-links {{ display: flex; }} }}
    .nav-utils {{ display: flex; align-items: center; gap: 8px; }}
    .lang-grp {{ display: inline-flex; border: 1px solid var(--border); border-radius: 6px; overflow: hidden; background: var(--surface); }}
    .lang-btn {{ border: 0; background: transparent; color: var(--text-sec); padding: 6px 10px; font-size: 12px; font-weight: 650; cursor: pointer; }}
    .lang-btn[data-active="true"] {{ background: var(--mint-soft); color: var(--mint-text); }}
    .icon-btn {{
      width: 36px; height: 36px; border-radius: 6px; border: 1px solid var(--border);
      background: var(--surface); color: var(--text); display: inline-flex; align-items: center; justify-content: center; cursor: pointer;
    }}
    .icon-btn:hover, .gh-btn:hover {{ border-color: var(--mint-text); text-decoration: none; }}
    .gh-btn {{
      display: none; align-items: center; gap: 6px; height: 36px; padding: 0 12px; border-radius: 6px;
      border: 1px solid var(--border); background: var(--surface); color: var(--text); font-size: 12px; font-weight: 600;
    }}
    @media (min-width: 560px) {{ .gh-btn {{ display: inline-flex; }} }}

    /* Typography & Eyebrow */
    .eyebrow {{
      display: inline-flex; align-items: center; gap: 8px; font-size: 12px; font-weight: 650;
      letter-spacing: .07em; text-transform: uppercase; color: var(--mint-text); margin-bottom: 8px;
    }}
    .eyebrow::before {{ content: ""; width: 14px; height: 2px; background: var(--mint-text); border-radius: 2px; }}
    h1 {{ font-size: clamp(2.05rem, 4.3vw, 3.2rem); font-weight: 760; line-height: 1.12; letter-spacing: -.028em; max-width: 28ch; margin: 0 auto; }}
    h1 .accent {{ display: block; color: var(--mint-text); font-size: clamp(1.25rem, 2.3vw, 1.85rem); font-weight: 650; line-height: 1.28; letter-spacing: -.015em; margin-top: 8px; }}
    h2 {{ font-size: clamp(1.45rem, 2.5vw, 1.95rem); font-weight: 700; line-height: 1.22; letter-spacing: -.02em; }}
    h3 {{ font-size: 1.02rem; font-weight: 650; line-height: 1.35; }}
    .lead {{ color: var(--text-sec); font-size: 1rem; max-width: 66ch; margin: 14px auto 0; }}
    .sub {{ color: var(--text-sec); font-size: .95rem; max-width: 64ch; margin-top: 8px; }}

    /* Hero */
    .hero {{ text-align: center; padding: clamp(2.5rem, 5vw, 4.25rem) 0 clamp(2.5rem, 5vw, 4rem); }}
    .status-pill {{
      display: inline-flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 8px;
      padding: 6px 14px; border-radius: 999px; border: 1px solid var(--border); background: var(--surface);
      color: var(--text-sec); font-size: 12px; margin-bottom: 20px;
    }}
    .status-dot {{ width: 8px; height: 8px; border-radius: 50%; background: var(--mint-fill); flex-shrink: 0; }}
    .cta-row {{ margin-top: 26px; display: flex; flex-wrap: wrap; justify-content: center; gap: 12px; }}
    .btn {{
      display: inline-flex; align-items: center; justify-content: center; gap: 8px;
      padding: 11px 20px; border-radius: 8px; font-size: .9rem; font-weight: 650; cursor: pointer;
      transition: background 140ms ease, border-color 140ms ease, transform 120ms ease;
    }}
    .btn:hover {{ text-decoration: none; }}
    .btn-primary {{ background: var(--mint-fill); color: var(--mint-on-fill); border: 1px solid transparent; box-shadow: inset 0 1px 0 rgba(255,255,255,.18); }}
    .btn-primary:hover {{ background: var(--mint-hover); transform: translateY(-1px); }}
    .btn-secondary {{ background: var(--surface); color: var(--text); border: 1px solid var(--border-strong); }}
    .btn-secondary:hover {{ background: var(--elevated); border-color: var(--mint-text); }}
    .rel-strip {{
      margin-top: 14px; display: flex; flex-wrap: wrap; align-items: center; justify-content: center;
      gap: 6px 14px; font-size: 12px; color: var(--text-muted);
    }}
    .showcase-wrap {{ max-width: 1040px; margin: 34px auto 0; }}
    .showcase-frame {{
      position: relative; padding: 8px; border-radius: 14px; background: linear-gradient(180deg, var(--elevated), var(--surface));
      border: 1px solid var(--border-strong); box-shadow: var(--shadow-desk), inset 0 1px 0 rgba(255,255,255,.08);
      cursor: zoom-in;
    }}
    .carousel-nav {{
      position: absolute; top: 50%; transform: translateY(-50%); z-index: 3;
      width: 38px; height: 38px; border-radius: 999px; border: 1px solid rgba(255,255,255,.22);
      background: rgba(15,19,16,.72); color: #f2f5f2; backdrop-filter: blur(6px);
      display: inline-flex; align-items: center; justify-content: center; font-size: 20px; line-height: 1; cursor: pointer;
      transition: background 140ms ease, border-color 140ms ease, transform 120ms ease;
    }}
    .carousel-nav:hover {{ background: rgba(15,19,16,.92); border-color: var(--mint-fill); color: var(--mint-fill); }}
    .carousel-prev {{ left: 18px; }}
    .carousel-next {{ right: 18px; }}
    .shot-tabs {{ margin-top: 12px; display: flex; flex-wrap: wrap; justify-content: center; gap: 8px; }}
    .shot-tab {{
      padding: 6px 13px; border-radius: 999px; border: 1px solid var(--border); background: var(--surface);
      color: var(--text-sec); font-size: 12px; font-weight: 600; cursor: pointer; transition: all 140ms ease;
    }}
    .shot-tab:hover {{ border-color: var(--mint-text); color: var(--text); }}
    .shot-tab[data-active="true"] {{ background: var(--mint-soft); color: var(--mint-text); border-color: var(--mint-border); }}
    .showcase-frame img {{ display: block; width: 100%; height: auto; border-radius: 8px; border: 1px solid rgba(0,0,0,.35); }}
    .shot-caption {{ margin-top: 10px; font-size: 12px; color: var(--text-muted); }}

    /* Cards & Grids */
    .card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; box-shadow: var(--shadow-card); }}
    .grid-4 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr)); gap: 12px; }}
    .grid-3 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr)); gap: 16px; }}
    .grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 360px), 1fr)); gap: 16px; }}
    .card-pad {{ padding: 18px 20px; }}
    .card-hdr {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px; flex-wrap: wrap; }}
    .card-err {{ background: var(--err-bg); border-color: var(--err-bd); color: var(--err-fg); }}

    /* Hero KPI Proof Strip & Flagship Metric Rows */
    .proof-strip {{
      max-width: 1040px; margin: 28px auto 0;
      display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 215px), 1fr)); gap: 12px; text-align: left;
    }}
    .proof-tile {{
      padding: 14px 16px; border-radius: 10px; background: var(--surface);
      border: 1px solid var(--border); box-shadow: var(--shadow-card);
    }}
    .proof-num {{ font-size: 1.45rem; font-weight: 760; color: var(--mint-text); line-height: 1.15; letter-spacing: -.02em; }}
    .proof-lbl {{ font-size: .82rem; font-weight: 650; color: var(--text); margin-top: 4px; }}
    .proof-sub {{ font-size: 11.5px; color: var(--text-muted); margin-top: 2px; line-height: 1.35; }}
    .m-row {{ margin-top: 12px; }}
    .m-top {{ display: flex; align-items: baseline; justify-content: space-between; gap: 8px; font-size: 12.5px; margin-bottom: 5px; }}
    .m-top strong {{ color: var(--mint-text); white-space: nowrap; }}
    .m-meta {{ font-size: 11.5px; color: var(--text-muted); margin-top: 3px; }}
    .footnote {{
      margin-top: 14px; padding: 11px 14px; border-radius: 8px; border: 1px solid var(--border-subtle);
      background: var(--surface); font-size: 12px; color: var(--text-muted); line-height: 1.55;
    }}

    /* Badges */
    .pill {{
      display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 5px;
      font-size: 12px; font-weight: 600; line-height: 1.4; white-space: nowrap; border: 1px solid transparent;
    }}
    .pill-gcc   {{ background: var(--b-gcc-bg); color: var(--b-gcc-fg); border-color: var(--b-gcc-bd); }}
    .pill-clang {{ background: var(--b-clg-bg); color: var(--b-clg-fg); border-color: var(--b-clg-bd); }}
    .pill-opt   {{ background: var(--b-opt-bg); color: var(--b-opt-fg); border-color: var(--b-opt-bd); }}
    .pill-mint  {{ background: var(--b-mnt-bg); color: var(--b-mnt-fg); border-color: var(--b-mnt-bd); }}
    .pill-hw    {{ background: var(--b-hw-bg);  color: var(--b-hw-fg);  border-color: var(--b-hw-bd);  }}
    .pill-err   {{ background: rgba(0,0,0,.22); color: var(--err-fg); border-color: var(--err-bd); }}
    .badge-row {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }}

    /* Inline mini code strip */
    .mini-code {{
      margin-top: 12px; padding: 10px 12px; border-radius: 8px; background: var(--code-bg);
      border: 1px solid var(--border); color: #dce4dc; font-size: 12px; overflow-x: auto; white-space: nowrap;
    }}
    .term-cm {{ color: #788b7a; }} .term-str {{ color: #9fd674; }} .term-flg {{ color: #d6b86e; }}

    /* Filter / Toolbar Controls */
    .sec-head {{ display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 16px; margin-bottom: 20px; }}
    .controls {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }}
    .filter-btn {{
      background: var(--surface); color: var(--text-sec); border: 1px solid var(--border);
      padding: 6px 12px; border-radius: 6px; font-size: 12px; font-weight: 500; cursor: pointer;
    }}
    .filter-btn[data-active="true"] {{ background: var(--mint-soft); color: var(--mint-text); border-color: var(--mint-border); font-weight: 650; }}
    .select-ctl {{
      background: var(--surface); color: var(--text); border: 1px solid var(--border);
      padding: 6px 10px; border-radius: 6px; font-size: 12px; cursor: pointer;
    }}

    /* Benchmark Explorer */
    .bench-kpi {{
      padding: 12px 18px; background: var(--elevated); border-bottom: 1px solid var(--border);
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; font-size: 12px;
    }}
    .bench-kpi-nums {{ display: flex; flex-wrap: wrap; gap: 6px 18px; }}
    .bench-row {{
      display: grid; grid-template-columns: 185px 1fr auto 84px; gap: 14px; align-items: center;
      padding: 11px 18px; border-bottom: 1px solid var(--border-subtle); cursor: pointer; transition: background 120ms ease;
    }}
    .bench-row:last-child {{ border-bottom: 0; }}
    .bench-row:hover {{ background: var(--elevated); }}
    .bench-name {{ font-weight: 650; font-size: .88rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
    .bench-desc {{ font-size: 12px; color: var(--text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
    .bar-track {{ width: 100%; height: 10px; border-radius: 999px; background: var(--elevated); border-left: 2px solid var(--border-strong); overflow: hidden; }}
    .bar-fill {{ height: 100%; border-radius: 999px; }}
    .bench-gain {{ font-weight: 700; font-size: .88rem; text-align: right; color: var(--mint-text); white-space: nowrap; }}
    .bench-gain.overflow {{ color: var(--b-opt-fg); }}
    .bench-foot {{ padding: 12px 18px; border-top: 1px solid var(--border-subtle); display: flex; justify-content: center; background: var(--surface); }}
    @media (max-width: 820px) {{
      .bench-row {{ grid-template-columns: 1fr auto; gap: 6px 10px; }}
      .bench-row .bar-track {{ grid-column: 1 / -1; }}
      .bench-row .bench-badges {{ grid-column: 1 / -1; }}
    }}

    /* lmde-pi-settings Spotlight */
    .split-12 {{ display: grid; grid-template-columns: 1fr; gap: 24px; align-items: center; }}
    @media (min-width: 920px) {{ .split-12 {{ grid-template-columns: 7fr 5fr; }} }}
    .feat-mini {{ padding: 12px 14px; border-radius: 8px; border: 1px solid var(--border); background: var(--surface); }}
    .feat-mini strong {{ display: block; font-size: .88rem; margin-bottom: 4px; }}
    .feat-mini span {{ font-size: 12px; color: var(--text-muted); line-height: 1.45; display: block; }}
    .shield-hdr {{ display: flex; align-items: center; gap: 12px; margin-bottom: 12px; }}
    .shield-ico {{
      width: 40px; height: 40px; border-radius: 8px; background: var(--mint-soft); color: var(--mint-text);
      border: 1px solid var(--mint-border); display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0;
    }}

    /* 3-Tab Install Box */
    .tab-bar {{
      padding: 8px 12px; background: var(--elevated); border-bottom: 1px solid var(--border);
      display: flex; flex-wrap: wrap; gap: 6px;
    }}
    .install-tab {{
      display: inline-flex; align-items: center; gap: 6px; padding: 8px 14px; border-radius: 7px;
      border: 1px solid transparent; background: transparent; color: var(--text-sec); font-size: .86rem; cursor: pointer;
    }}
    .install-tab[data-active="true"] {{
      background: var(--surface); color: var(--text); border-color: var(--border-strong);
      border-bottom: 2px solid var(--mint-text); font-weight: 650;
    }}
    .term-bar {{
      padding: 8px 14px; background: #131814; border-bottom: 1px solid #232b24; color: #96a598;
      display: flex; align-items: center; justify-content: space-between; gap: 10px; font-size: 12px;
    }}
    .copy-btn {{
      display: inline-flex; align-items: center; gap: 6px; padding: 5px 10px; border-radius: 6px;
      border: 1px solid #313d33; background: #1b221c; color: #dce4dc; font-size: 12px; font-weight: 600; cursor: pointer;
    }}
    .copy-btn:hover {{ border-color: #78be47; color: #86c858; }}
    .term-pre {{
      background: var(--code-bg); color: #e2ebe1; padding: 18px 20px; overflow-x: auto;
      font-size: .84rem; line-height: 1.65; -webkit-overflow-scrolling: touch;
    }}

    /* APT Package Catalog */
    .catalog-bar {{ display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-bottom: 14px; }}
    .search-box {{ position: relative; flex: 1; min-width: 240px; }}
    .search-box svg {{ position: absolute; left: 12px; top: 50%; transform: translateY(-50%); color: var(--text-muted); pointer-events: none; }}
    .search-input {{
      width: 100%; padding: 9px 12px 9px 36px; border-radius: 8px; border: 1px solid var(--border);
      background: var(--surface); color: var(--text); font-size: .9rem; outline: none;
    }}
    .search-input:focus {{ border-color: var(--mint-text); box-shadow: 0 0 0 3px var(--mint-soft); }}
    .table-wrap {{ overflow-x: auto; }}
    table {{ width: 100%; border-collapse: collapse; text-align: left; font-size: .88rem; }}
    th {{
      background: var(--elevated); padding: 11px 14px; border-bottom: 1px solid var(--border);
      color: var(--text-muted); font-size: 12px; font-weight: 650; text-transform: uppercase; letter-spacing: .04em;
    }}
    td {{ padding: 11px 14px; border-bottom: 1px solid var(--border-subtle); vertical-align: middle; }}
    tbody tr:last-child td {{ border-bottom: 0; }}
    tbody tr:hover td {{ background: var(--elevated); }}
    .pkg-title {{ font-weight: 650; font-size: .9rem; }}
    .pkg-desc {{ font-size: 12px; color: var(--text-muted); margin-top: 2px; line-height: 1.35; }}
    .dl-btn {{
      display: inline-flex; align-items: center; gap: 5px; padding: 5px 10px; border-radius: 6px;
      border: 1px solid var(--border-strong); background: var(--surface); color: var(--text); font-size: 12px; font-weight: 600; white-space: nowrap;
    }}
    .dl-btn:hover {{ background: var(--mint-fill); color: var(--mint-on-fill); border-color: var(--mint-fill); text-decoration: none; }}
    .pager {{ padding: 12px 16px; border-top: 1px solid var(--border-subtle); display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 10px; }}
    @media (max-width: 720px) {{
      #pkg-table thead {{ display: none; }}
      #pkg-table tbody tr {{
        display: grid; grid-template-columns: 1fr auto; gap: 6px 10px;
        padding: 12px 14px; border-bottom: 1px solid var(--border-subtle);
      }}
      #pkg-table tbody td {{ padding: 0; border: 0; }}
      #pkg-table tbody td.col-name {{ grid-column: 1 / -1; }}
      #pkg-table tbody td.col-dl {{ justify-self: end; align-self: center; }}
    }}

    /* FAQ & Footer */
    details.faq {{ background: var(--surface); border: 1px solid var(--border); border-radius: 10px; margin-bottom: 10px; }}
    details.faq summary {{
      list-style: none; cursor: pointer; padding: 14px 16px; font-weight: 650; font-size: .94rem;
      display: flex; align-items: center; justify-content: space-between; gap: 12px;
    }}
    details.faq summary::-webkit-details-marker {{ display: none; }}
    details.faq .faq-body {{ padding: 0 16px 16px; font-size: .88rem; color: var(--text-sec); line-height: 1.6; }}
    details.faq[open] .chev {{ transform: rotate(180deg); }}
    .chev {{ transition: transform 150ms ease; flex-shrink: 0; }}
    footer {{ padding: 28px 0; border-top: 1px solid var(--border-subtle); font-size: 12px; color: var(--text-muted); }}
    .foot-inner {{ display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; }}
    .foot-links {{ display: flex; flex-wrap: wrap; gap: 16px; }}

    /* Lightbox */
    .lightbox {{
      display: none; position: fixed; inset: 0; z-index: 60; padding: 16px;
      background: rgba(8,11,9,.90); align-items: center; justify-content: center; cursor: zoom-out;
    }}
    .lightbox.open {{ display: flex; }}
    .lightbox img {{ max-width: 100%; max-height: 92vh; border-radius: 10px; border: 1px solid var(--border-strong); }}
    .hidden {{ display: none !important; }}
    @media (prefers-reduced-motion: reduce) {{ *, *::before, *::after {{ transition: none !important; scroll-behavior: auto !important; }} }}
  </style>
</head>
<body>

  <!-- Sticky Navbar -->
  <header class="topbar">
    <div class="wrap topbar-inner">
      <a href="#hero" class="brand">
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" width="30" height="30" aria-hidden="true">
          <defs>
            <linearGradient id="nbBg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#87b85e"/><stop offset="100%" stop-color="#568934"/></linearGradient>
            <linearGradient id="nbSoc" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#3a4137"/><stop offset="100%" stop-color="#222620"/></linearGradient>
          </defs>
          <rect x="2" y="2" width="28" height="28" rx="7" fill="url(#nbBg)"/>
          <rect x="2.5" y="2.5" width="27" height="27" rx="6.5" fill="none" stroke="#ffffff" stroke-opacity="0.24"/>
          <g stroke="#e8f4dd" stroke-width="1.8" stroke-linecap="round">
            <line x1="12.5" y1="6.2" x2="12.5" y2="9"/><line x1="19.5" y1="6.2" x2="19.5" y2="9"/>
            <line x1="12.5" y1="23" x2="12.5" y2="25.8"/><line x1="19.5" y1="23" x2="19.5" y2="25.8"/>
            <line x1="6.2" y1="12.5" x2="9" y2="12.5"/><line x1="6.2" y1="19.5" x2="9" y2="19.5"/>
            <line x1="23" y1="12.5" x2="25.8" y2="12.5"/><line x1="23" y1="19.5" x2="25.8" y2="19.5"/>
          </g>
          <rect x="9" y="9" width="14" height="14" rx="3" fill="url(#nbSoc)" stroke="#e8f4dd" stroke-width="1.2"/>
          <path d="M12.5 13.5 h7 M14.2 13.5 v5.5 M17.8 13.5 v4.3 c0 0.9 0.5 1.2 1.3 1.2" fill="none" stroke="#b0e382" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
        LMDE 7 <span>ARM64</span>
      </a>

      <nav class="nav-links" aria-label="Primary">
        <a href="#highlights" data-i18n="nav_arch">Architecture</a>
        <a href="#benchmarks" data-i18n="nav_bench">Benchmarks</a>
        <a href="#pi-settings" data-i18n="nav_settings">Pi Settings</a>
        <a href="#install" data-i18n="nav_install">Install</a>
        <a href="#packages" data-i18n="nav_pkgs">APT Catalog</a>
        <a href="#faq">FAQ</a>
      </nav>

      <div class="nav-utils">
        <div class="lang-grp" role="group" aria-label="Language">
          <button id="langDe" class="lang-btn" data-active="false" onclick="setLang('de')">DE</button>
          <button id="langEn" class="lang-btn" data-active="true" onclick="setLang('en')">EN</button>
        </div>
        <button id="btnTheme" class="icon-btn" onclick="toggleTheme()" aria-label="Toggle color theme">
          <svg id="icoSun" class="hidden" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>
          <svg id="icoMoon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>
        </button>
        <a class="gh-btn" href="https://github.com/{REPO_SLUG}" target="_blank" rel="noopener">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 .5C5.65.5.5 5.65.5 12c0 5.08 3.29 9.39 7.86 10.91.58.11.79-.25.79-.56 0-.28-.01-1.02-.02-2-3.2.7-3.88-1.54-3.88-1.54-.52-1.33-1.28-1.68-1.28-1.68-1.05-.72.08-.7.08-.7 1.16.08 1.77 1.19 1.77 1.19 1.03 1.77 2.7 1.26 3.36.96.1-.75.4-1.26.73-1.55-2.55-.29-5.24-1.28-5.24-5.68 0-1.25.45-2.28 1.19-3.08-.12-.29-.52-1.46.11-3.04 0 0 .97-.31 3.17 1.18a11 11 0 0 1 5.78 0c2.2-1.49 3.17-1.18 3.17-1.18.63 1.58.23 2.75.11 3.04.74.8 1.19 1.83 1.19 3.08 0 4.41-2.69 5.39-5.25 5.67.41.36.78 1.07.78 2.15 0 1.55-.01 2.8-.01 3.18 0 .31.21.68.8.56A11.51 11.51 0 0 0 23.5 12C23.5 5.65 18.35.5 12 .5z"/></svg>
          GitHub
        </a>
      </div>
    </div>
  </header>

  <main>
    <!-- 1. Hero + Live Release Hydration + Desktop Showcase -->
    <section id="hero" class="hero">
      <div class="wrap">
        <div class="status-pill mono">
          <span class="status-dot"></span>
          <span>LMDE 7 "Gigi" · Debian 13 Trixie · Custom Pi 5 Kernel · BOLT-22 Mesa · CS-PGO Firefox · {now_utc}</span>
        </div>

        <h1>
          <span data-i18n="hero_h1_a">Linux Mint Debian Edition</span>
          <span class="accent" data-i18n="hero_h1_b">possibly the best full desktop Linux for Raspberry Pi 5.</span>
        </h1>

        <p class="lead" data-i18n="hero_sub">
          Linux Mint for Raspberry Pi 5: The beloved Cinnamon desktop as LMDE 7 ARM64 built on Raspberry Pi OS (Debian 13 Trixie) — purpose-built for Raspberry Pi 5, Compute Module 5 (CM5) &amp; Pi 500. Simply flash the ready-to-use image to an SD card or NVMe SSD and start right away: noticeably faster web browsing, smoother gaming and 3D graphics, space-saving storage, and direct Debian security updates.
        </p>

        <div class="cta-row">
          <a id="ctaDownload" href="https://github.com/{REPO_SLUG}/releases/latest" target="_blank" rel="noopener" class="btn btn-primary">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
            <span id="ctaDownloadText" data-i18n="cta_download">Download Pi 5 Image (.img.xz)</span>
          </a>
          <a href="#benchmarks" class="btn btn-secondary">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>
            <span data-i18n="cta_bench">Measured Gains</span>
          </a>
        </div>

        <div class="rel-strip mono">
          <span id="relTag">GitHub Releases</span>
          <span>·</span>
          <span id="relMeta">Btrfs zstd:15 Image (.img.xz)</span>
          <span>·</span>
          <a id="relSha" href="https://github.com/{REPO_SLUG}/releases/latest/download/SHA256SUMS.txt" target="_blank" rel="noopener">SHA256SUMS.txt</a>
          <span>·</span>
          <a id="relNotes" href="https://github.com/{REPO_SLUG}/releases/latest" target="_blank" rel="noopener" data-i18n="rel_notes">Release Notes</a>
          <span>·</span>
          <a href="lmde-arm64.gpg" download>GPG Key</a>
        </div>

        <div class="proof-strip">
          <div class="proof-tile">
            <div class="proof-num mono" data-i18n="kpi1_n">+24.5%</div>
            <div class="proof-lbl" data-i18n="kpi1_t">Gaming &amp; 3D Graphics</div>
            <div class="proof-sub" data-i18n="kpi1_s">BOLT-22 Mesa Draw Calls · Shaders +23.6% · glmark2 +16.6%</div>
          </div>
          <div class="proof-tile">
            <div class="proof-num mono" data-i18n="kpi2_n">+59.2%</div>
            <div class="proof-lbl" data-i18n="kpi2_t">Faster Web Browsing</div>
            <div class="proof-sub" data-i18n="kpi2_s">CS-PGO Firefox 9.43 vs. 5.92 · +27.9% vs. RPi Chromium</div>
          </div>
          <div class="proof-tile">
            <div class="proof-num mono" data-i18n="kpi3_n">+29.9%</div>
            <div class="proof-lbl" data-i18n="kpi3_t">Storage Read · −41% Space</div>
            <div class="proof-sub" data-i18n="kpi3_s">Btrfs zstd vs. ext4 · 141.6 vs. 109.0 MB/s (24k files)</div>
          </div>
          <div class="proof-tile">
            <div class="proof-num mono" data-i18n="kpi4_n">+74.8%</div>
            <div class="proof-lbl" data-i18n="kpi4_t">Desktop Snappiness</div>
            <div class="proof-sub" data-i18n="kpi4_s">Kernel IPC · Syscalls +45.2% · Cortex-A76 Package Pool</div>
          </div>
        </div>

        {f'''<div class="showcase-wrap">
          <div class="showcase-frame" onclick="openLightbox()" title="Click to enlarge">
            <button type="button" class="carousel-nav carousel-prev" onclick="event.stopPropagation();stepShot(-1)" aria-label="Previous screenshot">&#8249;</button>
            <img id="shotImg" src="assets/screenshot.jpg" width="{shot_w}" height="{shot_h}" decoding="async" fetchpriority="high" alt="LMDE 7 Cinnamon 6.6 desktop running natively on Raspberry Pi 5">
            <button type="button" class="carousel-nav carousel-next" onclick="event.stopPropagation();stepShot(1)" aria-label="Next screenshot">&#8250;</button>
          </div>
          <div class="shot-tabs" role="tablist" aria-label="Screenshots">
            <button type="button" class="shot-tab" data-shot="0" data-active="true" onclick="setShot(0)" data-i18n="shot_tab_1">1. Cinnamon Desktop</button>
            <button type="button" class="shot-tab" data-shot="1" data-active="false" onclick="setShot(1)" data-i18n="shot_tab_2">2. Pi 5 Settings</button>
            <button type="button" class="shot-tab" data-shot="2" data-active="false" onclick="setShot(2)" data-i18n="shot_tab_3">3. Apps &amp; Browsing</button>
          </div>
          <p id="shotCaption" class="shot-caption mono">Live capture on CM5 Laptop · Cinnamon 6.6.9 · Kernel 6.18.65-lmde-pi5 · Btrfs · 1.14 GiB RAM (Click to zoom)</p>
        </div>''' if has_shot else ''}
      </div>
    </section>

    <!-- 2. Hardware Compatibility Strip -->
    <section id="compatibility" class="band band-alt" style="padding: 2.25rem 0;">
      <div class="wrap">
        <div class="grid-4">
          <div class="card card-pad">
            <div class="card-hdr"><strong>Raspberry Pi 5</strong><span class="pill pill-mint" data-i18n="sup_full">Full Support</span></div>
            <p style="font-size:12px;color:var(--text-muted)">4 / 8 / 16 GB · VideoCore VII · PCIe Gen 3 NVMe · Dual 4K60 · PWM Active Cooler</p>
          </div>
          <div class="card card-pad">
            <div class="card-hdr"><strong>Compute Module 5</strong><span class="pill pill-mint" data-i18n="sup_full">Full Support</span></div>
            <p style="font-size:12px;color:var(--text-muted)">IO Board &amp; CM5 Carrier/Laptops · NVMe · rpi-suspend &amp; UPower Power Profiles</p>
          </div>
          <div class="card card-pad">
            <div class="card-hdr"><strong>Raspberry Pi 500</strong><span class="pill pill-mint" data-i18n="sup_full">Full Support</span></div>
            <p style="font-size:12px;color:var(--text-muted)">All-in-One Keyboard Desktop · Passive Cooling + Undervolt Preset (−20 mV)</p>
          </div>
          <div class="card card-pad card-err">
            <div class="card-hdr"><strong>Pi 4 / 400 / 3 / Zero 2W</strong><span class="pill pill-err" data-i18n="sup_no">Unsupported</span></div>
            <p style="font-size:12px;opacity:.92" data-i18n="sigill_short">ARMv8.2-A (Cortex-A76 + Crypto + FP16 + DotProd) required — older boards crash with SIGILL.</p>
          </div>
        </div>
      </div>
    </section>

    <!-- 3. 4 Real-World Performance Pillars -->
    <section id="highlights" class="band">
      <div class="wrap">
        <div class="eyebrow" data-i18n="eyebrow_arch">Performance You Actually Feel</div>
        <h2 data-i18n="h2_arch">Faster Gaming, Browsing, Storage &amp; Everyday Snappiness.</h2>
        <p class="sub" data-i18n="sub_arch">Every layer of LMDE 7 ARM64 is engineered for Raspberry Pi 5 (BCM2712) and verified on real hardware against Stock Raspberry Pi OS &amp; Debian 13 — with zero-delay security updates.</p>

        <div class="grid-2" style="margin-top:24px">
          <div class="card card-pad">
            <div class="card-hdr"><h3 data-i18n="pil1_t">Gaming &amp; 3D Graphics</h3><span class="pill pill-clang">Kernel + BOLT-22 Mesa</span></div>
            <p style="font-size:.9rem;color:var(--text-sec)" data-i18n="pil1_d">Custom LLVM ThinLTO Pi 5 kernel (8 MB V3D GPU superpages, 2 MB mTHP) paired with FullLTO + CS-PGO + BOLT-22 Mesa VideoCore VII (V3D OpenGL ES 3.1 &amp; V3DV Vulkan 1.3) — smoother frame pacing, faster shader compilation, and 100% bit-exact rendering.</p>
            <div class="badge-row"><span class="pill pill-mint">+24.5% Draw Calls</span><span class="pill pill-mint">Shaders +18–24%</span><span class="pill pill-mint">glmark2 +16.6%</span><span class="pill pill-gcc">44% Smaller Mesa</span></div>
          </div>

          <div class="card card-pad">
            <div class="card-hdr"><h3 data-i18n="pil2_t">Faster Web Browsing</h3><span class="pill pill-opt">3-Pass CS-PGO Firefox</span></div>
            <p style="font-size:.9rem;color:var(--text-sec)" data-i18n="pil2_d">Official Raspberry Pi OS Firefox (+rpt, Widevine DRM + 9 pre-installed language packs) rebuilt with Clang 22 Cross-ThinLTO &amp; 3-Pass CS-PGO plus our Pi 5 X11 Canvas2D fix — snappier web apps, scrolling, and tabs than both Stock Firefox and RPi Chromium.</p>
            <div class="badge-row"><span class="pill pill-mint">Speedometer 9.43 (+59.2%)</span><span class="pill pill-mint">+27.9% vs. Chromium</span><span class="pill pill-opt">MotionMark +97.0%</span></div>
          </div>

          <div class="card card-pad">
            <div class="card-hdr"><h3 data-i18n="pil3_t">Read Throughput &amp; Space Savings</h3><span class="pill pill-mint">Btrfs zstd vs. ext4</span></div>
            <p style="font-size:.9rem;color:var(--text-sec)" data-i18n="pil3_d">Pre-compressed Btrfs zstd:15 rootfs (switching automatically to zstd:1 + discard=async on NVMe or zstd:3 on SD/USB) reads 24,045 real desktop files +28–30% faster than Stock ext4 while cutting disk usage by 39–41% — paired with RAM /tmp and 8 GB zstd ZRAM.</p>
            <div class="badge-row"><span class="pill pill-mint">+29.9% Cold Read</span><span class="pill pill-mint">−41.1% Space vs. ext4</span><span class="pill pill-gcc">RAM /tmp + 8 GB ZRAM</span></div>
          </div>

          <div class="card card-pad">
            <div class="card-hdr"><h3 data-i18n="pil4_t">Everyday Desktop Snappiness</h3><span class="pill pill-clang">Kernel + Cortex-A76 Pool</span></div>
            <p style="font-size:.9rem;color:var(--text-sec)" data-i18n="pil4_d">Instant window switches, faster app launches, and smoother multitasking via +74.8% faster Kernel IPC, +45.2% faster syscalls, 0.5 ms schedutil ramp-up, multi-core IRQ steering, and {total_winners} verified Cortex-A76 speedup packages — with Equal-700 zero-delay Debian CVEs.</p>
            <div class="badge-row"><span class="pill pill-mint">+74.8% IPC</span><span class="pill pill-mint">+45.2% Syscalls</span><span class="pill pill-opt">icu/ffmpeg/bash +25–32%</span><span class="pill pill-gcc">0-Delay CVEs</span></div>
          </div>
        </div>
      </div>
    </section>

    <!-- 4. Real-Hardware Flagship Benchmarks & Curated Top-12 Highlights -->
    <section id="benchmarks" class="band band-alt">
      <div class="wrap">
        <div class="sec-head">
          <div>
            <div class="eyebrow" data-i18n="eyebrow_bench">Real-Hardware Benchmarks (BCM2712)</div>
            <h2 data-i18n="h2_bench">Measured on Pi 5 silicon — not marketing estimates.</h2>
            <p class="sub" data-i18n="sub_bench">Every headline gain below was verified bare-metal on Compute Module 5 (2.80 GHz, throttled=0x0) against official Raspberry Pi OS &amp; Debian 13 Stock.</p>
          </div>
        </div>

        <!-- 4a. 4 Flagship Stack Benchmark Cards (2x2) -->
        <div class="grid-2">
          <div class="card card-pad">
            <div class="card-hdr">
              <strong data-i18n="fb1_t">Gaming &amp; 3D (Mesa BOLT-22 + V3D)</strong>
              <span class="pill pill-clang">26.2.8+c0pi5</span>
            </div>
            <div class="m-row">
              <div class="m-top"><span data-i18n="fb1_m1">30k Draw-Calls + State Switches</span><strong class="mono">+24.5%</strong></div>
              <div class="bar-track"><div class="bar-fill" style="width:74%;background:var(--b-clg-fg)"></div></div>
              <div class="m-meta mono">138.8 → 172.7 K/s (Peak 175.4 K/s)</div>
            </div>
            <div class="m-row">
              <div class="m-top"><span data-i18n="fb1_m2">48 Cold V3D Shaders Compile</span><strong class="mono">+17.7%</strong></div>
              <div class="bar-track"><div class="bar-fill" style="width:62%;background:var(--mint-fill)"></div></div>
              <div class="m-meta mono">151.7 → 128.9 ms (Peak 122.8 ms / +23.6%)</div>
            </div>
            <div class="m-row">
              <div class="m-top"><span data-i18n="fb1_m3">glmark2-es2 [ideas] (3D Scene)</span><strong class="mono">+16.6%</strong></div>
              <div class="bar-track"><div class="bar-fill" style="width:55%;background:var(--mint-fill)"></div></div>
              <div class="m-meta mono">814 → 949 FPS · 720p Upload +3.9% · Bit-exact</div>
            </div>
          </div>

          <div class="card card-pad">
            <div class="card-hdr">
              <strong data-i18n="fb2_t">Web Browsing (Firefox v3 CS-PGO)</strong>
              <span class="pill pill-opt">162.0+c0pi5</span>
            </div>
            <div class="m-row">
              <div class="m-top"><span data-i18n="fb2_m1">Speedometer 3.1 vs. Stock FF</span><strong class="mono">+59.2%</strong></div>
              <div class="bar-track"><div class="bar-fill" style="width:86%;background:var(--b-opt-fg)"></div></div>
              <div class="m-meta mono">5.92 → 9.43 (Peak 9.57 · 60.3 s vs. 87.8 s)</div>
            </div>
            <div class="m-row">
              <div class="m-top"><span data-i18n="fb2_m2">Speedometer 3.1 vs. Chromium</span><strong class="mono">+27.9%</strong></div>
              <div class="bar-track"><div class="bar-fill" style="width:52%;background:var(--mint-fill)"></div></div>
              <div class="m-meta mono">7.37 (RPi Chromium 156) → 9.43</div>
            </div>
            <div class="m-row">
              <div class="m-top"><span data-i18n="fb2_m3">MotionMark 1.3.1 (X11 Fix)</span><strong class="mono">+97.0%</strong></div>
              <div class="bar-track"><div class="bar-fill" style="width:97%;background:var(--b-clg-fg)"></div></div>
              <div class="m-meta mono">99.8 → 196.6 · HW WebRender + WebGL2</div>
            </div>
          </div>

          <div class="card card-pad">
            <div class="card-hdr">
              <strong data-i18n="fb3_t">Storage Read &amp; Space (Btrfs zstd vs. ext4)</strong>
              <span class="pill pill-mint">PCIe Gen 3 NVMe</span>
            </div>
            <div class="m-row">
              <div class="m-top"><span data-i18n="fb3_m1">Cold Read (24,045 Desktop Files)</span><strong class="mono">+29.9%</strong></div>
              <div class="bar-track"><div class="bar-fill" style="width:76%;background:var(--mint-fill)"></div></div>
              <div class="m-meta mono">109.0 → 141.6 MB/s (zstd:15) · 139.6 MB/s (zstd:1)</div>
            </div>
            <div class="m-row">
              <div class="m-top"><span data-i18n="fb3_m2">Disk Space Used (751 MiB Files)</span><strong class="mono">−41.1%</strong></div>
              <div class="bar-track"><div class="bar-fill" style="width:82%;background:var(--mint-fill)"></div></div>
              <div class="m-meta mono">823.6 MiB (ext4) → 484.7 MiB (zstd:15) · 503.2 MiB (zstd:1)</div>
            </div>
            <div class="m-row">
              <div class="m-top"><span data-i18n="fb3_m3">Cold Seq. Read (500 MiB Corpus)</span><strong class="mono">+7.9%</strong></div>
              <div class="bar-track"><div class="bar-fill" style="width:45%;background:var(--b-clg-fg)"></div></div>
              <div class="m-meta mono">742.2 → 800.6 MB/s (Peak 945 MB/s) · zstd:1 Write 641.5 MB/s</div>
            </div>
          </div>

          <div class="card card-pad">
            <div class="card-hdr">
              <strong data-i18n="fb4_t">Snappiness &amp; Latency (Custom Pi 5 Kernel)</strong>
              <span class="pill pill-clang">6.18.65-lmde-pi5</span>
            </div>
            <div class="m-row">
              <div class="m-top"><span data-i18n="fb4_m1">Context-Switch / IPC (pipe)</span><strong class="mono">+74.8%</strong></div>
              <div class="bar-track"><div class="bar-fill" style="width:94%;background:var(--mint-fill)"></div></div>
              <div class="m-meta mono">6.91 µs → 3.95 µs (−42.8% latency)</div>
            </div>
            <div class="m-row">
              <div class="m-top"><span data-i18n="fb4_m2">Syscall Latency (getpid)</span><strong class="mono">+45.2%</strong></div>
              <div class="bar-track"><div class="bar-fill" style="width:65%;background:var(--mint-fill)"></div></div>
              <div class="m-meta mono">150.8 ns → 103.8 ns (−31.1% latency)</div>
            </div>
            <div class="m-row">
              <div class="m-top"><span data-i18n="fb4_m3">256 MB Random TLB + V3D</span><strong class="mono">−4.6%</strong></div>
              <div class="bar-track"><div class="bar-fill" style="width:28%;background:var(--b-clg-fg)"></div></div>
              <div class="m-meta mono">108.9 → 104.0 ns · V3D Superpages 8 MB</div>
            </div>
          </div>
        </div>

        <!-- 4b. Curated Top-12 Household-Name System Highlights (clean & concise) -->
        <div class="card" style="overflow:hidden;margin-top:18px">
          <div class="bench-kpi mono">
            <div class="bench-kpi-nums" id="benchKpi"></div>
            <span style="color:var(--text-muted)" id="benchScaleLbl">Top 12 Everyday System Highlights (vs. Debian 13 Stock)</span>
          </div>
          <div id="benchRows"></div>
        </div>

        <p class="footnote" data-i18n="bench_footnote">
          Transparency note: All flagship benchmarks were measured on bare-metal BCM2712 hardware (throttled=0x0, bit-exact GPU pixel hashes). Purely GPU-fillrate-bound 3D scenes remain limited by V3D clock speed, and Pi 5 hardware video decode covers HEVC/H.265 (AV1/VP9/H.264 use NEON CPU decode). For extreme 2D-canvas vector stress tests or 1080p60 video under X11 where Firefox trails Chromium architecturally, Chromium remains available as an optional companion.
        </p>
      </div>
    </section>

    <!-- 5. Native lmde-pi-settings Spotlight -->
    <section id="pi-settings" class="band">
      <div class="wrap split-12">
        <div>
          <div class="eyebrow" data-i18n="eyebrow_gui">New in LMDE 7 ARM64</div>
          <h2 data-i18n="h2_gui">Native Raspberry Pi hardware settings inside Cinnamon.</h2>
          <p class="sub" data-i18n="sub_gui">lmde-pi-settings integrates natively as an official tile under System Settings → Hardware — built with Mint-Y GTK3 + XApp (Dark &amp; Light), zero root GUI, and 100% universal across all Pi 5 systems.</p>
          <div class="grid-2" style="margin-top:18px;gap:12px">
            <div class="feat-mini"><strong data-i18n="gui_f1_t">Live Telemetry (0% Idle CPU)</strong><span data-i18n="gui_f1_d">SoC, RP1 &amp; NVMe temps, PWM RPM, 3A/5A PSU detection, throttling status &amp; clipboard system report.</span></div>
            <div class="feat-mini"><strong data-i18n="gui_f2_t">Power, Cooling &amp; Undervolt/OC</strong><span data-i18n="gui_f2_d">Password-free UPower D-Bus profiles, native Pi 5 fan curves (live sysfs preview) &amp; 3A-guarded clock tuning.</span></div>
            <div class="feat-mini"><strong data-i18n="gui_f3_t">Standby, PCIe Gen 3 &amp; ZRAM</strong><span data-i18n="gui_f3_d">Universal rpi-suspend options (with microSD rootfs lock), PCIe Gen 3 (8 GT/s) &amp; dual-sync ZRAM.</span></div>
            <div class="feat-mini"><strong data-i18n="gui_f4_t">EEPROM &amp; RPi Beta Repo</strong><span data-i18n="gui_f4_d">Boot order presets (NVMe/SD/USB), POWER_OFF_ON_HALT, GPIO buses, LEDs &amp; one-click Kernel/Mesa beta channel.</span></div>
          </div>
        </div>

        <div class="card card-pad">
          <div class="shield-hdr">
            <div class="shield-ico">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="9 12 11 14 15 10"/></svg>
            </div>
            <div>
              <strong style="display:block;font-size:.95rem" data-i18n="tryboot_card_t">Unbrickable via Pi 5 tryboot</strong>
              <span style="font-size:12px;color:var(--text-muted)" data-i18n="tryboot_card_s">60-second confirmation + automatic rollback</span>
            </div>
          </div>
          <p style="font-size:13px;color:var(--text-sec);line-height:1.6" data-i18n="tryboot_card_d">Risky boot edits (undervolt, overclock, PCIe Gen 3, 5A USB override) never touch config.txt directly — they boot via /boot/firmware/tryboot.txt. If the Pi hangs or isn't confirmed within 60s, the next reboot cleanly restores your proven config.txt.</p>
          <div style="margin-top:14px;padding-top:12px;border-top:1px solid var(--border-subtle)">
            <div style="font-size:12px;color:var(--text-muted);margin-bottom:8px" data-i18n="lang_strip_lbl">Natively translated into 8 pre-installed languages:</div>
            <div class="badge-row mono" style="margin-top:0">
              <span class="pill pill-mint">EN</span><span class="pill pill-mint">DE</span><span class="pill pill-mint">FR</span><span class="pill pill-mint">ES</span>
              <span class="pill pill-mint">IT</span><span class="pill pill-mint">NL</span><span class="pill pill-mint">PL</span><span class="pill pill-mint">PT</span>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- 6. 3-Tab Installation Box -->
    <section id="install" class="band band-alt">
      <div class="wrap">
        <div class="eyebrow" data-i18n="eyebrow_inst">Quick Start</div>
        <h2 data-i18n="h2_inst">Three clean ways to install on Raspberry Pi 5</h2>

        <div class="card" style="margin-top:20px;overflow:hidden">
          <div class="tab-bar" role="tablist">
            <button class="install-tab" data-itab="image" data-active="true" onclick="setInstallTab('image')">
              <span data-i18n="itab_1">1. Flash Btrfs Image</span>
              <span class="pill pill-mint" data-i18n="badge_rec">Recommended</span>
            </button>
            <button class="install-tab" data-itab="script" data-active="false" onclick="setInstallTab('script')" data-i18n="itab_2">2. Convert Pi OS 64-bit</button>
            <button class="install-tab" data-itab="apt" data-active="false" onclick="setInstallTab('apt')" data-i18n="itab_3">3. Add APT Repo Only</button>
          </div>
          <div class="term-bar">
            <span id="termLabel" class="mono">bash — Raspberry Pi 5 / CM5 / Pi 500</span>
            <button class="copy-btn" onclick="copyInstallCmd()">
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
              <span id="copyBtnText" data-i18n="btn_copy">Copy</span>
            </button>
          </div>
          <pre id="termCode" class="term-pre mono"></pre>
        </div>
      </div>
    </section>

    <!-- 7. Upgraded Interactive APT Package Catalog -->
    <section id="packages" class="band">
      <div class="wrap">
        <div class="sec-head" style="margin-bottom:14px">
          <div>
            <div class="eyebrow" data-i18n="eyebrow_pkg">Live APT Repository · Suite gigi / main</div>
            <h2 data-i18n="h2_pkg">Interactive Package Catalog</h2>
          </div>
          <div id="pkgCountLbl" class="mono" style="font-size:12px;color:var(--text-muted)"></div>
        </div>

        <div class="catalog-bar">
          <div class="search-box">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
            <input id="pkgSearch" class="search-input" type="search" oninput="onSearchInput()" placeholder="Search packages (e.g. ffmpeg, cinnamon, lmde-pi-settings)… Press / to focus">
          </div>
          <div class="controls">
            <button class="filter-btn" data-pcat="all" data-active="true" onclick="setPkgCat('all')" id="pTabAll">All</button>
            <button class="filter-btn" data-pcat="flagship" data-active="false" onclick="setPkgCat('flagship')" id="pTabFlag">Flagship Pi 5</button>
            <button class="filter-btn" data-pcat="tuned" data-active="false" onclick="setPkgCat('tuned')" id="pTabTuned">Cortex-A76 v6</button>
            <button class="filter-btn" data-pcat="mint" data-active="false" onclick="setPkgCat('mint')" id="pTabMint">Mint ARM64</button>
            <button class="filter-btn" data-pcat="tool" data-active="false" onclick="setPkgCat('tool')" id="pTabTool">Tools</button>
            <select id="pkgSort" class="select-ctl" onchange="renderPackages(true)" aria-label="Sort packages">
              <option value="name">Name A–Z</option>
              <option value="name_desc">Name Z–A</option>
              <option value="size">Size ↓</option>
              <option value="speedup">Speedup ↓</option>
            </select>
          </div>
        </div>

        <div class="card" style="overflow:hidden">
          <div class="table-wrap">
            <table id="pkg-table">
              <thead>
                <tr>
                  <th data-i18n="th_pkg">Package</th>
                  <th data-i18n="th_prof">Compiler Profile</th>
                  <th data-i18n="th_ver">Version</th>
                  <th data-i18n="th_size">Size</th>
                  <th style="text-align:right" data-i18n="th_dl">Download</th>
                </tr>
              </thead>
              <tbody id="pkgTbody"></tbody>
            </table>
          </div>
          <noscript>
            <div style="padding:18px;font-size:13px;color:var(--text-sec)">
              JavaScript is disabled. Browse raw APT metadata directly:
              <a href="dists/gigi/main/binary-arm64/Packages">Packages index</a> ·
              <a href="lmde-arm64.gpg">GPG Key</a>
            </div>
          </noscript>
          <div id="pkgPager" class="pager hidden">
            <button id="btnPkgMore" class="filter-btn" onclick="showMorePkgs()"></button>
            <button id="btnPkgAll" class="filter-btn" onclick="showAllPkgs()"></button>
          </div>
        </div>
      </div>
    </section>

    <!-- 8. Engineering FAQ -->
    <section id="faq" class="band band-alt">
      <div class="wrap-narrow">
        <div class="eyebrow">FAQ</div>
        <h2 style="margin-bottom:20px" data-i18n="h2_faq">Frequently Asked Technical Questions</h2>

        <details class="faq" open>
          <summary><span data-i18n="faq1_q">Will LMDE 7 ARM64 run on Raspberry Pi 4, Pi 400, or Pi 3?</span><svg class="chev" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"/></svg></summary>
          <div class="faq-body" data-i18n="faq1_a">No. All compiled binaries target BCM2712 Cortex-A76 (-mcpu=cortex-a76+crypto, ARMv8.2-A + FP16 + DotProd). Older ARMv8.0-A boards like Pi 4 (Cortex-A72) lack these instructions and crash with Illegal instruction (SIGILL). setup-pi-lmde.sh checks hardware automatically.</div>
        </details>
        <details class="faq">
          <summary><span data-i18n="faq2_q">Does this repository delay official Debian security updates?</span><svg class="chev" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"/></svg></summary>
          <div class="faq-body" data-i18n="faq2_a">No — zero delay. Equal-700 APT pinning (mintUpdate-compatible) and +c0pi5 versioning (+b* &lt; +c0pi5 &lt; +deb13u*) ensure official trixie-security updates always win immediately via apt or mintupdate. All 38 crypto/TLS/SSH/SUID packages remain untouched Debian Stock, and a daily 03:15 UTC CI watch automatically rebuilds updates.</div>
        </details>
        <details class="faq">
          <summary><span data-i18n="faq3_q">Does LMDE 7 ARM64 use X11 or Wayland?</span><svg class="chev" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"/></svg></summary>
          <div class="faq-body" data-i18n="faq3_a">Cinnamon X11 (vc4 KMS modesetting) is the default for full compatibility with Cinnamon applets, screen recording, GParted, Synaptic, and MintSources. Cinnamon Wayland is pre-installed and selectable directly on the Slick Greeter login screen.</div>
        </details>
        <details class="faq">
          <summary><span data-i18n="faq4_q">How safe are the custom Pi 5 Kernel and BOLT-22 Mesa packages?</span><svg class="chev" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"/></svg></summary>
          <div class="faq-body" data-i18n="faq4_a">Both build directly from official archive.raspberrypi.com (+rpt) sources without unsafe flags (-ffast-math is never used). The custom kernel boots from an isolated os_prefix=lmde-pi5/ slot while keeping the stock RPi OS kernel untouched for instant fallback via lmde-kernel-ctl or tryboot — and Equal-700 +c0pi5 versioning ensures newer official +rpt updates always win automatically until our weekly CI rebuilds them.</div>
        </details>
        <details class="faq">
          <summary><span data-i18n="faq5_q">How do I upgrade an older LMDE ARM64 (+pi5 / +pi5r2) installation?</span><svg class="chev" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"/></svg></summary>
          <div class="faq-body" data-i18n="faq5_a">Simply update via mintupdate or sudo apt update &amp;&amp; sudo apt full-upgrade. lmde-pi-default-settings (≥ 1.0.5) automatically deploys Equal-700 pinning, Pi 5 tuning, and our Firefox X11 Canvas2D fix (+97% MotionMark) without overwriting your personal settings.</div>
        </details>
      </div>
    </section>
  </main>

  <footer>
    <div class="wrap foot-inner">
      <p data-i18n="footer_disc">LMDE 7 ARM64 — Independent community project by GamingTux (not affiliated with Linux Mint or Raspberry Pi Ltd.).</p>
      <div class="foot-links">
        <a href="https://github.com/{REPO_SLUG}" target="_blank" rel="noopener">GitHub</a>
        <a href="https://github.com/{REPO_SLUG}/releases/latest" target="_blank" rel="noopener">Releases</a>
        <a href="lmde-arm64.gpg" download>GPG Key</a>
        <a href="https://github.com/{REPO_SLUG}/actions" target="_blank" rel="noopener">CI Status</a>
      </div>
    </div>
  </footer>

  {f'<div id="lightbox" class="lightbox" onclick="closeLightbox()"><img id="lightboxImg" src="assets/screenshot.jpg" width="{shot_w}" height="{shot_h}" alt="LMDE 7 Cinnamon 6.6 desktop full view"></div>' if has_shot else ''}

  <script id="repo-data" type="application/json">{payload_json}</script>
  <script>
  (function() {{
    const DATA = JSON.parse(document.getElementById('repo-data').textContent);
    const PKGS = DATA.packages.map(r => ({{
      name: r[0], ver: r[1], arch: r[2], size: r[3], fn: r[4], desc: r[5],
      src: r[6], cat: r[7], pkey: r[8], gain: r[9],
      search: (r[0] + ' ' + r[6] + ' ' + r[5] + ' ' + r[1] + ' ' + ((DATA.profiles[r[8]] || {{}}).pill || '')).toLowerCase()
    }}));
    const BENCH = DATA.benchmarks || [];

    const state = {{
      lang: 'en',
      benchCat: 'all',
      benchExpanded: false,
      installTab: 'image',
      pkgCat: 'all',
      pkgLimit: 40,
      release: null,
      imgFilename: 'lmde7-arm64-pi5-*.img.xz',
      rafId: 0
    }};

    const I18N = {{
      en: {{
        nav_arch: "Performance", nav_bench: "Benchmarks", nav_settings: "Pi Settings", nav_install: "Install", nav_pkgs: "APT Catalog",
        hero_h1_a: "Linux Mint Debian Edition", hero_h1_b: "possibly the best full desktop Linux for Raspberry Pi 5.",
        hero_sub: "Linux Mint for Raspberry Pi 5: The beloved Cinnamon desktop as LMDE 7 ARM64 built on Raspberry Pi OS (Debian 13 Trixie) — purpose-built for Raspberry Pi 5, Compute Module 5 (CM5) & Pi 500. Simply flash the ready-to-use image to an SD card or NVMe SSD and start right away: noticeably faster web browsing, smoother gaming and 3D graphics, space-saving storage, and direct Debian security updates.",
        cta_download: "Download Pi 5 Image (.img.xz)", cta_bench: "Measured Gains", rel_notes: "Release Notes",
        kpi1_n: "+24.5%", kpi1_t: "Gaming & 3D Graphics", kpi1_s: "BOLT-22 Mesa Draw Calls · Shaders +23.6% · glmark2 +16.6%",
        kpi2_n: "+59.2%", kpi2_t: "Faster Web Browsing", kpi2_s: "CS-PGO Firefox 9.43 vs. 5.92 · +27.9% vs. RPi Chromium",
        kpi3_n: "+29.9%", kpi3_t: "Storage Read · −41% Space", kpi3_s: "Btrfs zstd vs. ext4 · 141.6 vs. 109.0 MB/s (24k files)",
        kpi4_n: "+74.8%", kpi4_t: "Desktop Snappiness", kpi4_s: "Kernel IPC · Syscalls +45.2% · Cortex-A76 Package Pool",
        shot_tab_1: "1. Cinnamon Desktop", shot_tab_2: "2. Pi 5 Settings", shot_tab_3: "3. Apps & Browsing",
        shot_cap_1: "Live capture on CM5 Laptop · Cinnamon 6.6.9 · Kernel 6.18.65-lmde-pi5 · Btrfs · 1.14 GiB RAM (Click to zoom)",
        shot_cap_2: "Native lmde-pi-settings inside Cinnamon · Live sensors, throttled=0x0, Btrfs zstd:1 & 627 +c0pi5 packages (Click to zoom)",
        shot_cap_3: "Everyday multitasking: CS-PGO Firefox, Linux Mint Software Manager (Flathub) & htop (Click to zoom)",
        sup_full: "Full Support", sup_no: "Unsupported",
        sigill_short: "ARMv8.2-A (Cortex-A76 + Crypto + FP16 + DotProd) required — older boards crash with SIGILL.",
        eyebrow_arch: "Performance You Actually Feel", h2_arch: "Faster Gaming, Browsing, Storage & Everyday Snappiness.",
        sub_arch: `Every layer of LMDE 7 ARM64 is engineered for Raspberry Pi 5 (BCM2712) and verified on real hardware against Stock Raspberry Pi OS & Debian 13 — with zero-delay security updates.`,
        pil1_t: "Gaming & 3D Graphics",
        pil1_d: "Custom LLVM ThinLTO Pi 5 kernel (8 MB V3D GPU superpages, 2 MB mTHP) paired with FullLTO + CS-PGO + BOLT-22 Mesa VideoCore VII (V3D OpenGL ES 3.1 & V3DV Vulkan 1.3) — smoother frame pacing, faster shader compilation, and 100% bit-exact rendering.",
        pil2_t: "Faster Web Browsing",
        pil2_d: "Official Raspberry Pi OS Firefox (+rpt, Widevine DRM + 9 pre-installed language packs) rebuilt with Clang 22 Cross-ThinLTO & 3-Pass CS-PGO plus our Pi 5 X11 Canvas2D fix — snappier web apps, scrolling, and tabs than both Stock Firefox and RPi Chromium.",
        pil3_t: "Read Throughput & Space Savings",
        pil3_d: "Pre-compressed Btrfs zstd:15 rootfs (switching automatically to zstd:1 + discard=async on NVMe or zstd:3 on SD/USB) reads 24,045 real desktop files +28–30% faster than Stock ext4 while cutting disk usage by 39–41% — paired with RAM /tmp and 8 GB zstd ZRAM.",
        pil4_t: "Everyday Desktop Snappiness",
        pil4_d: `Instant window switches, faster app launches, and smoother multitasking via +74.8% faster Kernel IPC, +45.2% faster syscalls, 0.5 ms schedutil ramp-up, multi-core IRQ steering, and ${{DATA.meta.winners}} verified Cortex-A76 speedup packages — with Equal-700 zero-delay Debian CVEs.`,
        eyebrow_bench: "Real-Hardware Benchmarks (BCM2712)", h2_bench: "Measured on Pi 5 silicon — not marketing estimates.",
        sub_bench: "Every headline gain below was verified bare-metal on Compute Module 5 (2.80 GHz, throttled=0x0) against official Raspberry Pi OS & Debian 13 Stock.",
        fb1_t: "Gaming & 3D (Mesa BOLT-22 + V3D)", fb1_m1: "30k Draw-Calls + State Switches", fb1_m2: "48 Cold V3D Shaders Compile", fb1_m3: "glmark2-es2 [ideas] (3D Scene)",
        fb2_t: "Web Browsing (Firefox v3 CS-PGO)", fb2_m1: "Speedometer 3.1 vs. Stock FF", fb2_m2: "Speedometer 3.1 vs. Chromium", fb2_m3: "MotionMark 1.3.1 (X11 Fix)",
        fb3_t: "Storage Read & Space (Btrfs zstd vs. ext4)", fb3_m1: "Cold Read (24,045 Desktop Files)", fb3_m2: "Disk Space Used (751 MiB Files)", fb3_m3: "Cold Seq. Read (500 MiB Corpus)",
        fb4_t: "Snappiness & Latency (Custom Pi 5 Kernel)", fb4_m1: "Context-Switch / IPC (pipe)", fb4_m2: "Syscall Latency (getpid)", fb4_m3: "256 MB Random TLB + V3D",
        bench_footnote: "Transparency note: All flagship benchmarks were measured on bare-metal BCM2712 hardware (throttled=0x0, bit-exact GPU pixel hashes, NOCOW direct-io NVMe A/B for ext4 vs. Btrfs). Purely GPU-fillrate-bound 3D scenes remain limited by V3D clock speed, and Pi 5 hardware video decode covers HEVC/H.265 (AV1/VP9/H.264 use NEON CPU decode). For extreme 2D-canvas vector stress tests or 1080p60 video under X11 where Firefox trails Chromium architecturally, Chromium remains available as an optional companion.",
        eyebrow_gui: "New in LMDE 7 ARM64", h2_gui: "Native Raspberry Pi hardware settings inside Cinnamon.",
        sub_gui: "lmde-pi-settings integrates natively as an official tile under System Settings → Hardware — built with Mint-Y GTK3 + XApp (Dark & Light), zero root GUI, and 100% universal across all Pi 5 systems.",
        gui_f1_t: "Live Telemetry (0% Idle CPU)", gui_f1_d: "SoC, RP1 & NVMe temps, PWM RPM, 3A/5A PSU detection, throttling status & clipboard system report.",
        gui_f2_t: "Power, Cooling & Undervolt/OC", gui_f2_d: "Password-free UPower D-Bus profiles, native Pi 5 fan curves (live sysfs preview) & 3A-guarded clock tuning.",
        gui_f3_t: "Standby, PCIe Gen 3 & ZRAM", gui_f3_d: "Universal rpi-suspend options (with microSD rootfs lock), PCIe Gen 3 (8 GT/s) & dual-sync ZRAM.",
        gui_f4_t: "EEPROM & RPi Beta Repo", gui_f4_d: "Boot order presets (NVMe/SD/USB), POWER_OFF_ON_HALT, GPIO buses, LEDs & one-click Kernel/Mesa beta channel.",
        tryboot_card_t: "Unbrickable via Pi 5 tryboot", tryboot_card_s: "60-second confirmation + automatic rollback",
        tryboot_card_d: "Risky boot edits (undervolt, overclock, PCIe Gen 3, 5A USB override) never touch config.txt directly — they boot via /boot/firmware/tryboot.txt. If the Pi hangs or isn't confirmed within 60s, the next reboot cleanly restores your proven config.txt.",
        lang_strip_lbl: "Natively translated into 8 pre-installed languages:",
        eyebrow_inst: "Quick Start", h2_inst: "Three clean ways to install on Raspberry Pi 5",
        itab_1: "1. Flash Btrfs Image", itab_2: "2. Convert Pi OS 64-bit", itab_3: "3. Add APT Repo Only", badge_rec: "Recommended", btn_copy: "Copy", copied: "Copied!",
        eyebrow_pkg: "Live APT Repository · Suite gigi / main", h2_pkg: "Interactive Package Catalog",
        p_all: "All", p_flag: "Flagship Pi 5", p_tuned: "Cortex-A76 v6", p_mint: "Mint ARM64", p_tool: "Hardware Tools",
        th_pkg: "Package", th_prof: "Compiler Profile", th_ver: "Version", th_size: "Size", th_dl: "Download",
        search_ph: "Search packages (e.g. firefox, mesa, lmde-pi5, ffmpeg)… Press / to focus",
        h2_faq: "Frequently Asked Technical Questions",
        faq1_q: "Will LMDE 7 ARM64 run on Raspberry Pi 4, Pi 400, or Pi 3?",
        faq1_a: "No. All compiled binaries target BCM2712 Cortex-A76 (-mcpu=cortex-a76+crypto, ARMv8.2-A + FP16 + DotProd). Older ARMv8.0-A boards like Pi 4 (Cortex-A72) lack these instructions and crash with Illegal instruction (SIGILL). setup-pi-lmde.sh checks hardware automatically.",
        faq2_q: "Does this repository delay official Debian security updates?",
        faq2_a: "No — zero delay. Equal-700 APT pinning (mintUpdate-compatible) and +c0pi5 versioning (+b* < +c0pi5 < +deb13u*) ensure official trixie-security updates always win immediately via apt or mintupdate. All 38 crypto/TLS/SSH/SUID packages remain untouched Debian Stock, and a daily 03:15 UTC CI watch automatically rebuilds updates.",
        faq3_q: "Does LMDE 7 ARM64 use X11 or Wayland?",
        faq3_a: "Cinnamon X11 (vc4 KMS modesetting) is the default for full compatibility with Cinnamon applets, screen recording, GParted, Synaptic, and MintSources. Cinnamon Wayland is pre-installed and selectable directly on the Slick Greeter login screen.",
        faq4_q: "How safe are the custom Pi 5 Kernel and BOLT-22 Mesa packages?",
        faq4_a: "Both build directly from official archive.raspberrypi.com (+rpt) sources without unsafe flags (-ffast-math is never used). The custom kernel boots from an isolated os_prefix=lmde-pi5/ slot while keeping the stock RPi OS kernel untouched for instant fallback via lmde-kernel-ctl or tryboot — and Equal-700 +c0pi5 versioning ensures newer official +rpt updates always win automatically until our weekly CI rebuilds them.",
        faq5_q: "How do I upgrade an older LMDE ARM64 (+pi5 / +pi5r2) installation?",
        faq5_a: "Simply update via mintupdate or sudo apt update && sudo apt full-upgrade. lmde-pi-default-settings (≥ 1.0.7) automatically deploys Equal-700 pinning, Pi 5 tuning, and our Firefox X11 Canvas2D fix (+97% MotionMark) without overwriting your personal settings.",
        footer_disc: "LMDE 7 ARM64 — Independent community project by GamingTux (not affiliated with Linux Mint or Raspberry Pi Ltd.)."
      }},
      de: {{
        nav_arch: "Performance", nav_bench: "Benchmarks", nav_settings: "Pi-Einstellungen", nav_install: "Installation", nav_pkgs: "APT-Katalog",
        hero_h1_a: "Linux Mint Debian Edition", hero_h1_b: "das vielleicht beste vollwertige Desktop-Linux für den Raspberry Pi 5.",
        hero_sub: "Linux Mint für den Raspberry Pi 5: Der beliebte Cinnamon-Desktop als LMDE 7 ARM64 auf Basis von Raspberry Pi OS (Debian 13 Trixie) – speziell optimiert für Raspberry Pi 5, Compute Module 5 (CM5) & Pi 500. Einfach das fertige Image auf SD-Karte oder NVMe-SSD flashen und sofort loslegen: spürbar schneller beim Surfen, Spielen und im Alltag, platzsparend und mit direkten Debian-Sicherheitsupdates.",
        cta_download: "Pi-5-Image herunterladen (.img.xz)", cta_bench: "Gemessene Gewinne", rel_notes: "Release-Hinweise",
        kpi1_n: "+24,5 %", kpi1_t: "Gaming & 3D-Grafik", kpi1_s: "BOLT-22 Mesa Draw-Calls · Shader +23,6 % · glmark2 +16,6 %",
        kpi2_n: "+59,2 %", kpi2_t: "Schnelleres Browsing", kpi2_s: "CS-PGO Firefox 9,43 vs. 5,92 · +27,9 % vor RPi-Chromium",
        kpi3_n: "+29,9 %", kpi3_t: "Lesedurchsatz · −41 % Platz", kpi3_s: "Btrfs zstd vs. ext4 · 141,6 vs. 109,0 MB/s (24k Dateien)",
        kpi4_n: "+74,8 %", kpi4_t: "Desktop-Snappiness", kpi4_s: "Kernel-IPC · Syscalls +45,2 % · Cortex-A76-Paketpool",
        shot_tab_1: "1. Cinnamon-Desktop", shot_tab_2: "2. Pi-5-Einstellungen", shot_tab_3: "3. Apps & Browsing",
        shot_cap_1: "Live-Aufnahme auf CM5-Laptop · Cinnamon 6.6.9 · Kernel 6.18.65-lmde-pi5 · Btrfs · 1,14 GiB RAM (Klick zum Vergrößern)",
        shot_cap_2: "Natives lmde-pi-settings in Cinnamon · Live-Sensoren, throttled=0x0, Btrfs zstd:1 & 627 +c0pi5-Pakete (Klick zum Vergrößern)",
        shot_cap_3: "Alltags-Multitasking: CS-PGO-Firefox, Linux-Mint-Anwendungsverwaltung (Flathub) & htop (Klick zum Vergrößern)",
        sup_full: "Voll unterstützt", sup_no: "Nicht unterstützt",
        sigill_short: "ARMv8.2-A (Cortex-A76 + Crypto + FP16 + DotProd) erforderlich — ältere Pis stürzen mit SIGILL ab.",
        eyebrow_arch: "Spürbare Performance im Alltag", h2_arch: "Schnelleres Gaming, Browsing, Storage & flüssigerer Alltag.",
        sub_arch: `Jede Schicht von LMDE 7 ARM64 ist gezielt für den Raspberry Pi 5 (BCM2712) optimiert und auf echter Hardware gegen Stock Raspberry Pi OS & Debian 13 gemessen — bei verzögerungsfreien Sicherheitsupdates.`,
        pil1_t: "Gaming & 3D-Grafik",
        pil1_d: "Eigener LLVM-ThinLTO-Pi-5-Kernel (8-MB-V3D-GPU-Superpages, 2-MB-mTHP) kombiniert mit FullLTO + CS-PGO + BOLT-22 Mesa VideoCore VII (V3D OpenGL ES 3.1 & V3DV Vulkan 1.3) — ruhigeres Frame-Pacing, schnellere Shader-Kompilierung und 100 % bit-exaktes Rendering.",
        pil2_t: "Schnelleres Web-Browsing",
        pil2_d: "Offizieller Raspberry-Pi-OS-Firefox (+rpt, Widevine DRM + 9 vorinstallierte Sprachpakete) neu gebaut mit Clang 22 Cross-ThinLTO & 3-Pass CS-PGO plus Pi-5-X11-Canvas2D-Fix — spürbar flottere Web-Apps, Tabs und Scrolling als Stock-Firefox und RPi-Chromium.",
        pil3_t: "Lesedurchsatz & Platzersparnis",
        pil3_d: "Vorkomprimiertes Btrfs-zstd:15-RootFS (im Betrieb adaptiv zstd:1 + discard=async auf NVMe bzw. zstd:3 auf SD/USB) liest 24.045 echte Desktop-Dateien +28–30 % schneller als Stock-ext4 und spart gleichzeitig 39–41 % Speicherplatz — kombiniert mit RAM-/tmp und 8 GB zstd-ZRAM.",
        pil4_t: "Allgemeine Desktop-Snappiness",
        pil4_d: `Flüssigere Fensterwechsel, schnellere App-Starts und reaktionsfreudiges Multitasking durch +74,8 % schnelleren Kernel-IPC, +45,2 % schnellere Syscalls, 0,5-ms-schedutil-Taktung, Multi-Core-IRQ-Verteilung und ${{DATA.meta.winners}} verifizierte Cortex-A76-Pakete — bei Equal-700 0-Delay-Debian-CVEs.`,
        eyebrow_bench: "Echte Hardware-Benchmarks (BCM2712)", h2_bench: "Gemessen auf Pi-5-Silizium — keine Schätzwerte.",
        sub_bench: "Alle Spitzenwerte wurden 1:1 auf einem Compute Module 5 (2,80 GHz, throttled=0x0) gegen offizielles Raspberry Pi OS & Debian 13 Stock gemessen.",
        fb1_t: "Gaming & 3D (Mesa BOLT-22 + V3D)", fb1_m1: "30k Draw-Calls + State-Switches", fb1_m2: "48 kalte V3D-Shader Compile", fb1_m3: "glmark2-es2 [ideas] (3D-Szene)",
        fb2_t: "Web-Browsing (Firefox v3 CS-PGO)", fb2_m1: "Speedometer 3.1 vs. Stock-FF", fb2_m2: "Speedometer 3.1 vs. Chromium", fb2_m3: "MotionMark 1.3.1 (X11-Fix)",
        fb3_t: "Lesedurchsatz & Platz (Btrfs zstd vs. ext4)", fb3_m1: "Cold Read (24.045 Desktop-Dateien)", fb3_m2: "Speicherbedarf (751 MiB Dateien)", fb3_m3: "Cold Seq. Read (500 MiB Corpus)",
        fb4_t: "Snappiness & Latenz (Eigener Pi-5-Kernel)", fb4_m1: "Context-Switch / IPC (pipe)", fb4_m2: "Syscall-Latenz (getpid)", fb4_m3: "256 MB Random-TLB + V3D",
        bench_footnote: "Transparenz-Hinweis: Alle Flagship-Werte wurden auf echter BCM2712-Hardware gemessen (throttled=0x0, bit-exakte Grafik-Hashes, NOCOW-direct-io-NVMe-A/B für ext4 vs. Btrfs). Rein GPU-fillrate-limitierte 3D-Szenen bleiben hardwarebedingt am V3D-Takt gebunden, und Hardware-Videodekodierung unterstützt auf dem Pi 5 HEVC/H.265 (AV1/VP9/H.264 per NEON-CPU). Für extreme 2D-Canvas-Vektortests oder 1080p60-Videos unter X11, bei denen Firefox architekturbedingt hinter Chromium bleibt, lässt sich Chromium jederzeit optional ergänzen.",
        eyebrow_gui: "Neu in LMDE 7 ARM64", h2_gui: "Native Raspberry-Pi-Einstellungen direkt in Cinnamon.",
        sub_gui: "lmde-pi-settings integriert sich nahtlos als offizielle Kachel unter Systemeinstellungen → Hardware — gebaut mit nativem GTK3 + XApp (Mint-Y Hell & Dunkel), ohne Root-GUI und komplett universell für jedes Pi-5-System.",
        gui_f1_t: "Live-Telemetrie (0 % Idle-Last)", gui_f1_d: "SoC-, RP1- & NVMe-Temp, PWM-RPM, 3A/5A-Netzteil-Status, Throttled-Ampel & Systembericht-Export.",
        gui_f2_t: "Energie, Lüfter & Undervolt/OC", gui_f2_d: "Passwortfreie UPower-D-Bus-Profile, Pi-5-Lüfterkurven (Live-Test per sysfs) & 3A-geschütztes Takt-Tuning.",
        gui_f3_t: "Standby, PCIe Gen 3 & ZRAM", gui_f3_d: "Universelle rpi-suspend-Optionen (inkl. SD-Rootfs-Schutz), PCIe Gen 3 (8 GT/s) & ZRAM Dual-Sync.",
        gui_f4_t: "EEPROM & RPi Beta-Repo", gui_f4_d: "Boot-Reihenfolge (NVMe/SD/USB), POWER_OFF_ON_HALT, GPIO-Busse, LEDs & 1-Klick-Beta-Kanal für Kernel/Mesa.",
        tryboot_card_t: "Unbrickbar durch Pi-5 tryboot", tryboot_card_s: "60-Sekunden-Bestätigung + Auto-Rollback",
        tryboot_card_d: "Riskante Boot-Änderungen (Undervolt, Overclock, PCIe Gen 3, 5A-USB-Override) werden niemals direkt in config.txt geschrieben, sondern über /boot/firmware/tryboot.txt getestet. Hängt der Pi oder wird der Dialog nicht binnen 60 s bestätigt, startet er beim nächsten Boot automatisch zurück in deine bewährte config.txt.",
        lang_strip_lbl: "Nativ übersetzt in 8 vorinstallierten Sprachen:",
        eyebrow_inst: "Schnellstart", h2_inst: "Drei saubere Wege auf deinen Raspberry Pi 5",
        itab_1: "1. Btrfs-Image flashen", itab_2: "2. Pi OS 64-Bit umstellen", itab_3: "3. Nur APT-Repo einbinden", badge_rec: "Empfohlen", btn_copy: "Kopieren", copied: "Kopiert!",
        eyebrow_pkg: "Live APT-Repository · Suite gigi / main", h2_pkg: "Interaktiver Paket-Katalog",
        p_all: "Alle", p_flag: "Flagship Pi 5", p_tuned: "Cortex-A76 v6", p_mint: "Mint ARM64", p_tool: "Hardware-Tools",
        th_pkg: "Paket", th_prof: "Compiler-Profil", th_ver: "Version", th_size: "Größe", th_dl: "Download",
        search_ph: "Pakete durchsuchen (z. B. firefox, mesa, lmde-pi5, ffmpeg)… Taste / zum Fokussieren",
        h2_faq: "Häufige technische Fragen",
        faq1_q: "Läuft LMDE 7 ARM64 auch auf Raspberry Pi 4, Pi 400 oder Pi 3?",
        faq1_a: "Nein. Alle Pakete sind gezielt für den BCM2712 Cortex-A76 (-mcpu=cortex-a76+crypto, ARMv8.2-A + FP16 + DotProd) kompiliert. Ältere ARMv8.0-A-Boards wie der Pi 4 (Cortex-A72) besitzen diese Instruktionen nicht und stürzen mit Illegal Instruction (SIGILL) ab. setup-pi-lmde.sh prüft das Hardware-Modell vorab automatisch.",
        faq2_q: "Verzögert dieses Repo offizielle Debian-Sicherheitsupdates?",
        faq2_a: "Nein — null Verzögerung. Durch mintUpdate-kompatibles Equal-700-Pinning und +c0pi5-Versionierung (+b* < +c0pi5 < +deb13u*) gewinnt jedes offizielle trixie-security-Update sofort via apt oder mintupdate. Alle 38 Krypto-/TLS-/SSH-/SUID-Pakete bleiben ohnehin 100 % unangetastet auf Debian Stock, und ein täglicher CI-Watch (03:15 UTC) baut geänderte Pakete automatisch nach.",
        faq3_q: "Nutzt LMDE 7 ARM64 X11 oder Wayland?",
        faq3_a: "Standardmäßig startet Cinnamon unter X11 (vc4 KMS modesetting) für volle Kompatibilität mit allen Applets, Screen-Recording, GParted, Synaptic und MintSources. Cinnamon Wayland ist vorinstalliert und lässt sich direkt im Anmeldebildschirm (Slick Greeter) auswählen.",
        faq4_q: "Wie sicher sind der eigene Pi-5-Kernel und BOLT-22 Mesa?",
        faq4_a: "Beide bauen direkt auf den offiziellen archive.raspberrypi.com (+rpt)-Quellen ohne unsichere Flags (-ffast-math kommt nie zum Einsatz). Der eigene Kernel startet isoliert aus os_prefix=lmde-pi5/, während der Stock-RPi-Kernel für sofortigen Rückfall per lmde-kernel-ctl oder tryboot unangetastet bleibt — und dank Equal-700 +c0pi5 gewinnen neuere offizielle +rpt-Updates automatisch, bis unsere wöchentliche CI sie nachbaut.",
        faq5_q: "Wie aktualisiere ich eine ältere LMDE-ARM64-Installation (+pi5 / +pi5r2)?",
        faq5_a: "Einfach normal per mintupdate oder sudo apt update && sudo apt full-upgrade. Das neue lmde-pi-default-settings (≥ 1.0.7) richtet automatisch Equal-700-Pinning, Pi-5-Tuning sowie den Firefox-X11-Canvas2D-Fix (+97 % MotionMark) ein — ohne deine persönlichen Einstellungen zu überschreiben.",
        footer_disc: "LMDE 7 ARM64 — Unabhängiges Community-Projekt von GamingTux (nicht affiliiert mit Linux Mint oder Raspberry Pi Ltd.)."
      }}
    }};

    function escHtml(s) {{
      return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
    }}
    function fmtPct(v) {{
      const num = Number(v);
      const sign = num >= 0 ? '+' : '−';
      const absS = Math.abs(num).toFixed(1);
      return state.lang === 'de' ? `${{sign}}${{absS.replace('.', ',')}} %` : `${{sign}}${{absS}}%`;
    }}
    function fmtBytes(b) {{
      const units = ['B','KB','MB','GB']; let v = Number(b) || 0, u = 0;
      while (v >= 1024 && u < 3) {{ v /= 1024; u++; }}
      const s = u === 0 ? String(Math.round(v)) : v.toFixed(1).replace('.', state.lang === 'de' ? ',' : '.');
      return `${{s}} ${{units[u]}}`;
    }}

    function syncThemeIcon() {{
      const isLight = document.documentElement.dataset.theme === 'light';
      document.getElementById('icoMoon').classList.toggle('hidden', isLight);
      document.getElementById('icoSun').classList.toggle('hidden', !isLight);
    }}
    window.toggleTheme = function() {{
      const next = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
      document.documentElement.dataset.theme = next;
      try {{ localStorage.setItem('lmde_theme', next); }} catch (e) {{}}
      const m = document.querySelector('meta[name="theme-color"]');
      if (m) m.content = next === 'light' ? '#f6f8f5' : '#111412';
      syncThemeIcon();
    }};

    const SHOTS = [
      {{ src: 'assets/screenshot.jpg', capKey: 'shot_cap_1' }},
      {{ src: 'assets/screenshot-settings.jpg', capKey: 'shot_cap_2' }},
      {{ src: 'assets/screenshot-apps.jpg', capKey: 'shot_cap_3' }}
    ];
    state.shotIdx = 0;

    function renderShot() {{
      const img = document.getElementById('shotImg');
      const cap = document.getElementById('shotCaption');
      const lbImg = document.getElementById('lightboxImg');
      const cur = SHOTS[state.shotIdx] || SHOTS[0];
      if (img) {{
        img.loading = state.shotIdx === 0 ? 'eager' : 'lazy';
        img.src = cur.src;
      }}
      if (lbImg) lbImg.src = cur.src;
      if (cap && I18N[state.lang] && I18N[state.lang][cur.capKey]) {{
        cap.textContent = I18N[state.lang][cur.capKey];
      }}
      document.querySelectorAll('[data-shot]').forEach(b => b.dataset.active = Number(b.dataset.shot) === state.shotIdx ? 'true' : 'false');
    }}
    window.setShot = function(idx) {{
      state.shotIdx = ((idx % SHOTS.length) + SHOTS.length) % SHOTS.length;
      renderShot();
    }};
    window.stepShot = function(delta) {{ window.setShot(state.shotIdx + delta); }};
    window.openLightbox = function() {{ renderShot(); const lb = document.getElementById('lightbox'); if (lb) lb.classList.add('open'); }};
    window.closeLightbox = function() {{ const lb = document.getElementById('lightbox'); if (lb) lb.classList.remove('open'); }};

    function getInstallSnippets() {{
      const img = state.imgFilename;
      return {{
        image: {{
          label: 'bash — Option 1: Flash Ready Btrfs Image (.img.xz)',
          raw: `# 1. Download latest image & verify SHA-256 checksum\\ncurl -fLO https://github.com/{REPO_SLUG}/releases/latest/download/SHA256SUMS.txt\\nsha256sum -c --ignore-missing SHA256SUMS.txt\\n\\n# 2. Flash with Raspberry Pi Imager (Use custom) or directly via dd:\\nxzcat ${{img}} | sudo dd of=/dev/sdX bs=4M status=progress conv=fsync`,
          html: `<span class="term-cm"># 1. Download latest image &amp; verify SHA-256 checksum</span>\\ncurl <span class="term-flg">-fLO</span> <span class="term-str">https://github.com/{REPO_SLUG}/releases/latest/download/SHA256SUMS.txt</span>\\nsha256sum <span class="term-flg">-c --ignore-missing</span> SHA256SUMS.txt\\n\\n<span class="term-cm"># 2. Flash with Raspberry Pi Imager (Use custom) or directly via dd:</span>\\nxzcat ${{escHtml(img)}} | sudo dd <span class="term-flg">of=/dev/sdX bs=4M status=progress conv=fsync</span>`
        }},
        script: {{
          label: 'bash — Option 2: Convert Raspberry Pi OS 64-bit (Trixie) to LMDE 7',
          raw: `# Run on Raspberry Pi OS Lite (64-bit, Debian 13 Trixie) on Pi 5 / CM5 / Pi 500:\\ncurl -fsSL https://raw.githubusercontent.com/{REPO_SLUG}/main/setup-pi-lmde.sh -o setup-pi-lmde.sh\\nchmod +x setup-pi-lmde.sh\\nsudo ./setup-pi-lmde.sh`,
          html: `<span class="term-cm"># Run on Raspberry Pi OS Lite (64-bit, Debian 13 Trixie) on Pi 5 / CM5 / Pi 500:</span>\\ncurl <span class="term-flg">-fsSL</span> <span class="term-str">https://raw.githubusercontent.com/{REPO_SLUG}/main/setup-pi-lmde.sh</span> <span class="term-flg">-o</span> setup-pi-lmde.sh\\nchmod <span class="term-flg">+x</span> setup-pi-lmde.sh\\nsudo ./setup-pi-lmde.sh`
        }},
        apt: {{
          label: 'bash — Option 3: Add GPG-Signed APT Repository Only (+c0pi5 Security-Safe)',
          raw: `# 1. Install GPG signing key\\nsudo mkdir -p /usr/share/keyrings\\nsudo curl -fsSL {SITE_URL}/lmde-arm64.gpg -o /usr/share/keyrings/lmde-arm64.gpg\\n\\n# 2. Add lmde-arm64 repository (Suite: gigi, Component: main)\\necho "deb [arch=arm64 signed-by=/usr/share/keyrings/lmde-arm64.gpg] {SITE_URL} gigi main" | sudo tee /etc/apt/sources.list.d/lmde-arm64.list\\n\\n# 3. Update & install Pi 5 hardware settings + Equal-700 tuning\\nsudo apt update && sudo apt install lmde-pi-settings lmde-pi-default-settings`,
          html: `<span class="term-cm"># 1. Install GPG signing key</span>\\nsudo mkdir <span class="term-flg">-p</span> /usr/share/keyrings\\nsudo curl <span class="term-flg">-fsSL</span> <span class="term-str">{SITE_URL}/lmde-arm64.gpg</span> <span class="term-flg">-o</span> /usr/share/keyrings/lmde-arm64.gpg\\n\\n<span class="term-cm"># 2. Add lmde-arm64 repository (Suite: gigi, Component: main)</span>\\necho <span class="term-str">"deb [arch=arm64 signed-by=/usr/share/keyrings/lmde-arm64.gpg] {SITE_URL} gigi main"</span> | sudo tee /etc/apt/sources.list.d/lmde-arm64.list\\n\\n<span class="term-cm"># 3. Update &amp; install Pi 5 hardware settings + Equal-700 tuning</span>\\nsudo apt update &amp;&amp; sudo apt install lmde-pi-settings lmde-pi-default-settings`
        }}
      }};
    }}

    window.setInstallTab = function(tab) {{
      state.installTab = tab;
      document.querySelectorAll('[data-itab]').forEach(b => b.dataset.active = b.dataset.itab === tab ? 'true' : 'false');
      const sn = getInstallSnippets()[tab];
      document.getElementById('termLabel').textContent = sn.label;
      document.getElementById('termCode').innerHTML = sn.html;
    }};

    window.copyInstallCmd = function() {{
      const raw = getInstallSnippets()[state.installTab].raw;
      if (navigator.clipboard && navigator.clipboard.writeText) {{
        navigator.clipboard.writeText(raw).catch(() => {{}});
      }} else {{
        const ta = document.createElement('textarea');
        ta.value = raw; ta.style.position = 'fixed'; ta.style.opacity = '0';
        document.body.appendChild(ta); ta.select();
        try {{ document.execCommand('copy'); }} catch (e) {{}}
        document.body.removeChild(ta);
      }}
      const el = document.getElementById('copyBtnText');
      el.textContent = I18N[state.lang].copied;
      setTimeout(() => {{ el.textContent = I18N[state.lang].btn_copy; }}, 1800);
    }};

    function renderReleaseUI() {{
      const rel = state.release;
      if (!rel) return;
      const tagEl = document.getElementById('relTag');
      const metaEl = document.getElementById('relMeta');
      const dlBtn = document.getElementById('ctaDownload');
      const dlTxt = document.getElementById('ctaDownloadText');
      const shaEl = document.getElementById('relSha');
      const notesEl = document.getElementById('relNotes');

      tagEl.textContent = `Release: ${{rel.tag}}`;
      let dateStr = '';
      try {{
        if (rel.publishedAt) dateStr = new Intl.DateTimeFormat(state.lang === 'de' ? 'de-DE' : 'en-US', {{ dateStyle: 'medium' }}).format(new Date(rel.publishedAt));
      }} catch (e) {{}}
      if (rel.img && rel.img.url && rel.img.url.startsWith('https://github.com/')) {{
        dlBtn.href = rel.img.url;
        const sz = fmtBytes(rel.img.size);
        dlTxt.textContent = state.lang === 'de' ? `Pi-5-Image herunterladen (${{sz}})` : `Download Pi 5 Image (${{sz}})`;
        metaEl.textContent = dateStr ? `${{rel.img.name}} · ${{dateStr}}` : rel.img.name;
        state.imgFilename = rel.img.name;
        setInstallTab(state.installTab);
      }} else if (dateStr) {{
        metaEl.textContent = `Btrfs Image (.img.xz) · ${{dateStr}}`;
      }}
      if (rel.shaUrl && rel.shaUrl.startsWith('https://github.com/')) shaEl.href = rel.shaUrl;
      if (rel.htmlUrl && rel.htmlUrl.startsWith('https://github.com/')) notesEl.href = rel.htmlUrl;
    }}

    function hydrateRelease() {{
      const KEY = 'lmde_release_cache_v1';
      try {{
        const cached = JSON.parse(sessionStorage.getItem(KEY) || 'null');
        if (cached && (Date.now() - cached.ts) < 900000) {{
          state.release = cached;
          renderReleaseUI();
          return;
        }}
      }} catch (e) {{}}
      const ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
      const timer = ctrl ? setTimeout(() => ctrl.abort(), 4500) : null;
      fetch('https://api.github.com/repos/{REPO_SLUG}/releases/latest', {{
        headers: {{ Accept: 'application/vnd.github+json' }},
        signal: ctrl ? ctrl.signal : undefined
      }})
        .then(r => r.ok ? r.json() : null)
        .then(rel => {{
          if (timer) clearTimeout(timer);
          if (!rel || !rel.tag_name) return;
          const assets = Array.isArray(rel.assets) ? rel.assets : [];
          const imgA = assets.find(a => /\\.img\\.xz$/i.test(a.name)) || assets.find(a => /\\.(img|xz|zip)$/i.test(a.name));
          const shaA = assets.find(a => a.name === 'SHA256SUMS.txt');
          const norm = {{
            ts: Date.now(),
            tag: rel.tag_name,
            publishedAt: rel.published_at || '',
            htmlUrl: rel.html_url || '',
            img: imgA ? {{ name: imgA.name, url: imgA.browser_download_url, size: imgA.size }} : null,
            shaUrl: shaA ? shaA.browser_download_url : ''
          }};
          try {{ sessionStorage.setItem(KEY, JSON.stringify(norm)); }} catch (e) {{}}
          state.release = norm;
          renderReleaseUI();
        }})
        .catch(() => {{ if (timer) clearTimeout(timer); }});
    }}

    window.jumpToPkg = function(src) {{
      state.pkgCat = 'all';
      document.querySelectorAll('[data-pcat]').forEach(b => b.dataset.active = b.dataset.pcat === 'all' ? 'true' : 'false');
      const inp = document.getElementById('pkgSearch');
      inp.value = src;
      renderPackages(true);
      document.getElementById('packages').scrollIntoView({{ behavior: 'smooth' }});
    }};

    window.renderBenchmarks = function() {{
      const items = BENCH;
      const scaleMax = 35;
      document.getElementById('benchKpi').innerHTML =
        `<span>${{state.lang === 'de' ? 'Auswahl' : 'Highlights'}}: <strong>Top ${{items.length}}</strong> (${{state.lang === 'de' ? 'aus' : 'from'}} ${{DATA.meta.winners}} ${{state.lang === 'de' ? 'verifizierten Paketen' : 'verified winners'}})</span>` +
        `<span>Median: <strong style="color:var(--mint-text)">${{fmtPct(DATA.meta.medianGain)}}</strong></span>` +
        `<span>${{state.lang === 'de' ? 'Schnitt' : 'Mean'}}: <strong>${{fmtPct(DATA.meta.meanGain)}}</strong></span>`;

      document.getElementById('benchScaleLbl').textContent = state.lang === 'de'
        ? 'Die bekanntesten System-Highlights (vs. Debian 13 Stock · Klick → APT-Katalog)'
        : 'Top Everyday System Highlights (vs. Debian 13 Stock · Click → APT Catalog)';

      document.getElementById('benchRows').innerHTML = items.map(item => {{
        const pctW = Math.min(100, (item.gain / scaleMax) * 100).toFixed(1);
        const barCol = item.comp === 'clang' ? 'var(--b-clg-fg)' : item.comp === 'rust' ? 'var(--b-opt-fg)' : 'var(--mint-fill)';
        const firstCls = item.comp === 'clang' ? 'pill-clang' : item.comp === 'rust' ? 'pill-opt' : 'pill-gcc';
        const pills = item.badges.map((bg, idx) => `<span class="pill ${{idx === 0 ? firstCls : 'pill-opt'}}">${{escHtml(bg)}}</span>`).join('');
        const desc = state.lang === 'de' ? item.desc_de : item.desc_en;
        return `<div class="bench-row" onclick="jumpToPkg('${{escHtml(item.pkg)}}')">
          <div style="min-width:0"><div class="bench-name mono">${{escHtml(item.pkg)}}</div><div class="bench-desc">${{escHtml(desc)}}</div></div>
          <div class="bar-track"><div class="bar-fill" style="width:${{pctW}}%;background:${{barCol}}"></div></div>
          <div class="bench-badges badge-row" style="margin-top:0">${{pills}}</div>
          <div class="bench-gain mono">${{fmtPct(item.gain)}}</div>
        </div>`;
      }}).join('');
    }};

    window.setPkgCat = function(cat) {{
      state.pkgCat = cat;
      document.querySelectorAll('[data-pcat]').forEach(b => b.dataset.active = b.dataset.pcat === cat ? 'true' : 'false');
      renderPackages(true);
    }};
    window.onSearchInput = function() {{
      if (state.rafId) cancelAnimationFrame(state.rafId);
      state.rafId = requestAnimationFrame(() => renderPackages(true));
    }};
    window.showMorePkgs = function() {{ state.pkgLimit += 40; renderPackages(false); }};
    window.showAllPkgs = function() {{ state.pkgLimit = PKGS.length; renderPackages(false); }};

    window.renderPackages = function(resetLimit) {{
      const dict = I18N[state.lang];
      const q = (document.getElementById('pkgSearch').value || '').toLowerCase().trim();
      if (resetLimit) state.pkgLimit = q ? 100 : 40;

      const c = DATA.meta.counts;
      document.getElementById('pTabAll').textContent = `${{dict.p_all}} (${{c.all}})`;
      document.getElementById('pTabFlag').textContent = `${{dict.p_flag}} (${{c.flagship || 0}})`;
      document.getElementById('pTabTuned').textContent = `${{dict.p_tuned}} (${{c.tuned}})`;
      document.getElementById('pTabMint').textContent = `${{dict.p_mint}} (${{c.mint}})`;
      document.getElementById('pTabTool').textContent = `${{dict.p_tool}} (${{c.tool}})`;

      let list = PKGS.filter(p => (state.pkgCat === 'all' || p.cat === state.pkgCat) && (!q || p.search.includes(q)));
      const sort = document.getElementById('pkgSort').value;
      list = [...list].sort((a, b) => {{
        if (sort === 'name_desc') return b.name.localeCompare(a.name);
        if (sort === 'size') return b.size - a.size;
        if (sort === 'speedup') return (b.gain ?? -1) - (a.gain ?? -1) || a.name.localeCompare(b.name);
        return a.name.localeCompare(b.name);
      }});

      const shown = list.slice(0, state.pkgLimit);
      document.getElementById('pkgCountLbl').textContent = state.lang === 'de'
        ? `Zeige ${{shown.length}} von ${{list.length}} Paketen (Gesamt: ${{DATA.meta.totalPkgs}} · ${{DATA.meta.totalSize}})`
        : `Showing ${{shown.length}} of ${{list.length}} packages (Total: ${{DATA.meta.totalPkgs}} · ${{DATA.meta.totalSize}})`;

      document.getElementById('pkgTbody').innerHTML = shown.map(p => {{
        const prof = DATA.profiles[p.pkey] || {{ comp: 'gcc', pill: 'GCC 14' }};
        const pCls = prof.comp === 'clang' ? 'pill-clang' : prof.comp === 'gcc' ? 'pill-gcc' : prof.comp === 'rust' ? 'pill-opt' : prof.comp === 'mint' ? 'pill-mint' : 'pill-hw';
        const gainHtml = p.gain !== null ? ` <span class="pill pill-opt">${{fmtPct(p.gain)}}</span>` : '';
        return `<tr>
          <td class="col-name"><div class="pkg-title mono">${{escHtml(p.name)}}</div>${{p.desc ? `<div class="pkg-desc">${{escHtml(p.desc)}}</div>` : ''}}</td>
          <td><span class="pill ${{pCls}}">${{escHtml(prof.pill)}}</span>${{gainHtml}}</td>
          <td class="mono" style="font-size:12px;color:var(--text-sec)">${{escHtml(p.ver)}}</td>
          <td class="mono" style="font-size:12px;color:var(--text-muted);white-space:nowrap">${{fmtBytes(p.size)}}</td>
          <td class="col-dl" style="text-align:right"><a class="dl-btn" href="${{escHtml(p.fn)}}" download>.deb</a></td>
        </tr>`;
      }}).join('');

      const rem = list.length - shown.length;
      const pager = document.getElementById('pkgPager');
      if (rem > 0) {{
        pager.classList.remove('hidden');
        document.getElementById('btnPkgMore').textContent = state.lang === 'de' ? `40 weitere anzeigen (${{rem}} übrig)` : `Show 40 more (${{rem}} remaining)`;
        document.getElementById('btnPkgAll').textContent = state.lang === 'de' ? `Alle ${{list.length}} anzeigen` : `Show all ${{list.length}}`;
      }} else {{
        pager.classList.add('hidden');
      }}
    }};

    window.setLang = function(lang) {{
      state.lang = (lang === 'de') ? 'de' : 'en';
      document.documentElement.lang = state.lang;
      try {{ localStorage.setItem('lmde_lang', state.lang); }} catch (e) {{}}
      document.getElementById('langDe').dataset.active = state.lang === 'de' ? 'true' : 'false';
      document.getElementById('langEn').dataset.active = state.lang === 'en' ? 'true' : 'false';
      const dict = I18N[state.lang];
      document.querySelectorAll('[data-i18n]').forEach(el => {{
        const k = el.getAttribute('data-i18n');
        if (dict[k]) el.textContent = dict[k];
      }});
      document.getElementById('pkgSearch').placeholder = dict.search_ph;
      renderReleaseUI();
      renderShot();
      renderBenchmarks();
      renderPackages(false);
    }};

    document.addEventListener('keydown', e => {{
      const inp = document.getElementById('pkgSearch');
      const tag = (document.activeElement && document.activeElement.tagName) || '';
      const lb = document.getElementById('lightbox');
      const lbOpen = lb && lb.classList.contains('open');
      if (lbOpen && e.key === 'ArrowLeft') {{ e.preventDefault(); stepShot(-1); return; }}
      if (lbOpen && e.key === 'ArrowRight') {{ e.preventDefault(); stepShot(1); return; }}
      if (e.key === '/' && tag !== 'INPUT' && tag !== 'TEXTAREA' && tag !== 'SELECT') {{
        e.preventDefault(); inp.focus();
      }} else if (e.key === 'Escape') {{
        closeLightbox();
        if (document.activeElement === inp) {{ inp.value = ''; inp.blur(); renderPackages(true); }}
      }}
    }});

    // Initial boot: resolve language (?lang -> localStorage -> navigator.language)
    let initLang = 'en';
    try {{
      const qs = new URLSearchParams(location.search).get('lang');
      const stored = localStorage.getItem('lmde_lang');
      if (qs === 'de' || qs === 'en') initLang = qs;
      else if (stored === 'de' || stored === 'en') initLang = stored;
      else if ((navigator.language || '').toLowerCase().startsWith('de')) initLang = 'de';
    }} catch (e) {{}}

    syncThemeIcon();
    setInstallTab('image');
    setLang(initLang);
    hydrateRelease();
  }})();
  </script>
</body>
</html>
"""

    tmp_file = repo_path / "index.html.tmp"
    out_file = repo_path / "index.html"
    tmp_file.write_text(html_doc, encoding="utf-8", newline="\n")
    os.replace(tmp_file, out_file)

    print(
        f"Generated {out_file} ({out_file.stat().st_size / 1024:.1f} KB) — "
        f"{total_pkgs} binary packages ({total_sources} sources, {total_size}), "
        f"{len(benchmarks_json)} v6 benchmarks, {unmapped} unmapped, "
        f"screenshot={'yes' if has_shot else 'no'} ({shot_w}x{shot_h})"
    )


if __name__ == "__main__":
    target_repo = sys.argv[1] if len(sys.argv) > 1 else "./repo"
    generate_html(target_repo)
