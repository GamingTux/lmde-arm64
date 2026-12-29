#!/usr/bin/env python3
"""
LMDE 7 ARM64 (Raspberry Pi 5 / BCM2712 Cortex-A76) — Autotune v6 Per-Package Test Plan Generator
================================================================================================
Generates an explicit, human-inspectable per-package compiler test matrix for EVERY measurable
package in LMDE 7 ARM64:
  - v6-test-plan.json  (consumed directly by autotune-worker.py v6)
  - V6_TEST_PLAN.md    (full human-readable table showing every package's archetype & ~5 tailored tests)

Combines authoritative data from:
  1. upstream-flags-audit.json (origin, build system, languages, upstream -O3/+lto/-lto)
  2. origin/autotune:autotune-results.json (measured ELF .text KB, build_s, method, C++ detection)
  3. packages-autotune-measurable.txt + Top 10 new v6 desktop Split-PGO benchmark targets
"""

import json
import os
import subprocess
import time
from collections import Counter

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))

# Protected packages that NEVER enter the test plan
SECURITY_STOCK_BLACKLIST = {
    "openssl", "libsodium", "nettle", "gnutls28", "libgcrypt20", "mbedtls", "nss",
    "krb5", "libxcrypt", "libssh", "libssh2", "openssh", "openvpn", "p11-kit",
    "cyrus-sasl2", "gpgme1.0", "libassuan", "libgpg-error", "libksba", "pinentry",
    "rust-sequoia-sq", "rust-sequoia-sqv", "pycryptodome", "python-bcrypt",
    "python-cryptography", "keepassxc", "gnupg2",
    "sudo", "pam", "python-pam", "shadow", "apparmor", "cryptsetup", "audit",
    "libseccomp", "keyutils", "ppp", "wpa",
}
PI_HARDWARE_STOCK_KEEP = {
    "linux", "linux-rpi", "mesa", "glibc", "pipewire", "raspi-firmware",
    "widevine", "libcamera", "libpisp", "initramfs-tools", "flashrom",
    "raspi-utils", "lg-gpio", "rpi-eeprom", "pi-greeter", "zenoty",
    "firmware-nonfree", "bluez-firmware", "kms++", "zlib",
}

# Packages where symbol interposition / PLT must NEVER be bypassed (-Bsymbolic-* forbidden)
NO_BSYM_PKGS = {
    "jemalloc", "gperftools", "mimalloc", "fakeroot", "eatmydata",
    "proxychains-ng", "tsocks", "libgtk3-nocsd", "glibc", "systemd",
    "mesa", "libglvnd", "gdb", "valgrind", "qtbase-opensource-src", "qt6-base",
    "libxt", "vulkan-loader", "ocl-icd", "libepoxy", "libva", "libvdpau",
    "libunwind", "gtk+3.0", "gtk4", "libsdl2",
}

# Packages where Clang is known incompatible or proven 100% GCC-only / pure-Rust in v4 telemetry
SKIP_CLANG_PKGS = {"glibc", "systemd", "libgcrypt20", "fftw3", "python3.13", "gmp", "openssl", "ffmpeg"}
PLAN_NO_CLANG_PKGS = SKIP_CLANG_PKGS | {
    "perl", "gimp", "libunwind", "rust-rav1e",
}

# Packages skipped from Phase-5 PGO (matches autotune-worker.py SKIP_PGO_PKGS)
SKIP_PGO_PKGS = {
    "accountsservice", "apparmor", "at-spi2-core", "avahi", "blueman", "bluez",
    "brasero", "caribou", "cinnamon", "clutter-1.0", "cogl", "colord", "cron",
    "cryptsetup", "cups", "cups-pk-helper", "dbus", "dbus-broker", "dconf",
    "dhcpcd", "dnsmasq", "dracut", "flatpak", "gdb", "glibc", "gnome-keyring",
    "gvfs", "libgcrypt20", "lightdm", "muffin", "network-manager", "nginx",
    "openvpn", "ostree", "packagekit", "pipewire", "policykit-1", "python3.13",
    "samba", "systemd", "transmission", "udisks2", "upower", "warpinator",
    "wpa", "xorg-server", "xrdp", "xwayland",
}

# Mandatory Linux Mint / LMDE 7 ARM64 source packages (ALL 41 from packages.txt — MUST remain in queue!)
MINT_MANDATORY = [
    "cinnamon", "cinnamon-control-center", "cinnamon-desktop", "cinnamon-menus",
    "cinnamon-screensaver", "cinnamon-session", "cinnamon-settings-daemon", "cjs",
    "fcitx", "file-roller", "fingwit", "gnome-calendar", "gnome-online-accounts-gtk",
    "gnome-screenshot", "gnome-terminal", "libadapta-1", "libadwaita-1",
    "mint-info", "muffin", "nemo", "nemo-filename-repairer", "nemo-fileroller",
    "nemo-image-converter", "nemo-preview", "nemo-python", "nemo-seahorse",
    "nemo-share", "packagekit", "pix", "slick-greeter", "timeshift", "touchegg",
    "transmission", "warpinator", "xapp", "xdg-desktop-portal-xapp", "xed",
    "xenity", "xreader", "xviewer", "xviewer-plugins",
]

# Top new/fixed v6 Split-PGO custom benchmark targets (always included in measurable queue!)
V6_NEW_DESKTOP_BENCH_PKGS = [
    "pango1.0", "gdk-pixbuf", "gst-plugins-bad1.0", "gst-plugins-good1.0",
    "gtk4", "apt", "harfbuzz", "pixman", "btrfs-progs", "fontconfig",
    "rust-rav1e", "librsvg", "imagemagick",
    "gstreamer1.0", "pygobject", "python-apt", "pillow",
    "libheif", "libavif", "libyuv", "zimg", "highway", "exiv2", "libde265",
    "libsoup3", "gtksourceview4", "gtksourceview5", "ffmpegthumbnailer",
    "rust-zram-generator", "e2fsprogs",
]

# C++ / mixed-C++ packages outside cpp_heavyweight where GNU ld `-Wl,-Bsymbolic-functions`
# MUST NOT be used (GNU ld binds STB_WEAK C++ inline/template symbols; LLD `-Bsymbolic-non-weak-functions` is safe!)
CPP_MIXED_PKGS = {
    "jpeg-xl", "x265", "7zip", "rubberband", "libgav1", "webrtc-audio-processing",
    "chromaprint", "snappy", "zbar", "groff", "v4l-utils", "cups-filters",
    "libical3", "nghttp2", "libplacebo", "openh264", "mjpegtools", "gdisk",
    "pavucontrol", "html2text", "farmhash", "libgpiod", "libproxy", "libinih",
    "openfec", "imagemagick", "libraw", "exiv2", "djvulibre", "openal-soft",
    "soundtouch", "highway", "lerc", "libheif", "libde265", "libopenmpt",
    "libmodplug", "sane-backends", "pix", "xed", "xreader", "xviewer",
    "warpinator", "gnome-terminal", "gst-plugins-bad1.0", "gst-plugins-good1.0",
    "gst-plugins-ugly1.0", "evolution-data-server", "gegl", "gettext",
    "appstream", "lua5.4", "tiff", "flac", "gmp", "libplist", "libcdio",
    "ossp-uuid", "pulseaudio", "gimp", "protobuf-c",
}

# Top 7 I-cache monsters eligible for instrumented llvm-bolt-22 post-link optimization
BOLT_ELIGIBLE_PKGS = {
    "mozjs128", "sqlite3", "bash", "vim", "icu", "python3.13", "perl",
    "apt", "harfbuzz", "libzstd", "zsh", "qpdf", "glib2.0", "gtk+3.0",
    "pango1.0", "ffmpeg", "xz-utils", "lz4", "wavpack", "libpng1.6",
    "mpg123", "dav1d", "jpeg-xl", "cjs", "ghostscript", "shaderc",
    "mpv", "nghttp2", "dpkg", "gstreamer1.0", "libheif", "libavif",
}

# Explicit domain archetype overrides (grounded in code structure & Cortex-A76 bottlenecks)
INTERPRETER_PARSER_PKGS = {
    "sqlite3", "bash", "dash", "zsh", "vim", "jq", "gawk", "mawk", "sed", "grep",
    "pcre2", "libxml2", "libxslt", "perl", "python3.13", "lua5.4", "coreutils",
    "git", "groff", "flex", "bison", "m4", "diffutils", "patch", "findutils",
    "less", "nano", "ed", "bc", "file", "gperf", "gettext", "expat", "json-c",
    "jansson", "libyaml", "yaml-cpp", "rapidjson", "oniguruma", "re2", "tar",
    "cpio", "dpkg", "lxml", "libhtml-parser-perl", "raptor2", "redland",
    "rasqal", "libxmlb", "appstream", "desktop-file-utils", "shared-mime-info",
    "tcl8.6", "ruby3.3", "guile-3.0", "ghostscript", "gdb",
    "yyjson", "yajl", "json-glib", "protobuf-c", "html2text",
    "device-tree-compiler", "libtasn1-6", "totem-pl-parser",
}

DSP_CODEC_COMPRESS_PKGS = {
    "opus", "flac", "lame", "wavpack", "aom", "libvpx", "svt-av1", "x265", "x264",
    "dav1d", "libgav1", "libwebp", "libpng1.6", "libjpeg-turbo", "jpeg-xl",
    "libzstd", "xz-utils", "zlib", "brotli", "bzip2", "gzip", "lz4", "lzo2",
    "7zip", "snappy", "zstd", "xxhash", "babl", "gegl", "lcms2", "fftw3",
    "libsoxr", "libsamplerate", "speex", "speexdsp", "rubberband", "soundtouch",
    "libvorbis", "libogg", "libtheora", "faad2", "faac", "libsndfile", "pixman",
    "gst-plugins-base1.0", "gst-plugins-good1.0", "gst-plugins-bad1.0",
    "gst-plugins-ugly1.0", "gst-libav1.0", "ffmpeg", "tiff", "openjpeg2",
    "libheif", "libavif", "libde265", "libimagequant", "darktable", "chromaprint",
    "libebur128", "codec2", "liblc3", "libldac", "a52dec", "libdca", "libmpeg2",
    "libmad", "mpg123", "openal-soft", "zbar", "imagemagick", "libraw", "exiv2",
    "dcraw", "djvulibre", "jbig2dec", "libjbig", "jbigkit", "giflib", "libopenmpt",
    "libmodplug", "libinstpatch", "fluidsynth", "lilv", "sratom", "serd", "sord",
    "lapack", "gmp", "mpfr4", "mpclib3", "pocketsphinx", "sphinxbase", "flite",
    "espeak-ng", "webrtc-audio-processing", "libmysofa", "libyuv", "highway",
    "lerc", "audacity", "gimp", "inkscape", "vlc", "mpv", "librist",
    "libdeflate", "openh264", "mjpegtools", "orc", "spandsp", "libass",
    "twolame", "openfec", "libb2", "libsixel", "libmspack",
}

DSP_FAST_MATH_PKGS = {
    "fftw3", "opus", "libvorbis", "lame", "faad2",
    "libsamplerate", "libsoxr", "speexdsp", "webrtc-audio-processing",
    "soundtouch", "rubberband", "openal-soft", "chromaprint", "libebur128",
    "libimagequant", "babl", "gegl", "liblc3", "libldac", "a52dec", "codec2",
    "libmysofa", "libmodplug", "libinstpatch", "dcraw", "audacity", "darktable",
}

CPP_HEAVYWEIGHT_PKGS = {
    "mozjs128", "icu", "poppler", "harfbuzz", "glslang", "spirv-tools", "shaderc",
    "qpdf", "mkvtoolnix", "exempi", "hunspell", "aspell", "vte2.91", "abseil",
    "z3", "protobuf", "taglib", "double-conversion", "cwidget", "aptitude",
    "tesseract", "leptonica", "onnxruntime", "onednn", "qbittorrent",
    "transmission", "zeromq3", "thrift", "grpc", "boost1.83", "folly",
    "glibmm2.4", "glibmm2.68", "gtkmm3.0", "gtkmm4.0", "cairomm", "cairomm1.16",
    "pangomm", "pangomm2.48", "atkmm1.6", "libsigc++-2.0", "libsigc++-3.0",
    "libxml++2.6", "libxml++5.0", "fmtlib", "spdlog", "nlohmann-json3",
    "xapian-core", "clucene-core", "lucene++", "uchardet", "libphonenumber",
    "liblouis", "liborcus", "libixion", "libreoffice", "cjs", "touchegg",
    "libebml", "libmatroska", "pugixml", "tinyxml2", "zxing-cpp",
    "apt", "srt", "btop", "cdrdao", "pavucontrol", "gdisk",
}

DESKTOP_C_LIB_PKGS = {
    "glib2.0", "gtk+3.0", "gtk+2.0", "gtk4", "cairo", "pango1.0", "gdk-pixbuf",
    "fontconfig", "freetype", "atk1.0", "at-spi2-core", "gstreamer1.0",
    "muffin", "cinnamon", "cinnamon-desktop", "cinnamon-menus", "cinnamon-session",
    "cinnamon-settings-daemon", "cinnamon-control-center", "cinnamon-screensaver",
    "nemo", "xed", "xviewer", "xreader", "pix", "xapp", "libadapta-1", "libadwaita-1",
    "libhandy-1", "libx11", "libxcb", "libxext", "libxrender", "libxi", "libxrandr",
    "libxfixes", "libxft", "libxcursor", "libxinerama", "wayland", "wlroots",
    "labwc", "xorg-server", "xwayland", "libdrm", "libinput", "libxkbcommon",
    "libliftoff", "libdisplay-info", "dbus", "dbus-broker", "systemd",
    "cups", "cups-filters", "bluez", "alsa-lib", "alsa-utils", "pulseaudio",
    "avahi", "gupnp", "gupnp-igd", "gssdp", "libsoup2.4", "libsoup3", "curl",
    "nghttp2", "libnice", "libical3", "evolution-data-server", "evolution-ews",
    "mate-panel", "libwnck3", "gtksourceview4", "gtksourceview5", "libpeas",
    "libnotify", "libsecret", "gnome-online-accounts", "gvfs", "udisks2",
    "libblockdev", "upower", "network-manager", "libnma", "libmbim", "libqmi",
    "modemmanager", "polkit", "accountsservice", "colord", "sane-backends",
    "libgphoto2", "libmtp", "libplist", "libimobiledevice", "libusbmuxd",
    "libarchive", "rsync", "btrfs-progs", "e2fsprogs", "util-linux", "kmod",
    "libgdata", "libgxps", "libspectre", "libwacom", "libevdev", "mtdev",
    "libsdl2", "v4l-utils", "libnl3", "libpcap", "libcap2", "libffi", "libelf",
    "elfutils", "libunwind", "libunistring", "libidn", "libidn2", "libpsl",
    "c-ares", "libevent", "libuv1", "liburing", "libnvme", "libusb-1.0",
    "slang2", "ncurses", "readline", "libedit", "popt", "zenity", "yelp",
    "flatpak", "ostree", "packagekit", "samba", "cifs-utils", "warpinator",
    "timeshift", "slick-greeter", "lightdm", "gtk-layer-shell",
    "vulkan-loader", "libepoxy", "libva", "nautilus", "metacity", "mate-desktop",
    "xdg-desktop-portal-gtk", "gobject-introspection", "plymouth", "xauth",
    "ngtcp2", "nghttp3",
}

RUST_HYBRID_PKGS = {"librsvg", "rust-rav1e", "rust-zram-generator"}

# Helper builders for clean candidate specs
def mk_spec(cid, compiler, opt, lto_mode="none", bsym=False, wpd=False, part1=False, vcheap=False, unroll=False, dsp=False, rust_fat=False, exttsp=False):
    return {
        "id": cid,
        "compiler": compiler,
        "opt": opt,
        "lto": lto_mode != "none",
        "lto_mode": lto_mode,
        "pgo": "none",
        "dsp_math": dsp,
        "ipa_pta": False,
        "split_mf": False,
        "exttsp": exttsp,
        "bsym": bsym,
        "wpd": wpd,
        "part1": part1,
        "vcheap": vcheap,
        "unroll": unroll,
        "rust_fat": rust_fat,
    }


def load_autotune_telemetry():
    try:
        raw = subprocess.check_output(["git", "show", "origin/autotune:autotune-results.json"], text=True, stderr=subprocess.DEVNULL)
        return json.loads(raw).get("packages", {})
    except Exception:
        return {}


def classify_and_plan(pkg, audit_entry, tel_entry):
    langs = (audit_entry or {}).get("langs", ["c/c++"])
    bsys = (audit_entry or {}).get("build_system", "autotools/make")
    origin = (audit_entry or {}).get("origin", "debian")
    is_mint = (audit_entry or {}).get("category") == "mint_mandatory"
    upstream_o3 = bool((audit_entry or {}).get("upstream_o3", False))
    upstream_lto = bool((audit_entry or {}).get("upstream_lto", False))

    # Extract measured .text KB & single build_s from telemetry
    cands_tel = (tel_entry or {}).get("candidates", {})
    stock_text_kb = float((cands_tel.get("0_stock") or {}).get("text_kb") or 0.0)
    if stock_text_kb <= 0 and isinstance((tel_entry or {}).get("winner"), dict):
        stock_text_kb = float(tel_entry["winner"].get("text_kb") or 0.0)
    est_build_s = 0.0
    for k in ("stock_a76", "gcc_o2_lto", "gcc_o2", "clang_o2_thinlto"):
        if k in cands_tel and isinstance(cands_tel[k].get("build_s"), (int, float)):
            est_build_s = float(cands_tel[k]["build_s"])
            break
    if est_build_s <= 0 and isinstance((tel_entry or {}).get("total_build_s"), (int, float)):
        est_build_s = float(tel_entry["total_build_s"]) / max(1, len(cands_tel))

    can_clang = pkg not in PLAN_NO_CLANG_PKGS
    can_bsym = pkg not in NO_BSYM_PKGS
    is_cpp_pkg = pkg in CPP_HEAVYWEIGHT_PKGS or pkg in CPP_MIXED_PKGS or pkg.endswith(("mm", "mm2.4", "mm2.68", "mm3.0", "mm4.0", "++"))
    # GNU ld `-Wl,-Bsymbolic-functions` binds STB_WEAK C++ symbols -> NEVER use GCC bsym on C++ / mixed-C++ packages!
    can_gcc_bsym = can_bsym and not is_cpp_pkg
    can_part1 = (stock_text_kb <= 2000.0)
    is_small_fast = (stock_text_kb <= 1500.0 or stock_text_kb == 0.0) and (est_build_s <= 95.0 or est_build_s == 0.0)
    is_dsp = pkg in DSP_FAST_MATH_PKGS
    has_custom_bench = (tel_entry or {}).get("method") == "custom-bench" or pkg in V6_NEW_DESKTOP_BENCH_PKGS
    is_bolt = bool(has_custom_bench or pkg in BOLT_ELIGIBLE_PKGS)
    skip_pgo = pkg in SKIP_PGO_PKGS

    # Determine archetype
    if pkg in RUST_HYBRID_PKGS or ("rust" in langs and pkg != "mozjs128" and pkg != "gstreamer1.0"):
        arch = "rust_hybrid"
    elif pkg in CPP_HEAVYWEIGHT_PKGS or pkg.endswith(("mm", "mm2.4", "mm2.68", "mm3.0", "mm4.0", "++")):
        arch = "cpp_heavyweight"
    elif pkg in INTERPRETER_PARSER_PKGS:
        arch = "interpreter_parser"
    elif pkg in DSP_CODEC_COMPRESS_PKGS:
        arch = "dsp_codec_compress"
    elif pkg in DESKTOP_C_LIB_PKGS or is_mint or pkg in MINT_MANDATORY:
        arch = "desktop_c_lib"
    elif stock_text_kb > 1200.0:
        arch = "cpp_heavyweight" if bsys == "cmake" else "desktop_c_lib"
    else:
        arch = "general_c_small"

    # Build tailored candidate test matrix (ALWAYS starts with stock_a76 + RELR!)
    specs = [mk_spec("stock_a76", "stock", "upstream", "none")]
    pgo_strategy = "none_skip_pgo" if skip_pgo else ("clang_exttsp_mfs" if can_clang else "gcc_partial_pgo")
    gcc_ipapta_probe = is_small_fast and not skip_pgo
    skip_phase5_pgo = skip_pgo
    reason = ""

    if arch == "rust_hybrid":
        specs.append(mk_spec("rust_fatlto_a76", "stock", "upstream", "none", rust_fat=True))
        # Pure-Rust crates (rust-rav1e) skip C/C++ Clang/GCC duplicates; hybrid C+Rust (librsvg) tests Clang+Rust!
        if pkg != "rust-rav1e" and can_clang:
            specs.append(mk_spec("clang_o2_thinlto_rustfat", "clang", "o2", "thin", bsym=can_bsym, rust_fat=True))
        pgo_strategy = "rust_pgo_llvm19"
        gcc_ipapta_probe = False
        reason = "Rust/Cargo codebase: Fat-LTO + CGU=1 + target-cpu=cortex-a76 + Rust 2-Pass PGO (llvm-profdata-19)"

    elif arch == "interpreter_parser":
        # Branch/I-cache bound: compact -O2/-O3 + Clang PGO + Ext-TSP + MFS (+ BOLT on Top-7!)
        g2_id = "gcc_o2_lto" + ("_bsym" if can_gcc_bsym else "") + "_vcheap"
        g3_id = "gcc_o3_lto" + ("_bsym" if can_gcc_bsym else "")
        specs.append(mk_spec(g2_id, "gcc", "o2", "full", bsym=can_gcc_bsym, part1=can_part1, vcheap=True))
        specs.append(mk_spec(g3_id, "gcc", "o3", "full", bsym=can_gcc_bsym, part1=can_part1))
        if can_clang:
            specs.append(mk_spec("clang_o2_thinlto_bsym" if can_bsym else "clang_o2_thinlto", "clang", "o2", "thin", bsym=can_bsym))
            specs.append(mk_spec("clang_o3_thinlto_bsym" if can_bsym else "clang_o3_thinlto", "clang", "o3", "thin", bsym=can_bsym))
        if skip_pgo:
            pgo_strategy = "upstream_pgo_stock_a76" if pkg == "python3.13" else "none_skip_pgo"
        elif can_clang and has_custom_bench:
            pgo_strategy = "clang_cspgo_exttsp_mfs"
        else:
            pgo_strategy = "clang_exttsp_mfs" if can_clang else "gcc_partial_pgo"
        reason = "Interpreter/Parser/DB (L1i/branch-bound): Clang ThinLTO + Split-PGO + Ext-TSP + MFS" + (" + BOLT-22" if is_bolt else "")

    elif arch == "cpp_heavyweight":
        # C++ vtable/template-heavy: NEVER GCC bsym! Clang WPD (-fwhole-program-vtables) + LLD --icf=safe + -Bsymbolic-non-weak-functions!
        specs.append(mk_spec("gcc_o2_lto_part1" if can_part1 else "gcc_o2_lto", "gcc", "o2", "full", part1=can_part1))
        specs.append(mk_spec("gcc_o3_lto_part1" if can_part1 else "gcc_o3_lto", "gcc", "o3", "full", part1=can_part1))
        if can_clang:
            specs.append(mk_spec("clang_o2_thinlto_wpd", "clang", "o2", "thin", bsym=can_bsym, wpd=True))
            specs.append(mk_spec("clang_o3_thinlto_wpd", "clang", "o3", "thin", bsym=can_bsym, wpd=True))
        reason = "C++ Heavyweight (vtables/templates): Clang -fwhole-program-vtables + --icf=safe + -Bsymbolic-non-weak-functions + Ext-TSP PGO" + (" + BOLT-22" if is_bolt else "")

    elif arch == "dsp_codec_compress":
        # Tight SIMD/NEON/loop kernels: ALWAYS keep plain gcc_o2_lto AND plain non-DSP gcc_o3_lto control!
        specs.append(mk_spec("gcc_o2_lto", "gcc", "o2", "full", bsym=can_gcc_bsym, part1=can_part1))
        specs.append(mk_spec("gcc_o3_lto_part1" if can_part1 else "gcc_o3_lto", "gcc", "o3", "full", bsym=can_gcc_bsym, part1=can_part1, dsp=False))
        if is_dsp:
            specs.append(mk_spec("gcc_o3_lto_dsp", "gcc", "o3", "full", bsym=can_gcc_bsym, part1=can_part1, dsp=True))
            if can_clang:
                specs.append(mk_spec("clang_o3_thinlto_dsp", "clang", "o3", "thin", bsym=can_bsym, dsp=True))
                specs.append(mk_spec("clang_o2_thinlto", "clang", "o2", "thin", bsym=can_bsym, dsp=False))
            else:
                specs.append(mk_spec("gcc_o3_lto_unroll_dsp", "gcc", "o3", "full", bsym=can_gcc_bsym, part1=can_part1, unroll=True, dsp=True))
        else:
            specs.append(mk_spec("gcc_o3_lto_unroll", "gcc", "o3", "full", bsym=can_gcc_bsym, part1=can_part1, unroll=True))
            if can_clang:
                specs.append(mk_spec("clang_o2_thinlto", "clang", "o2", "thin", bsym=can_bsym))
                specs.append(mk_spec("clang_o3_thinlto", "clang", "o3", "thin", bsym=can_bsym))
        reason = "DSP/Codec/Compression (tight loops/NEON): plain GCC -O2/-O3 LTO controls" + (" + DSP-math" if is_dsp else " + unroll") + " vs Clang ThinLTO"

    elif arch == "desktop_c_lib":
        # Call-heavy GTK/GLib/C desktop libs: PLT elimination (LLD non-weak / pure-C GCC) + compact -O2 (very-cheap vec) + RELR!
        g2_id = "gcc_o2_lto" + ("_bsym" if can_gcc_bsym else "") + "_vcheap"
        g3_id = "gcc_o3_lto" + ("_bsym" if can_gcc_bsym else "")
        specs.append(mk_spec(g2_id, "gcc", "o2", "full", bsym=can_gcc_bsym, vcheap=True, part1=can_part1))
        specs.append(mk_spec(g3_id, "gcc", "o3", "full", bsym=can_gcc_bsym, part1=can_part1))
        if can_clang:
            specs.append(mk_spec("clang_o2_thinlto_bsym" if can_bsym else "clang_o2_thinlto", "clang", "o2", "thin", bsym=can_bsym))
            specs.append(mk_spec("clang_o3_thinlto_bsym" if can_bsym else "clang_o3_thinlto", "clang", "o3", "thin", bsym=can_bsym))
        reason = "Call-heavy C Desktop/System Lib: -Bsymbolic-non-weak/functions + RELR + compact -O2 (very-cheap vec) + Clang Ext-TSP PGO"

    else:  # general_c_small
        # Tiny (<50KB) testsuite-only packages get a lean 3-candidate matrix & skip Phase-5 PGO (~20% CI savings!)
        is_tiny_ts = (not has_custom_bench) and (not is_mint) and (0 < stock_text_kb < 50.0)
        g2_id = ("gcc_o2_lto_part1_vcheap" if can_part1 else "gcc_o2_lto_vcheap")
        specs.append(mk_spec(g2_id, "gcc", "o2", "full", bsym=can_gcc_bsym, part1=can_part1, vcheap=True))
        if not is_tiny_ts:
            specs.append(mk_spec("gcc_o3_lto_part1" if can_part1 else "gcc_o3_lto", "gcc", "o3", "full", bsym=can_gcc_bsym, part1=can_part1))
        if can_clang:
            specs.append(mk_spec("clang_o2_thinlto", "clang", "o2", "thin", bsym=can_bsym))
            if not is_tiny_ts:
                specs.append(mk_spec("clang_o3_thinlto", "clang", "o3", "thin", bsym=can_bsym))
        if is_tiny_ts:
            skip_phase5_pgo = True
            gcc_ipapta_probe = False
            pgo_strategy = "none_tiny_ts"
            reason = "Tiny (<50KB) testsuite-only lib/tool: lean 3-candidate matrix (stock_a76 + RELR vs GCC -O2 LTO vs Clang -O2 ThinLTO)"
        else:
            reason = "Compact C Lib/Tool: stock_a76 + RELR vs GCC -O2/-O3 LTO (part1) vs Clang ThinLTO"

    return {
        "source": pkg,
        "origin": origin,
        "archetype": arch,
        "langs": langs,
        "build_system": bsys,
        "text_kb": round(stock_text_kb, 1),
        "est_build_s": round(est_build_s, 1),
        "upstream_o3": upstream_o3,
        "upstream_lto": upstream_lto,
        "bolt_eligible": is_bolt,
        "gcc_ipapta_probe": gcc_ipapta_probe,
        "skip_phase5_pgo": skip_phase5_pgo,
        "pgo_strategy": pgo_strategy,
        "candidates": specs,
        "reason": reason,
    }


def main():
    audit_path = os.path.join(ROOT_DIR, "upstream-flags-audit.json")
    audit = json.load(open(audit_path))["packages"] if os.path.exists(audit_path) else {}
    tel = load_autotune_telemetry()

    excluded = SECURITY_STOCK_BLACKLIST | PI_HARDWARE_STOCK_KEEP
    meas_path = os.path.join(ROOT_DIR, "packages-autotune-measurable.txt")
    pkgs = []
    seen = set()
    for line in open(meas_path):
        p = line.split("#", 1)[0].strip()
        if p and p not in seen and p not in excluded:
            seen.add(p)
            pkgs.append(p)
    # Ensure all new v6 desktop benchmark targets + ALL 41 mandatory Linux Mint packages are included!
    added_new = []
    for p in V6_NEW_DESKTOP_BENCH_PKGS + MINT_MANDATORY:
        if p not in seen and p not in excluded:
            seen.add(p)
            pkgs.append(p)
            if p in V6_NEW_DESKTOP_BENCH_PKGS:
                added_new.append(p)

    # Sort LPT (heaviest est_build_s first so 20 parallel workers have zero idle tail!)
    plan_map = {}
    for p in pkgs:
        plan_map[p] = classify_and_plan(p, audit.get(p), tel.get(p))

    pkgs_lpt = sorted(pkgs, key=lambda p: (-plan_map[p]["est_build_s"], -plan_map[p]["text_kb"], p))

    # Write updated measurable queue file for v6 (packages-autotune-v6.txt)
    v6_queue_path = os.path.join(ROOT_DIR, "packages-autotune-v6.txt")
    with open(v6_queue_path, "w", encoding="utf-8") as f:
        f.write("# LMDE 7 ARM64 — Autotune v6 LPT-Sorted Measurable Queue (incl. Top 10 Desktop Split-PGO targets)\n")
        f.write(f"# Total: {len(pkgs_lpt)} packages | Generated: {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}\n\n")
        for p in pkgs_lpt:
            f.write(p + "\n")

    # Write machine-readable v6-test-plan.json
    arch_counts = Counter(v["archetype"] for v in plan_map.values())
    plan_json = {
        "schema_version": 6,
        "generated_utc": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        "total_packages": len(pkgs_lpt),
        "new_v6_desktop_targets": added_new,
        "bolt_targets": sorted(p for p in pkgs_lpt if plan_map[p]["bolt_eligible"]),
        "archetype_counts": dict(arch_counts),
        "packages": {p: plan_map[p] for p in pkgs_lpt},
    }
    json_path = os.path.join(ROOT_DIR, "v6-test-plan.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(plan_json, f, indent=2)

    # Write human-readable V6_TEST_PLAN.md
    md = [
        "# LMDE 7 ARM64 (Pi 5) — Autotune v6 Per-Package Compiler Test Matrix",
        "",
        f"- **Generated:** {plan_json['generated_utc']}",
        f"- **Total Measurable Packages:** **{len(pkgs_lpt)}** (LPT-sorted; incl. newly added desktop targets: {', '.join(f'`{x}`' for x in added_new) or 'all already queued'})",
        f"- **BOLT-22 Post-Link Targets (All custom-bench ELFs >= 256 KB, shootout-gated):** {len(plan_json['bolt_targets'])} Pakete",
        f"- **Global v6 Baseline Upgrades:** Zero-risk `stock_a76` now ships RELR (`-Wl,-z,pack-relative-relocs`), `-Wl,-O1`, and exact BCM2712 cache params (`--param l1-cache-size=64 --param l1-cache-line-size=64 --param l2-cache-size=512`); `ld.lld` + `--icf=safe` on ALL Clang builds, fixed `-Wl,-mllvm,-split-machine-functions` + Ext-TSP on Clang PGO, `-fprofile-partial-training` on GCC PGO, Interleaved A/B/C Shootout.",
        "",
        "## Archetype Breakdown",
        "",
        "| Archetype | Packages | Tailored v6 Strategy |",
        "| :--- | ---: | :--- |",
        f"| `desktop_c_lib` | {arch_counts['desktop_c_lib']} | `-Wl,-Bsymbolic-non-weak-functions` / `-Bsymbolic-functions` + RELR + compact `-O2` (`very-cheap` vec) + Clang Ext-TSP PGO |",
        f"| `dsp_codec_compress` | {arch_counts['dsp_codec_compress']} | GCC `-O3` LTO (`-flto-partition=one` ≤2MB, selective `-funroll-loops`, DSP-math) vs Clang `-O3` ThinLTO |",
        f"| `general_c_small` | {arch_counts['general_c_small']} | `stock_a76` + RELR vs GCC `-O2/-O3` LTO (`part1`) vs Clang ThinLTO |",
        f"| `interpreter_parser` | {arch_counts['interpreter_parser']} | Clang Thin/Full-LTO + Split-PGO + Ext-TSP + MFS (+ `llvm-bolt-22` on Top-7 > 1.5 MB incl. `python3.13`/`perl`) |",
        f"| `cpp_heavyweight` | {arch_counts['cpp_heavyweight']} | Clang `-fwhole-program-vtables` + `--icf=safe` + `-Bsymbolic-non-weak-functions` + Ext-TSP PGO (+ BOLT on `mozjs128`/`icu`) |",
        f"| `rust_hybrid` | {arch_counts['rust_hybrid']} | `CARGO_PROFILE_RELEASE_LTO=fat` + `CODEGEN_UNITS=1` + `target-cpu=cortex-a76` + Rust 2-Pass PGO (`llvm-profdata-19`) |",
        "",
        "## Complete Per-Package Test Matrix",
        "",
        "| # | Package | Origin | Archetype | `.text` KB | Phase-1 Tailored Candidates | PGO / BOLT Stage |",
        "| ---: | :--- | :--- | :--- | ---: | :--- | :--- |",
    ]
    for idx, p in enumerate(pkgs_lpt, 1):
        info = plan_map[p]
        c_ids = ", ".join(f"`{c['id']}`" for c in info["candidates"])
        stage = f"`{info['pgo_strategy']}`" + (" + **`bolt22`**" if info["bolt_eligible"] else "")
        if info["gcc_ipapta_probe"]:
            stage += " + `ipapta`"
        md.append(f"| {idx} | `{p}` | {info['origin']} | `{info['archetype']}` | {info['text_kb']:.0f} | {c_ids} | {stage} |")

    md_path = os.path.join(ROOT_DIR, "V6_TEST_PLAN.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    print(f"Generated v6 test plan for {len(pkgs_lpt)} packages -> {json_path}, {md_path}, {v6_queue_path}")
    print("Archetypes:", dict(arch_counts))
    print("Added new desktop targets:", added_new)
    print("BOLT targets:", plan_json["bolt_targets"])


if __name__ == "__main__":
    main()
