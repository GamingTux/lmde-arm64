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

# Deterministic benchmark category mapping for v6 winners
BENCH_MEDIA = {
    "pocketsphinx", "sphinxbase", "aom", "libsoxr", "ffmpeg", "flac", "lame",
    "libvpx", "chromaprint", "wavpack", "opus", "clutter-gst-3.0",
    "gst-plugins-bad1.0", "gst-plugins-good1.0", "gst-plugins-base1.0",
    "gst-plugins-ugly1.0", "gst-libav1.0", "rust-rav1e", "svt-av1", "dav1d",
    "x264", "x265", "mpg123", "libvorbis", "speex", "speexdsp", "libsndfile",
    "rubberband", "libsamplerate", "webrtc-audio-processing", "mkvtoolnix",
    "mpv", "openh264", "twolame", "orc", "spandsp",
    "a52dec", "libdca", "libgav1", "liblc3", "libogg", "librist", "libtheora", "mjpegtools",
}
BENCH_GRAPHICS = {
    "qpdf", "babl", "gegl", "libjpeg-turbo", "glslang", "libwebp", "pixman",
    "jpeg-xl", "spirv-tools", "vulkan-loader", "freetype", "exempi",
    "jbigkit", "jbig2dec", "harfbuzz", "lcms2", "xauth", "libpng1.6",
    "gtk4", "gtk+3.0", "pango1.0", "gdk-pixbuf", "fontconfig", "cairo",
    "poppler", "tiff", "openjpeg2", "libimagequant", "imagemagick", "gimp",
    "librsvg", "libplacebo", "wayland", "wlroots", "libdrm", "shaderc",
    "libepoxy", "libass", "libva", "zbar",
}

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


def classify_benchmark_cat(pkg, section=""):
    if pkg in BENCH_MEDIA:
        return "media"
    if pkg in BENCH_GRAPHICS:
        return "graphics"
    sec = (section or "").lower().split("/")[-1]
    if sec in ("video", "sound"):
        return "media"
    if sec in ("graphics", "fonts", "x11"):
        return "graphics"
    return "system"


def stage_static_assets(repo_dir):
    repo_path = Path(repo_dir)
    # 1. Favicon
    (repo_path / "favicon.svg").write_text(FAVICON_SVG, encoding="utf-8", newline="\n")

    # 2. Desktop screenshot
    src_shot = ROOT_DIR / "assets" / "screenshot.jpg"
    shot_w, shot_h = 1024, 576
    has_shot = False
    if src_shot.is_file():
        dst_dir = repo_path / "assets"
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst_shot = dst_dir / "screenshot.jpg"
        if (not dst_shot.exists()) or dst_shot.stat().st_size != src_shot.stat().st_size:
            shutil.copy2(src_shot, dst_shot)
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
    cat_counts = {"all": 0, "tuned": 0, "mint": 0, "tool": 0}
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
            profile_table.setdefault(pkey, {"comp": "hw", "pill": "LMDE Tool"})
            gain = None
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

    # Build full interactive v6 benchmark array from package-profiles.conf (keep_faster + strong stock_a76 gains >= +2.0%)
    benchmarks_json = []
    clang_winners = 0
    gcc_winners = 0
    rust_winners = 0
    stock_a76_count = sum(1 for prof in profiles.values() if prof["rec"] == "keep_stock_a76")
    for pkg, prof in profiles.items():
        if prof["gain"] is None:
            continue
        is_strong_a76 = (prof["rec"] == "keep_stock_a76" and prof["gain"] >= 2.0)
        if prof["rec"] != "keep_faster" and not is_strong_a76:
            continue
        extras_set = _parse_extra_set(prof.get("extra", ""))
        if prof["comp"] == "clang":
            b_comp = "clang"
            clang_winners += 1
        elif prof["comp"] == "stock" and "rustfat" in extras_set:
            b_comp = "rust"
            rust_winners += 1
        else:
            b_comp = "gcc" if prof["comp"] == "gcc" else "stock_a76"
            gcc_winners += 1
        benchmarks_json.append({
            "pkg": pkg,
            "cat": classify_benchmark_cat(pkg, src_sections.get(pkg, "")),
            "gain": prof["gain"],
            "comp": b_comp,
            "badges": build_benchmark_badges(prof),
            "method": prof["method"],
            "desc": src_synopses.get(pkg, ""),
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
            "winners": len(benchmarks_json),
            "stockA76Count": stock_a76_count,
            "mintSources": mint_sources,
            "toolSources": tool_sources,
            "clangWinners": clang_winners,
            "gccWinners": gcc_winners,
            "rustWinners": rust_winners,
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
  <meta name="description" content="Linux Mint Debian Edition 7 (LMDE 7 Gigi / Cinnamon 6.6) natively built for Raspberry Pi 5, CM5 &amp; Pi 500 (BCM2712 Cortex-A76) — {len(benchmarks_json)} benchmark-proven packages, official +rpt kernel &amp; Mesa, adaptive Btrfs, native lmde-pi-settings GUI, and zero-delay Debian security updates.">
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
    h1 {{ font-size: clamp(2.05rem, 4.3vw, 3.2rem); font-weight: 760; line-height: 1.12; letter-spacing: -.028em; max-width: 24ch; margin: 0 auto; }}
    h1 .accent {{ color: var(--mint-text); }}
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
      padding: 8px; border-radius: 14px; background: linear-gradient(180deg, var(--elevated), var(--surface));
      border: 1px solid var(--border-strong); box-shadow: var(--shadow-desk), inset 0 1px 0 rgba(255,255,255,.08);
      cursor: zoom-in;
    }}
    .showcase-frame img {{ display: block; width: 100%; height: auto; border-radius: 8px; border: 1px solid rgba(0,0,0,.35); }}
    .shot-caption {{ margin-top: 10px; font-size: 12px; color: var(--text-muted); }}

    /* Cards & Grids */
    .card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; box-shadow: var(--shadow-card); }}
    .grid-4 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr)); gap: 12px; }}
    .grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 360px), 1fr)); gap: 16px; }}
    .card-pad {{ padding: 18px 20px; }}
    .card-hdr {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px; flex-wrap: wrap; }}
    .card-err {{ background: var(--err-bg); border-color: var(--err-bd); color: var(--err-fg); }}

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
          <span>LMDE 7 "Gigi" · Debian 13 Trixie · {total_sources} Source / {total_pkgs} .deb ({total_size}) · {now_utc}</span>
        </div>

        <h1>
          <span data-i18n="hero_h1_a">Linux Mint Cinnamon,</span>
          <span class="accent" data-i18n="hero_h1_b">natively built for Raspberry Pi 5.</span>
        </h1>

        <p class="lead" data-i18n="hero_sub">
          Authentic LMDE 7 on Raspberry Pi 5, CM5 &amp; Pi 500. Official Raspberry Pi OS kernel &amp; Mesa VideoCore VII, {len(benchmarks_json)} benchmark-proven Cortex-A76 optimizations, adaptive Btrfs, and native hardware controls — with zero-delay Debian security updates.
        </p>

        <div class="cta-row">
          <a id="ctaDownload" href="https://github.com/{REPO_SLUG}/releases/latest" target="_blank" rel="noopener" class="btn btn-primary">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
            <span id="ctaDownloadText" data-i18n="cta_download">Download Pi 5 Image (.img.xz)</span>
          </a>
          <a href="#packages" class="btn btn-secondary">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/></svg>
            <span data-i18n="cta_catalog">Browse APT Catalog</span> ({total_pkgs})
          </a>
        </div>

        <div class="rel-strip mono">
          <span id="relTag">GitHub Releases</span>
          <span>·</span>
          <span id="relMeta">Btrfs Image (.img.xz)</span>
          <span>·</span>
          <a id="relSha" href="https://github.com/{REPO_SLUG}/releases/latest/download/SHA256SUMS.txt" target="_blank" rel="noopener">SHA256SUMS.txt</a>
          <span>·</span>
          <a id="relNotes" href="https://github.com/{REPO_SLUG}/releases/latest" target="_blank" rel="noopener" data-i18n="rel_notes">Release Notes</a>
          <span>·</span>
          <a href="lmde-arm64.gpg" download>GPG Key</a>
        </div>

        {f'''<div class="showcase-wrap">
          <div class="showcase-frame" onclick="openLightbox()" title="Click to enlarge">
            <img src="assets/screenshot.jpg" width="{shot_w}" height="{shot_h}" decoding="async" fetchpriority="high" alt="LMDE 7 Cinnamon 6.6 desktop running natively on Raspberry Pi 5">
          </div>
          <p class="shot-caption mono" data-i18n="shot_caption">Live capture on Raspberry Pi 5 (Rev 1.1) · Cinnamon 6.6.9 · Mint-Y Dark · Kernel 6.18+rpt-rpi-2712 · Btrfs zstd (Click to zoom)</p>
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

    <!-- 3. Architecture Pillars -->
    <section id="highlights" class="band">
      <div class="wrap">
        <div class="eyebrow" data-i18n="eyebrow_arch">Architecture &amp; Engineering Principles</div>
        <h2 data-i18n="h2_arch">Not a blind distro fork — only the empirically proven delta.</h2>
        <p class="sub" data-i18n="sub_arch">Over 720 packages remain untouched on official Debian 13 &amp; Raspberry Pi OS Stock. Only {len(benchmarks_json)} proven speedup winners, {mint_sources} Mint ARM64 builds, and {tool_sources} Pi 5 hardware tools ship in this repository.</p>

        <div class="grid-2" style="margin-top:24px">
          <div class="card card-pad">
            <div class="card-hdr"><h3 data-i18n="pil1_t">Security-First Versioning (+c0pi5)</h3><span class="pill pill-mint">Equal-700 Pinning</span></div>
            <p style="font-size:.9rem;color:var(--text-sec)" data-i18n="pil1_d">Beats every Debian binNMU (+b*) while yielding immediately to every official trixie-security update (+deb13u*). A daily 03:15 UTC CI watch automatically rebuilds changed packages.</p>
            <div class="mini-code mono">1.5.0-1 <span class="term-cm">&lt;</span> 1.5.0-1+b9 <span class="term-cm">&lt;</span> <span class="term-str">1.5.0-1+c0pi5</span> <span class="term-cm">&lt;</span> <span class="term-flg">1.5.0-1+deb13u1 (CVE!)</span></div>
          </div>

          <div class="card card-pad">
            <div class="card-hdr"><h3 data-i18n="pil2_t">Official +rpt Hardware Stack</h3><span class="pill pill-hw">archive.raspberrypi.com</span></div>
            <p style="font-size:.9rem;color:var(--text-sec)" data-i18n="pil2_d">Kernel (linux-image-rpi-2712, 16 KB pages), Mesa VideoCore VII (OpenGL 3.1 / Vulkan 1.3), firmware, PipeWire, glibc, and Widevine come untouched directly from archive.raspberrypi.com.</p>
            <div class="badge-row"><span class="pill pill-gcc">16 KB ELF Page Alignment</span><span class="pill pill-opt">X11 Default + Wayland Option</span></div>
          </div>

          <div class="card card-pad">
            <div class="card-hdr"><h3 data-i18n="pil3_t">Adaptive Btrfs, 8 GB ZRAM &amp; ~5 s Boot</h3><span class="pill pill-clang">Flash-Safe</span></div>
            <p style="font-size:.9rem;color:var(--text-sec)" data-i18n="pil3_d">First-boot auto-detects storage media: zstd:1 + discard=async on NVMe, zstd:3 on microSD/USB — paired with RAM /tmp, dynamic 8 GB zstd ZRAM, and earlyoom desktop protection.</p>
            <div class="badge-row"><span class="pill pill-mint">schedutil 0.5 ms</span><span class="pill pill-mint">MGLRU + TCP BBR</span><span class="pill pill-gcc">GICv2 IRQ Balancing</span></div>
          </div>

          <div class="card card-pad">
            <div class="card-hdr"><h3 data-i18n="pil4_t">4 Modular Pi 5 System Packages</h3><span class="pill pill-opt">Upgradable via apt</span></div>
            <p style="font-size:.9rem;color:var(--text-sec)" data-i18n="pil4_d">No unmaintainable rootfs hacks: hardware GUI (lmde-pi-settings), tuning (lmde-pi-default-settings), D-Bus power profiles (rpi-power-profiles), and instant-wake standby (rpi-suspend) upgrade cleanly via apt.</p>
            <div class="badge-row"><span class="pill pill-hw">lmde-pi-settings</span><span class="pill pill-hw">rpi-power-profiles</span><span class="pill pill-hw">rpi-suspend</span></div>
          </div>
        </div>
      </div>
    </section>

    <!-- 4. Interactive v6 Benchmark Explorer -->
    <section id="benchmarks" class="band band-alt">
      <div class="wrap">
        <div class="sec-head">
          <div>
            <div class="eyebrow" data-i18n="eyebrow_bench">Empirical Autotuning v6</div>
            <h2 data-i18n="h2_bench">Measured speedups — tailored per package</h2>
            <p class="sub" data-i18n="sub_bench">Every measurable package gets a tailored Cortex-A76 compiler test matrix under interleaved A/B shootouts, strict Split-PGO (Train ≠ Test), RELR, and BOLT-22 — only statistically significant winners get aggressive profiles; all others stay on zero-risk stock_a76.</p>
          </div>
          <div class="controls">
            <button class="filter-btn" data-bcat="all" data-active="true" onclick="setBenchCat('all')" id="bTabAll">All</button>
            <button class="filter-btn" data-bcat="media" data-active="false" onclick="setBenchCat('media')" id="bTabMedia">Media</button>
            <button class="filter-btn" data-bcat="graphics" data-active="false" onclick="setBenchCat('graphics')" id="bTabGfx">Graphics</button>
            <button class="filter-btn" data-bcat="system" data-active="false" onclick="setBenchCat('system')" id="bTabSys">System</button>
            <select id="benchSort" class="select-ctl" onchange="renderBenchmarks()" aria-label="Sort benchmarks">
              <option value="speedup">Speedup ↓</option>
              <option value="name">Name A–Z</option>
              <option value="pgo">PGO / CS-PGO</option>
            </select>
          </div>
        </div>

        <div class="card" style="overflow:hidden">
          <div class="bench-kpi mono">
            <div class="bench-kpi-nums" id="benchKpi"></div>
            <span style="color:var(--text-muted)" id="benchScaleLbl">Scale: 0% → 40%+ (vs. Debian 13 Stock)</span>
          </div>
          <div id="benchRows"></div>
          <div id="benchFoot" class="bench-foot hidden">
            <button id="btnBenchMore" class="filter-btn" onclick="toggleBenchAll()"></button>
          </div>
        </div>

        <div class="grid-2" style="margin-top:16px">
          <div class="card card-pad">
            <div style="display:flex;align-items:center;gap:8px;font-weight:650;font-size:.9rem;margin-bottom:6px">
              <span style="width:8px;height:8px;border-radius:50%;background:var(--warn-fg)"></span>
              <span data-i18n="drop_box_t">Deliberately left on Debian Stock (Honesty beats hype)</span>
            </div>
            <p style="font-size:12.5px;color:var(--text-sec)" data-i18n="drop_box_d">Aggressive flags (O3, LTO, PGO, BOLT) only ship when beating Debian Stock above the dynamic MAD noise floor; flat packages automatically fall back to zero-risk stock_a76 (upstream flags + Cortex-A76 + RELR). Additionally, 38 crypto/TLS/SUID packages and 19 Pi 5 hardware-core packages remain untouched Debian/RPi OS Stock.</p>
          </div>
          <div class="card card-pad">
            <div style="display:flex;align-items:center;gap:8px;font-weight:650;font-size:.9rem;margin-bottom:6px">
              <span style="width:8px;height:8px;border-radius:50%;background:var(--mint-fill)"></span>
              <span data-i18n="meth_box_t">Open Methodology &amp; Bare-Metal Pi 5 Verification</span>
            </div>
            <p style="font-size:12.5px;color:var(--text-sec)" data-i18n="meth_box_d">All PGO workloads enforce a strict Train ≠ Test split. Because initial sweeps run on ARM64 cloud runners (ubuntu-24.04-arm), the repo ships verify-pi5-bench.py so anyone can reproduce 5× interleaved A/B held-out tests directly on bare-metal BCM2712 Cortex-A76 hardware.</p>
          </div>
        </div>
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
          <div class="faq-body" data-i18n="faq3_a">Cinnamon X11 (vc4 KMS modesetting) is the default for full compatibility with Cinnamon applets, screen recording, Timeshift, GParted, and Synaptic. Cinnamon Wayland is pre-installed and selectable directly on the Slick Greeter login screen.</div>
        </details>
        <details class="faq">
          <summary><span data-i18n="faq4_q">Can I test newer Raspberry Pi OS beta kernels or Mesa drivers?</span><svg class="chev" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"/></svg></summary>
          <div class="faq-body" data-i18n="faq4_a">Yes! Open Raspberry Pi Settings (System Settings → Hardware → Interfaces &amp; Firmware) to toggle the official archive.raspberrypi.com beta repository via an isolated APT drop-in — zero conflict with +c0pi5 packages and clean rollback via apt full-upgrade.</div>
        </details>
        <details class="faq">
          <summary><span data-i18n="faq5_q">How do I upgrade an older LMDE ARM64 (+pi5 / +pi5r2) installation?</span><svg class="chev" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"/></svg></summary>
          <div class="faq-body" data-i18n="faq5_a">Simply update via mintupdate or sudo apt update &amp;&amp; sudo apt full-upgrade. lmde-pi-default-settings (≥ 1.0.4) automatically deploys mintUpdate-compatible Equal-700 pinning across LMDE-ARM64, Linux Mint, Raspberry Pi OS, and Debian Trixie without overwriting your settings.</div>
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

  {f'<div id="lightbox" class="lightbox" onclick="closeLightbox()"><img src="assets/screenshot.jpg" width="{shot_w}" height="{shot_h}" alt="LMDE 7 Cinnamon 6.6 desktop full view"></div>' if has_shot else ''}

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
        nav_arch: "Architecture", nav_bench: "Benchmarks", nav_settings: "Pi Settings", nav_install: "Install", nav_pkgs: "APT Catalog",
        hero_h1_a: "Linux Mint Cinnamon,", hero_h1_b: "natively built for Raspberry Pi 5.",
        hero_sub: `Authentic LMDE 7 on Raspberry Pi 5, CM5 & Pi 500. Official Raspberry Pi OS kernel & Mesa VideoCore VII, ${{DATA.meta.winners}} benchmark-proven Cortex-A76 optimizations, adaptive Btrfs, and native hardware controls — with zero-delay Debian security updates.`,
        cta_download: "Download Pi 5 Image (.img.xz)", cta_catalog: "Browse APT Catalog", rel_notes: "Release Notes",
        shot_caption: "Live capture on Raspberry Pi 5 (Rev 1.1) · Cinnamon 6.6.9 · Mint-Y Dark · Kernel 6.18+rpt-rpi-2712 · Btrfs zstd (Click to zoom)",
        sup_full: "Full Support", sup_no: "Unsupported",
        sigill_short: "ARMv8.2-A (Cortex-A76 + Crypto + FP16 + DotProd) required — older boards crash with SIGILL.",
        eyebrow_arch: "Architecture & Engineering Principles", h2_arch: "Not a blind distro fork — only the empirically proven delta.",
        sub_arch: `Over 720 packages stay untouched on official Debian 13 & Raspberry Pi OS Stock. Only ${{DATA.meta.winners}} proven speedup winners, ${{DATA.meta.mintSources}} Mint ARM64 builds, and ${{DATA.meta.toolSources}} Pi 5 hardware tools ship in this repository.`,
        pil1_t: "Security-First Versioning (+c0pi5)",
        pil1_d: "Beats every Debian binNMU (+b*) while yielding immediately to every official trixie-security update (+deb13u*). A daily 03:15 UTC CI watch automatically rebuilds changed packages.",
        pil2_t: "Official +rpt Hardware Stack",
        pil2_d: "Kernel (linux-image-rpi-2712, 16 KB pages), Mesa VideoCore VII (OpenGL 3.1 / Vulkan 1.3), firmware, PipeWire, glibc, and Widevine come untouched directly from archive.raspberrypi.com.",
        pil3_t: "Adaptive Btrfs, 8 GB ZRAM & ~5 s Boot",
        pil3_d: "First-boot auto-detects storage media: zstd:1 + discard=async on NVMe, zstd:3 on microSD/USB — paired with RAM /tmp, dynamic 8 GB zstd ZRAM, and earlyoom desktop protection.",
        pil4_t: "4 Modular Pi 5 System Packages",
        pil4_d: "No unmaintainable rootfs hacks: hardware GUI (lmde-pi-settings), tuning (lmde-pi-default-settings), D-Bus power profiles (rpi-power-profiles), and instant-wake standby (rpi-suspend) upgrade cleanly via apt.",
        eyebrow_bench: "Empirical Autotuning v6", h2_bench: "Measured speedups — tailored per package",
        sub_bench: "Every measurable package gets a tailored Cortex-A76 compiler test matrix under interleaved A/B shootouts, strict Split-PGO (Train ≠ Test), RELR, and BOLT-22 — only statistically significant winners get aggressive profiles; all others stay on zero-risk stock_a76.",
        b_all: "All", b_media: "Media & Codecs", b_gfx: "Graphics & Fonts", b_sys: "System & Shell",
        drop_box_t: "Zero-Risk Policy & Hard Security Blacklist",
        drop_box_d: "Aggressive flags (O3, LTO, PGO, BOLT) only ship when beating Debian Stock above the dynamic MAD noise floor; flat packages automatically fall back to zero-risk stock_a76 (upstream flags + Cortex-A76 + RELR). Additionally, 38 crypto/TLS/SUID packages and 19 Pi 5 hardware-core packages remain untouched Debian/RPi OS Stock.",
        meth_box_t: "Open Methodology & Bare-Metal Pi 5 Verification",
        meth_box_d: "All PGO workloads enforce a strict Train ≠ Test split. Because initial sweeps run on ARM64 cloud runners (ubuntu-24.04-arm), the repo ships verify-pi5-bench.py so anyone can reproduce 5× interleaved A/B held-out tests directly on bare-metal BCM2712 Cortex-A76 hardware.",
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
        p_all: "All", p_tuned: "Cortex-A76 v6", p_mint: "Mint ARM64", p_tool: "Hardware Tools",
        th_pkg: "Package", th_prof: "Compiler Profile", th_ver: "Version", th_size: "Size", th_dl: "Download",
        search_ph: "Search packages (e.g. ffmpeg, cinnamon, lmde-pi-settings)… Press / to focus",
        h2_faq: "Frequently Asked Technical Questions",
        faq1_q: "Will LMDE 7 ARM64 run on Raspberry Pi 4, Pi 400, or Pi 3?",
        faq1_a: "No. All compiled binaries target BCM2712 Cortex-A76 (-mcpu=cortex-a76+crypto, ARMv8.2-A + FP16 + DotProd). Older ARMv8.0-A boards like Pi 4 (Cortex-A72) lack these instructions and crash with Illegal instruction (SIGILL). setup-pi-lmde.sh checks hardware automatically.",
        faq2_q: "Does this repository delay official Debian security updates?",
        faq2_a: "No — zero delay. Equal-700 APT pinning (mintUpdate-compatible) and +c0pi5 versioning (+b* < +c0pi5 < +deb13u*) ensure official trixie-security updates always win immediately via apt or mintupdate. All 38 crypto/TLS/SSH/SUID packages remain untouched Debian Stock, and a daily 03:15 UTC CI watch automatically rebuilds updates.",
        faq3_q: "Does LMDE 7 ARM64 use X11 or Wayland?",
        faq3_a: "Cinnamon X11 (vc4 KMS modesetting) is the default for full compatibility with Cinnamon applets, screen recording, Timeshift, GParted, and Synaptic. Cinnamon Wayland is pre-installed and selectable directly on the Slick Greeter login screen.",
        faq4_q: "Can I test newer Raspberry Pi OS beta kernels or Mesa drivers?",
        faq4_a: "Yes! Open Raspberry Pi Settings (System Settings → Hardware → Interfaces & Firmware) to toggle the official archive.raspberrypi.com beta repository via an isolated APT drop-in — zero conflict with +c0pi5 packages and clean rollback via apt full-upgrade.",
        faq5_q: "How do I upgrade an older LMDE ARM64 (+pi5 / +pi5r2) installation?",
        faq5_a: "Simply update via mintupdate or sudo apt update && sudo apt full-upgrade. lmde-pi-default-settings (≥ 1.0.4) automatically deploys mintUpdate-compatible Equal-700 pinning across LMDE-ARM64, Linux Mint, Raspberry Pi OS, and Debian Trixie without overwriting your settings.",
        footer_disc: "LMDE 7 ARM64 — Independent community project by GamingTux (not affiliated with Linux Mint or Raspberry Pi Ltd.)."
      }},
      de: {{
        nav_arch: "Architektur", nav_bench: "Benchmarks", nav_settings: "Pi-Einstellungen", nav_install: "Installation", nav_pkgs: "APT-Katalog",
        hero_h1_a: "Linux Mint Cinnamon,", hero_h1_b: "nativ gebaut für Raspberry Pi 5.",
        hero_sub: `Authentisches LMDE 7 auf Raspberry Pi 5, CM5 & Pi 500. Offizieller Raspberry-Pi-Kernel & Mesa VideoCore VII, ${{DATA.meta.winners}} per Benchmark belegte Cortex-A76-Optimierungen, adaptives Btrfs und native Hardware-Einstellungen — bei verzögerungsfreien Debian-Sicherheitsupdates.`,
        cta_download: "Pi-5-Image herunterladen (.img.xz)", cta_catalog: "APT-Katalog durchsuchen", rel_notes: "Release-Hinweise",
        shot_caption: "Live-Aufnahme auf Raspberry Pi 5 (Rev 1.1) · Cinnamon 6.6.9 · Mint-Y Dark · Kernel 6.18+rpt-rpi-2712 · Btrfs zstd (Klick zum Vergrößern)",
        sup_full: "Voll unterstützt", sup_no: "Nicht unterstützt",
        sigill_short: "ARMv8.2-A (Cortex-A76 + Crypto + FP16 + DotProd) erforderlich — ältere Pis stürzen mit SIGILL ab.",
        eyebrow_arch: "Architektur & Designprinzipien", h2_arch: "Kein blinder Distro-Fork — nur das messbar lohnende Delta.",
        sub_arch: `Über 720 Pakete bleiben unverändert auf offiziellem Debian 13 & Raspberry Pi OS Stock. Nur ${{DATA.meta.winners}} belegte Performance-Gewinner, ${{DATA.meta.mintSources}} Mint-ARM64-Pakete und ${{DATA.meta.toolSources}} Pi-5-Hardware-Tools liegen im eigenen Repository.`,
        pil1_t: "Security-First Versionierung (+c0pi5)",
        pil1_d: "Unser Suffix schlägt alle Debian-binNMUs (+b*), gibt aber sofort für jedes offizielle Sicherheitsupdate (+deb13u*) nach. Ein täglicher CI-Watch (03:15 UTC) baut betroffene Pakete automatisch neu.",
        pil2_t: "Offizieller +rpt Hardware-Kern",
        pil2_d: "Kernel (linux-image-rpi-2712, 16-KB-Pages), Mesa VideoCore VII (OpenGL 3.1 / Vulkan 1.3), Firmware, PipeWire, glibc und Widevine kommen unverändert vom offiziellen Raspberry-Pi-Repository.",
        pil3_t: "Adaptives Btrfs, 8 GB ZRAM & ~5 s Boot",
        pil3_d: "Beim Erststart passt das System die Btrfs-Kompression automatisch an das Boot-Medium an: zstd:1 + discard=async auf NVMe, zstd:3 auf microSD/USB — plus RAM-/tmp, 8 GB zstd-ZRAM und earlyoom.",
        pil4_t: "4 modulare Pi-5-Systempakete",
        pil4_d: "Kein unwartbares Bastel-Skript im Rootfs: Hardware-GUI (lmde-pi-settings), Tuning (lmde-pi-default-settings), D-Bus-Energieprofile (rpi-power-profiles) und Instant-Wake-Standby (rpi-suspend) sind sauber paketiert.",
        eyebrow_bench: "Empirisches Autotuning v6", h2_bench: "Gemessene Gewinne — maßgeschneidert pro Paket",
        sub_bench: "Jedes messbare Paket erhält eine individuelle Cortex-A76-Testmatrix mit verschachteltem A/B-Shootout, striktem Split-PGO (Train ≠ Test), RELR und BOLT-22 — nur statistisch signifikante Gewinner erhalten aggressive Profile, der Rest nutzt Zero-Risk stock_a76.",
        b_all: "Alle", b_media: "Medien & Codecs", b_gfx: "Grafik & Schriften", b_sys: "System & Shell",
        drop_box_t: "Zero-Risk-Prinzip & harte Sicherheits-Blacklist",
        drop_box_d: "Aggressive Flags (O3, LTO, PGO, BOLT) landen nur im Pool, wenn sie Debian Stock über dem dynamischen MAD-Rauschboden schlagen; flache Ergebnisse fallen automatisch auf Zero-Risk stock_a76 (Upstream-Flags + Cortex-A76 + RELR) zurück. 38 Krypto-/TLS-/SUID-Pakete sowie 19 Pi-5-Hardware-Kernpakete bleiben stets unangetastet auf Stock.",
        meth_box_t: "Offene Methodik & Bare-Metal Pi-5-Verifikation",
        meth_box_d: "Alle PGO-Workloads trennen strikt zwischen Trainings- und Testdaten (Train ≠ Test). Da die Vorselektion auf ARM64-Cloud-Runnern (ubuntu-24.04-arm) läuft, liegt im Repo verify-pi5-bench.py bei — damit kann jeder 5× verschachtelte A/B-Messungen direkt auf echter BCM2712-Cortex-A76-Hardware nachprüfen.",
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
        p_all: "Alle", p_tuned: "Cortex-A76 v6", p_mint: "Mint ARM64", p_tool: "Hardware-Tools",
        th_pkg: "Paket", th_prof: "Compiler-Profil", th_ver: "Version", th_size: "Größe", th_dl: "Download",
        search_ph: "Pakete durchsuchen (z. B. ffmpeg, cinnamon, lmde-pi-settings)… Taste / zum Fokussieren",
        h2_faq: "Häufige technische Fragen",
        faq1_q: "Läuft LMDE 7 ARM64 auch auf Raspberry Pi 4, Pi 400 oder Pi 3?",
        faq1_a: "Nein. Alle Pakete sind gezielt für den BCM2712 Cortex-A76 (-mcpu=cortex-a76+crypto, ARMv8.2-A + FP16 + DotProd) kompiliert. Ältere ARMv8.0-A-Boards wie der Pi 4 (Cortex-A72) besitzen diese Instruktionen nicht und stürzen mit Illegal Instruction (SIGILL) ab. setup-pi-lmde.sh prüft das Hardware-Modell vorab automatisch.",
        faq2_q: "Verzögert dieses Repo offizielle Debian-Sicherheitsupdates?",
        faq2_a: "Nein — null Verzögerung. Durch mintUpdate-kompatibles Equal-700-Pinning und +c0pi5-Versionierung (+b* < +c0pi5 < +deb13u*) gewinnt jedes offizielle trixie-security-Update sofort via apt oder mintupdate. Alle 38 Krypto-/TLS-/SSH-/SUID-Pakete bleiben ohnehin 100 % unangetastet auf Debian Stock, und ein täglicher CI-Watch (03:15 UTC) baut geänderte Pakete automatisch nach.",
        faq3_q: "Nutzt LMDE 7 ARM64 X11 oder Wayland?",
        faq3_a: "Standardmäßig startet Cinnamon unter X11 (vc4 KMS modesetting) für volle Kompatibilität mit allen Applets, Screen-Recording, Timeshift, GParted und Synaptic. Cinnamon Wayland ist vorinstalliert und lässt sich direkt im Anmeldebildschirm (Slick Greeter) auswählen.",
        faq4_q: "Kann ich neuere Raspberry-Pi-Beta-Kernel oder Mesa-Treiber testen?",
        faq4_a: "Ja! In den neuen Raspberry Pi-Einstellungen (Systemeinstellungen → Hardware → Schnittstellen & Firmware) lässt sich das offizielle archive.raspberrypi.com Beta-Repository per sauberer Drop-in-Datei ein- und ausschalten — mit 0 Konflikten zu unseren +c0pi5-Paketen und sauberem Rollback via apt full-upgrade.",
        faq5_q: "Wie aktualisiere ich eine ältere LMDE-ARM64-Installation (+pi5 / +pi5r2)?",
        faq5_a: "Einfach normal per mintupdate oder sudo apt update && sudo apt full-upgrade. Das neue lmde-pi-default-settings (≥ 1.0.4) richtet automatisch das mintUpdate-kompatible Equal-700-Pinning über LMDE-ARM64, Linux Mint, Raspberry Pi OS und Debian Trixie ein — ohne deine Einstellungen zu überschreiben.",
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

    window.openLightbox = function() {{ const lb = document.getElementById('lightbox'); if (lb) lb.classList.add('open'); }};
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

    window.setBenchCat = function(cat) {{
      state.benchCat = cat;
      state.benchExpanded = false;
      document.querySelectorAll('[data-bcat]').forEach(b => b.dataset.active = b.dataset.bcat === cat ? 'true' : 'false');
      renderBenchmarks();
    }};
    window.toggleBenchAll = function() {{ state.benchExpanded = !state.benchExpanded; renderBenchmarks(); }};
    window.jumpToPkg = function(src) {{
      state.pkgCat = 'all';
      document.querySelectorAll('[data-pcat]').forEach(b => b.dataset.active = b.dataset.pcat === 'all' ? 'true' : 'false');
      const inp = document.getElementById('pkgSearch');
      inp.value = src;
      renderPackages(true);
      document.getElementById('packages').scrollIntoView({{ behavior: 'smooth' }});
    }};

    window.renderBenchmarks = function() {{
      const dict = I18N[state.lang];
      const counts = {{ all: BENCH.length, media: 0, graphics: 0, system: 0 }};
      BENCH.forEach(b => {{ if (counts[b.cat] !== undefined) counts[b.cat]++; }});
      document.getElementById('bTabAll').textContent = `${{dict.b_all}} (${{counts.all}})`;
      document.getElementById('bTabMedia').textContent = `${{dict.b_media}} (${{counts.media}})`;
      document.getElementById('bTabGfx').textContent = `${{dict.b_gfx}} (${{counts.graphics}})`;
      document.getElementById('bTabSys').textContent = `${{dict.b_sys}} (${{counts.system}})`;

      let items = BENCH.filter(b => state.benchCat === 'all' || b.cat === state.benchCat);
      const sortMode = document.getElementById('benchSort').value;
      items = [...items].sort((a, b) => {{
        if (sortMode === 'name') return a.pkg.localeCompare(b.pkg);
        if (sortMode === 'pgo') {{
          const ap = a.badges.some(x => x.includes('PGO')) ? 1 : 0;
          const bp = b.badges.some(x => x.includes('PGO')) ? 1 : 0;
          return bp - ap || b.gain - a.gain;
        }}
        return b.gain - a.gain;
      }});

      const gains = items.map(x => x.gain).sort((a, b) => a - b);
      const med = gains.length ? gains[Math.floor(gains.length / 2)] : 0;
      const mean = gains.length ? gains.reduce((s, v) => s + v, 0) / gains.length : 0;
      const clgN = items.filter(x => x.comp === 'clang').length;
      const rstN = items.filter(x => x.comp === 'rust').length;
      const gccN = items.length - clgN - rstN;
      document.getElementById('benchKpi').innerHTML =
        `<span>${{state.lang === 'de' ? 'Pakete' : 'Packages'}}: <strong>${{items.length}}</strong></span>` +
        `<span>Median: <strong style="color:var(--mint-text)">${{fmtPct(med)}}</strong></span>` +
        `<span>${{state.lang === 'de' ? 'Schnitt' : 'Mean'}}: <strong>${{fmtPct(mean)}}</strong></span>` +
        `<span>Clang 22: <strong style="color:var(--b-clg-fg)">${{clgN}}</strong> · GCC 14: <strong style="color:var(--b-gcc-fg)">${{gccN}}</strong>` +
        (rstN > 0 ? ` · Rust: <strong style="color:var(--b-opt-fg)">${{rstN}}</strong>` : '') + `</span>`;

      const maxRaw = gains.length ? gains[gains.length - 1] : 35;
      const scaleMax = Math.min(Math.max(20, Math.ceil(maxRaw / 5) * 5), 40);
      document.getElementById('benchScaleLbl').textContent = state.lang === 'de'
        ? `Skala: 0 % → ${{scaleMax}} %${{maxRaw > scaleMax ? '+' : ''}} (vs. Debian 13 Stock)`
        : `Scale: 0% → ${{scaleMax}}%${{maxRaw > scaleMax ? '+' : ''}} (vs. Debian 13 Stock)`;

      const limit = (state.benchExpanded || items.length <= 16) ? items.length : 15;
      const shown = items.slice(0, limit);
      document.getElementById('benchRows').innerHTML = shown.map(item => {{
        const overflow = item.gain > scaleMax;
        const pctW = Math.min(100, (item.gain / scaleMax) * 100).toFixed(1);
        const barCol = overflow ? 'var(--b-opt-fg)' : (item.comp === 'clang' ? 'var(--b-clg-fg)' : item.comp === 'rust' ? 'var(--b-opt-fg)' : 'var(--mint-fill)');
        const firstCls = item.comp === 'clang' ? 'pill-clang' : item.comp === 'rust' ? 'pill-opt' : 'pill-gcc';
        const pills = item.badges.map((bg, idx) => `<span class="pill ${{idx === 0 ? firstCls : 'pill-opt'}}">${{escHtml(bg)}}</span>`).join('');
        return `<div class="bench-row" onclick="jumpToPkg('${{escHtml(item.pkg)}}')">
          <div style="min-width:0"><div class="bench-name mono">${{escHtml(item.pkg)}}</div><div class="bench-desc">${{escHtml(item.desc || item.method)}}</div></div>
          <div class="bar-track"><div class="bar-fill" style="width:${{pctW}}%;background:${{barCol}}"></div></div>
          <div class="bench-badges badge-row" style="margin-top:0">${{pills}}</div>
          <div class="bench-gain mono${{overflow ? ' overflow' : ''}}">${{fmtPct(item.gain)}}</div>
        </div>`;
      }}).join('');

      const foot = document.getElementById('benchFoot');
      if (items.length > 16) {{
        foot.classList.remove('hidden');
        document.getElementById('btnBenchMore').textContent = state.benchExpanded
          ? (state.lang === 'de' ? 'Weniger anzeigen' : 'Show top 15')
          : (state.lang === 'de' ? `Alle ${{items.length}} Benchmarks anzeigen` : `Show all ${{items.length}} benchmarks`);
      }} else {{
        foot.classList.add('hidden');
      }}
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
      renderBenchmarks();
      renderPackages(false);
    }};

    document.addEventListener('keydown', e => {{
      const inp = document.getElementById('pkgSearch');
      const tag = (document.activeElement && document.activeElement.tagName) || '';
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
