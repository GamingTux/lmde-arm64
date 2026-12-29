# LMDE 7 ARM64 (Pi 5) — Autotune v6 Per-Package Compiler Test Matrix

- **Generated:** 2026-12-29 00:59:01 UTC
- **Total Measurable Packages:** **413** (LPT-sorted; incl. newly added desktop targets: `gst-plugins-bad1.0`, `gtk4`, `apt`, `btrfs-progs`, `fontconfig`, `rust-rav1e`, `imagemagick`, `gstreamer1.0`, `pygobject`, `python-apt`, `pillow`, `libheif`, `libavif`, `libyuv`, `zimg`, `highway`, `exiv2`, `libde265`, `libsoup3`, `gtksourceview4`, `gtksourceview5`, `ffmpegthumbnailer`, `rust-zram-generator`, `e2fsprogs`)
- **BOLT-22 Post-Link Targets (All custom-bench ELFs >= 256 KB, shootout-gated):** 92 Pakete
- **Global v6 Baseline Upgrades:** Zero-risk `stock_a76` now ships RELR (`-Wl,-z,pack-relative-relocs`), `-Wl,-O1`, and exact BCM2712 cache params (`--param l1-cache-size=64 --param l1-cache-line-size=64 --param l2-cache-size=512`); `ld.lld` + `--icf=safe` on ALL Clang builds, fixed `-Wl,-mllvm,-split-machine-functions` + Ext-TSP on Clang PGO, `-fprofile-partial-training` on GCC PGO, Interleaved A/B/C Shootout.

## Archetype Breakdown

| Archetype | Packages | Tailored v6 Strategy |
| :--- | ---: | :--- |
| `desktop_c_lib` | 119 | `-Wl,-Bsymbolic-non-weak-functions` / `-Bsymbolic-functions` + RELR + compact `-O2` (`very-cheap` vec) + Clang Ext-TSP PGO |
| `dsp_codec_compress` | 88 | GCC `-O3` LTO (`-flto-partition=one` ≤2MB, selective `-funroll-loops`, DSP-math) vs Clang `-O3` ThinLTO |
| `general_c_small` | 120 | `stock_a76` + RELR vs GCC `-O2/-O3` LTO (`part1`) vs Clang ThinLTO |
| `interpreter_parser` | 47 | Clang Thin/Full-LTO + Split-PGO + Ext-TSP + MFS (+ `llvm-bolt-22` on Top-7 > 1.5 MB incl. `python3.13`/`perl`) |
| `cpp_heavyweight` | 36 | Clang `-fwhole-program-vtables` + `--icf=safe` + `-Bsymbolic-non-weak-functions` + Ext-TSP PGO (+ BOLT on `mozjs128`/`icu`) |
| `rust_hybrid` | 3 | `CARGO_PROFILE_RELEASE_LTO=fat` + `CODEGEN_UNITS=1` + `target-cpu=cortex-a76` + Rust 2-Pass PGO (`llvm-profdata-19`) |

## Complete Per-Package Test Matrix

| # | Package | Origin | Archetype | `.text` KB | Phase-1 Tailored Candidates | PGO / BOLT Stage |
| ---: | :--- | :--- | :--- | ---: | :--- | :--- |
| 1 | `python3.13` | debian | `interpreter_parser` | 7614 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym` | `upstream_pgo_stock_a76` + **`bolt22`** |
| 2 | `warpinator` | mint | `desktop_c_lib` | 9210 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `none_skip_pgo` |
| 3 | `imagemagick` | debian | `dsp_codec_compress` | 8820 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 4 | `mozjs128` | debian | `cpp_heavyweight` | 12886 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** |
| 5 | `mkvtoolnix` | debian | `cpp_heavyweight` | 12059 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** |
| 6 | `ffmpeg` | raspi | `dsp_codec_compress` | 22092 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll` | `gcc_partial_pgo` + **`bolt22`** |
| 7 | `gtk4` | debian | `desktop_c_lib` | 10465 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 8 | `sane-backends` | debian | `desktop_c_lib` | 6807 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 9 | `transmission` | mint | `cpp_heavyweight` | 18666 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `none_skip_pgo` |
| 10 | `7zip` | debian | `dsp_codec_compress` | 6313 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 11 | `poppler` | debian | `cpp_heavyweight` | 2626 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** |
| 12 | `perl` | debian | `interpreter_parser` | 6444 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym` | `gcc_partial_pgo` + **`bolt22`** |
| 13 | `glib2.0` | debian | `desktop_c_lib` | 2587 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** |
| 14 | `gtk+3.0` | raspi | `desktop_c_lib` | 4624 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 15 | `gettext` | debian | `interpreter_parser` | 1553 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 16 | `vim` | debian | `interpreter_parser` | 13044 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** |
| 17 | `gimp` | debian | `dsp_codec_compress` | 9337 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll` | `gcc_partial_pgo` |
| 18 | `vte2.91` | debian | `cpp_heavyweight` | 945 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` |
| 19 | `evolution-data-server` | debian | `desktop_c_lib` | 3890 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 20 | `fftw3` | debian | `dsp_codec_compress` | 3318 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_dsp`, `gcc_o3_lto_unroll_dsp` | `gcc_partial_pgo` + **`bolt22`** |
| 21 | `ghostscript` | debian | `interpreter_parser` | 4066 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** |
| 22 | `icu` | debian | `cpp_heavyweight` | 3394 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** |
| 23 | `harfbuzz` | debian | `cpp_heavyweight` | 2209 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** |
| 24 | `zsh` | debian | `interpreter_parser` | 2924 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** |
| 25 | `qpdf` | debian | `cpp_heavyweight` | 2219 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** |
| 26 | `sqlite3` | debian | `interpreter_parser` | 8282 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** |
| 27 | `librsvg` | debian | `rust_hybrid` | 6233 | `stock_a76`, `rust_fatlto_a76`, `clang_o2_thinlto_rustfat` | `rust_pgo_llvm19` + **`bolt22`** |
| 28 | `git` | debian | `interpreter_parser` | 24072 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** |
| 29 | `bash` | debian | `interpreter_parser` | 2512 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** |
| 30 | `jpeg-xl` | debian | `dsp_codec_compress` | 37099 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 31 | `libunistring` | debian | `desktop_c_lib` | 247 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 32 | `libidn` | debian | `desktop_c_lib` | 30 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 33 | `libheif` | debian | `dsp_codec_compress` | 2023 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 34 | `libidn2` | debian | `desktop_c_lib` | 40 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 35 | `svt-av1` | debian | `dsp_codec_compress` | 3214 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 36 | `libadwaita-1` | mint | `desktop_c_lib` | 951 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 37 | `lxml` | debian | `interpreter_parser` | 2299 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 38 | `lua5.4` | debian | `interpreter_parser` | 691 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 39 | `spirv-tools` | debian | `cpp_heavyweight` | 11534 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** |
| 40 | `libsdl2` | debian | `desktop_c_lib` | 1130 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 41 | `highway` | debian | `dsp_codec_compress` | 3593 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 42 | `gst-plugins-good1.0` | debian | `dsp_codec_compress` | 3871 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 43 | `muffin` | mint | `desktop_c_lib` | 1956 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `none_skip_pgo` |
| 44 | `gst-plugins-bad1.0` | raspi | `dsp_codec_compress` | 6741 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 45 | `exiv2` | debian | `dsp_codec_compress` | 1585 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 46 | `apt` | debian | `cpp_heavyweight` | 3007 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** |
| 47 | `appstream` | debian | `interpreter_parser` | 881 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 48 | `coreutils` | debian | `interpreter_parser` | 3584 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** |
| 49 | `x265` | debian | `dsp_codec_compress` | 7634 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 50 | `libxcb` | debian | `desktop_c_lib` | 337 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 51 | `libical3` | debian | `desktop_c_lib` | 506 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 52 | `libgdata` | debian | `desktop_c_lib` | 544 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 53 | `libvpx` | debian | `dsp_codec_compress` | 3151 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 54 | `glibmm2.68` | debian | `cpp_heavyweight` | 1190 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 55 | `aom` | debian | `dsp_codec_compress` | 3411 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 56 | `libxml2` | debian | `interpreter_parser` | 1379 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 57 | `gst-plugins-base1.0` | raspi | `dsp_codec_compress` | 3261 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 58 | `exempi` | debian | `cpp_heavyweight` | 1204 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 59 | `gtksourceview5` | debian | `desktop_c_lib` | 4806 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** |
| 60 | `gstreamer1.0` | debian | `desktop_c_lib` | 2112 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** |
| 61 | `man-db` | debian | `general_c_small` | 377 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 62 | `gegl` | debian | `dsp_codec_compress` | 1983 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` |
| 63 | `libx11` | debian | `desktop_c_lib` | 563 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 64 | `rust-rav1e` | debian | `rust_hybrid` | 3937 | `stock_a76`, `rust_fatlto_a76` | `rust_pgo_llvm19` + **`bolt22`** |
| 65 | `e2fsprogs` | debian | `desktop_c_lib` | 2116 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** |
| 66 | `glibmm2.4` | debian | `cpp_heavyweight` | 1088 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 67 | `gmp` | debian | `dsp_codec_compress` | 364 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll` | `gcc_partial_pgo` + `ipapta` |
| 68 | `pix` | mint | `desktop_c_lib` | 1493 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 69 | `libzstd` | debian | `dsp_codec_compress` | 2124 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 70 | `libadapta-1` | mint | `desktop_c_lib` | 647 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 71 | `zeromq3` | debian | `cpp_heavyweight` | 490 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 72 | `glslang` | debian | `cpp_heavyweight` | 5812 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` |
| 73 | `srt` | debian | `cpp_heavyweight` | 3652 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` |
| 74 | `libplist` | debian | `desktop_c_lib` | 294 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 75 | `nano` | debian | `interpreter_parser` | 260 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 76 | `groff` | debian | `interpreter_parser` | 1708 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 77 | `pcre2` | debian | `interpreter_parser` | 1270 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 78 | `zbar` | debian | `dsp_codec_compress` | 329 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 79 | `gtksourceview4` | debian | `desktop_c_lib` | 4914 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** |
| 80 | `libnvme` | debian | `desktop_c_lib` | 245 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 81 | `nghttp2` | debian | `desktop_c_lib` | 1330 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 82 | `mate-panel` | debian | `desktop_c_lib` | 616 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 83 | `dpkg` | debian | `interpreter_parser` | 842 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 84 | `python-apt` | debian | `general_c_small` | 165 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 85 | `pulseaudio` | raspi | `desktop_c_lib` | 2240 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 86 | `isl` | debian | `desktop_c_lib` | 1244 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 87 | `xz-utils` | debian | `dsp_codec_compress` | 210 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 88 | `pillow` | debian | `general_c_small` | 324 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 89 | `babeltrace` | debian | `general_c_small` | 328 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 90 | `fontconfig` | debian | `desktop_c_lib` | 188 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 91 | `libarchive` | debian | `desktop_c_lib` | 599 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 92 | `spandsp` | debian | `dsp_codec_compress` | 349 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 93 | `kbd` | debian | `general_c_small` | 213 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 94 | `cairo` | raspi | `desktop_c_lib` | 976 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 95 | `mjpegtools` | debian | `dsp_codec_compress` | 660 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 96 | `cwidget` | debian | `cpp_heavyweight` | 680 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 97 | `findutils` | debian | `interpreter_parser` | 258 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 98 | `libnl3` | debian | `desktop_c_lib` | 507 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 99 | `freetype` | debian | `desktop_c_lib` | 514 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 100 | `expat` | debian | `interpreter_parser` | 247 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 101 | `grep` | debian | `interpreter_parser` | 139 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 102 | `cinnamon` | mint | `desktop_c_lib` | 420 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `none_skip_pgo` |
| 103 | `libsoup3` | debian | `desktop_c_lib` | 1129 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 104 | `mpfr4` | debian | `dsp_codec_compress` | 502 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 105 | `libgpiod` | debian | `general_c_small` | 148 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 106 | `webrtc-audio-processing` | debian | `dsp_codec_compress` | 657 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 107 | `libgav1` | debian | `dsp_codec_compress` | 939 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 108 | `libgphoto2` | debian | `desktop_c_lib` | 930 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 109 | `alsa-lib` | raspi | `desktop_c_lib` | 737 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 110 | `patch` | debian | `interpreter_parser` | 102 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 111 | `cpio` | debian | `interpreter_parser` | 162 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 112 | `fcitx` | mint | `desktop_c_lib` | 716 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 113 | `nemo` | mint | `desktop_c_lib` | 2979 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 114 | `gnome-themes-extra` | debian | `general_c_small` | 2 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 115 | `x264` | debian | `dsp_codec_compress` | 1161 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 116 | `ngtcp2` | debian | `desktop_c_lib` | 422 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 117 | `pthreadpool` | debian | `general_c_small` | 51 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 118 | `tar` | debian | `interpreter_parser` | 338 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 119 | `sed` | debian | `interpreter_parser` | 79 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 120 | `mate-desktop` | debian | `desktop_c_lib` | 153 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 121 | `cups-filters` | raspi | `desktop_c_lib` | 799 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 122 | `sphinxbase` | debian | `dsp_codec_compress` | 221 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 123 | `dbus-python` | debian | `general_c_small` | 62 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 124 | `libpipeline` | debian | `general_c_small` | 40 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 125 | `gobject-introspection` | debian | `desktop_c_lib` | 304 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 126 | `raptor2` | debian | `interpreter_parser` | 229 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 127 | `packagekit` | mint | `desktop_c_lib` | 739 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `none_skip_pgo` |
| 128 | `flac` | debian | `dsp_codec_compress` | 466 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 129 | `diffutils` | debian | `interpreter_parser` | 204 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 130 | `nautilus` | debian | `desktop_c_lib` | 767 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 131 | `libsoup2.4` | debian | `desktop_c_lib` | 365 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 132 | `aspell` | debian | `cpp_heavyweight` | 560 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 133 | `btop` | debian | `cpp_heavyweight` | 842 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 134 | `v4l-utils` | debian | `desktop_c_lib` | 2382 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 135 | `libjpeg-turbo` | debian | `dsp_codec_compress` | 728 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 136 | `slang2` | debian | `desktop_c_lib` | 1704 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 137 | `libunwind` | debian | `desktop_c_lib` | 122 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto` | `gcc_partial_pgo` + `ipapta` |
| 138 | `libblockdev` | debian | `desktop_c_lib` | 373 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 139 | `opus` | debian | `dsp_codec_compress` | 325 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 140 | `libmbim` | debian | `desktop_c_lib` | 638 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 141 | `zvbi` | debian | `general_c_small` | 543 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 142 | `libsndfile` | debian | `dsp_codec_compress` | 424 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 143 | `metacity` | debian | `desktop_c_lib` | 381 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 144 | `pango1.0` | debian | `desktop_c_lib` | 346 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 145 | `libtasn1-6` | debian | `interpreter_parser` | 60 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 146 | `btrfs-progs` | debian | `desktop_c_lib` | 2737 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** |
| 147 | `rust-zram-generator` | debian | `rust_hybrid` | 460 | `stock_a76`, `rust_fatlto_a76`, `clang_o2_thinlto_rustfat` | `rust_pgo_llvm19` + **`bolt22`** |
| 148 | `libxt` | debian | `general_c_small` | 262 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 149 | `cdrdao` | debian | `cpp_heavyweight` | 1322 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 150 | `libbluray` | debian | `general_c_small` | 206 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 151 | `evolution-ews` | debian | `desktop_c_lib` | 986 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 152 | `openjpeg2` | debian | `dsp_codec_compress` | 575 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 153 | `gnome-calendar` | mint | `desktop_c_lib` | 295 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 154 | `cjs` | mint | `cpp_heavyweight` | 647 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 155 | `brotli` | debian | `dsp_codec_compress` | 585 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 156 | `clutter-gst-3.0` | debian | `general_c_small` | 72 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 157 | `libtheora` | debian | `dsp_codec_compress` | 387 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 158 | `libgtop2` | debian | `general_c_small` | 42 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 159 | `yyjson` | debian | `interpreter_parser` | 153 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 160 | `ntfs-3g` | debian | `general_c_small` | 828 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 161 | `libevent` | debian | `desktop_c_lib` | 422 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 162 | `mpg123` | debian | `dsp_codec_compress` | 516 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 163 | `gawk` | debian | `interpreter_parser` | 587 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 164 | `tiff` | debian | `dsp_codec_compress` | 537 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 165 | `gdk-pixbuf` | debian | `desktop_c_lib` | 169 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 166 | `xed` | mint | `desktop_c_lib` | 333 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 167 | `libnma` | raspi | `desktop_c_lib` | 266 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 168 | `gnome-online-accounts` | debian | `desktop_c_lib` | 422 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 169 | `libmtp` | debian | `desktop_c_lib` | 218 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 170 | `libgsf` | debian | `general_c_small` | 145 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 171 | `libde265` | debian | `dsp_codec_compress` | 260 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 172 | `rsync` | debian | `desktop_c_lib` | 414 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 173 | `libsigc++-3.0` | debian | `cpp_heavyweight` | 14 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 174 | `libpaper` | debian | `general_c_small` | 10 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 175 | `vulkan-loader` | debian | `desktop_c_lib` | 307 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 176 | `jq` | debian | `interpreter_parser` | 247 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 177 | `libshout` | debian | `general_c_small` | 63 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 178 | `libinput` | raspi | `desktop_c_lib` | 565 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 179 | `chromaprint` | debian | `dsp_codec_compress` | 54 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 180 | `device-tree-compiler` | debian | `interpreter_parser` | 205 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 181 | `hunspell` | debian | `cpp_heavyweight` | 354 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 182 | `gnome-terminal` | mint | `desktop_c_lib` | 304 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 183 | `mate-menus` | debian | `general_c_small` | 44 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 184 | `gzip` | debian | `dsp_codec_compress` | 59 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 185 | `liburcu` | debian | `general_c_small` | 109 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 186 | `orc` | debian | `dsp_codec_compress` | 514 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 187 | `libthai` | debian | `general_c_small` | 15 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 188 | `pangomm2.48` | debian | `cpp_heavyweight` | 74 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 189 | `xawtv` | debian | `general_c_small` | 820 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 190 | `alsa-utils` | raspi | `desktop_c_lib` | 409 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 191 | `protobuf-c` | debian | `interpreter_parser` | 202 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 192 | `libwebp` | debian | `dsp_codec_compress` | 573 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 193 | `xviewer` | mint | `desktop_c_lib` | 223 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 194 | `libdc1394` | debian | `general_c_small` | 139 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 195 | `cairomm1.16` | debian | `cpp_heavyweight` | 53 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 196 | `libcdio-paranoia` | debian | `general_c_small` | 61 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 197 | `lame` | debian | `dsp_codec_compress` | 216 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 198 | `libusb-1.0` | debian | `desktop_c_lib` | 63 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 199 | `lzo2` | debian | `dsp_codec_compress` | 95 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 200 | `yelp` | debian | `desktop_c_lib` | 168 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 201 | `libnice` | debian | `desktop_c_lib` | 208 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 202 | `libcdio` | debian | `general_c_small` | 184 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 203 | `file` | debian | `interpreter_parser` | 114 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 204 | `librda` | debian | `general_c_small` | 2 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 205 | `libgee-0.8` | debian | `general_c_small` | 539 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 206 | `libpng1.6` | debian | `dsp_codec_compress` | 157 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 207 | `zimg` | debian | `general_c_small` | 216 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 208 | `speex` | debian | `dsp_codec_compress` | 78 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 209 | `libplacebo` | debian | `desktop_c_lib` | 5948 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 210 | `nghttp3` | debian | `desktop_c_lib` | 82 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 211 | `timeshift` | mint | `desktop_c_lib` | 714 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 212 | `mpv` | debian | `dsp_codec_compress` | 2566 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 213 | `libcap-ng` | debian | `general_c_small` | 42 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 214 | `mpclib3` | debian | `dsp_codec_compress` | 86 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 215 | `zlib` | debian | `dsp_codec_compress` | 109 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 216 | `cinnamon-control-center` | mint | `desktop_c_lib` | 299 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 217 | `libxklavier` | debian | `general_c_small` | 52 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 218 | `libepoxy` | debian | `desktop_c_lib` | 550 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 219 | `cinnamon-settings-daemon` | mint | `desktop_c_lib` | 322 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 220 | `libwnck3` | debian | `desktop_c_lib` | 148 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 221 | `pocketsphinx` | debian | `dsp_codec_compress` | 185 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 222 | `gpm` | debian | `general_c_small` | 125 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 223 | `xreader` | mint | `desktop_c_lib` | 608 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 224 | `celluloid` | debian | `general_c_small` | 186 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 225 | `xapp` | mint | `desktop_c_lib` | 156 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 226 | `file-roller` | mint | `desktop_c_lib` | 273 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 227 | `libexif` | debian | `general_c_small` | 72 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 228 | `libnftnl` | debian | `general_c_small` | 116 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 229 | `jansson` | debian | `interpreter_parser` | 36 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 230 | `libmspack` | debian | `dsp_codec_compress` | 50 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 231 | `libtimezonemap` | debian | `general_c_small` | 16 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 232 | `libxslt` | debian | `interpreter_parser` | 213 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 233 | `network-manager-applet` | debian | `general_c_small` | 308 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 234 | `popt` | debian | `desktop_c_lib` | 29 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 235 | `libchamplain` | debian | `general_c_small` | 147 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 236 | `libxmlb` | debian | `interpreter_parser` | 108 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 237 | `inotify-tools` | debian | `general_c_small` | 50 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 238 | `double-conversion` | debian | `cpp_heavyweight` | 47 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 239 | `libsamplerate` | debian | `dsp_codec_compress` | 16 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 240 | `pavucontrol` | debian | `cpp_heavyweight` | 200 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 241 | `gupnp` | debian | `desktop_c_lib` | 111 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 242 | `libgweather4` | debian | `general_c_small` | 79 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 243 | `libsigc++-2.0` | debian | `cpp_heavyweight` | 7 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 244 | `jbig2dec` | debian | `dsp_codec_compress` | 77 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 245 | `libyuv` | debian | `dsp_codec_compress` | 600 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 246 | `json-glib` | debian | `interpreter_parser` | 94 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 247 | `twolame` | debian | `dsp_codec_compress` | 59 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 248 | `ocl-icd` | debian | `general_c_small` | 40 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 249 | `snappy` | debian | `dsp_codec_compress` | 20 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 250 | `libogg` | debian | `dsp_codec_compress` | 10 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 251 | `qrencode` | debian | `general_c_small` | 37 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 252 | `fribidi` | debian | `general_c_small` | 18 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 253 | `slick-greeter` | mint | `desktop_c_lib` | 252 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 254 | `lsof` | debian | `general_c_small` | 221 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 255 | `html2text` | debian | `interpreter_parser` | 114 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 256 | `fstrm` | debian | `general_c_small` | 63 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 257 | `zenity` | debian | `desktop_c_lib` | 51 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 258 | `a52dec` | debian | `dsp_codec_compress` | 34 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 259 | `cinnamon-desktop` | mint | `desktop_c_lib` | 185 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 260 | `libnetfilter-conntrack` | debian | `general_c_small` | 57 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 261 | `speexdsp` | debian | `dsp_codec_compress` | 47 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 262 | `libbsd` | debian | `general_c_small` | 41 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 263 | `libdrm` | raspi | `desktop_c_lib` | 232 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 264 | `logrotate` | debian | `general_c_small` | 46 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 265 | `libavif` | debian | `dsp_codec_compress` | 451 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 266 | `pygobject` | debian | `general_c_small` | 201 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 267 | `farmhash` | debian | `general_c_small` | 10 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 268 | `mesa-demos` | debian | `general_c_small` | 467 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 269 | `libvorbis` | debian | `dsp_codec_compress` | 105 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 270 | `libxml++2.6` | debian | `cpp_heavyweight` | 92 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 271 | `msgraph` | debian | `general_c_small` | 46 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 272 | `libva` | debian | `desktop_c_lib` | 135 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 273 | `mawk` | debian | `interpreter_parser` | 116 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 274 | `librest` | debian | `general_c_small` | 54 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 275 | `libass` | debian | `dsp_codec_compress` | 151 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 276 | `baobab` | debian | `general_c_small` | 122 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 277 | `gtk-layer-shell` | raspi | `desktop_c_lib` | 107 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 278 | `pixman` | raspi | `dsp_codec_compress` | 493 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 279 | `libfido2` | debian | `general_c_small` | 205 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 280 | `libdatrie` | debian | `general_c_small` | 22 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 281 | `xdg-desktop-portal-gtk` | debian | `desktop_c_lib` | 224 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 282 | `gssdp` | debian | `desktop_c_lib` | 45 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 283 | `libunibreak` | debian | `general_c_small` | 7 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 284 | `geoclue-2.0` | debian | `general_c_small` | 249 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 285 | `gst-plugins-ugly1.0` | debian | `dsp_codec_compress` | 215 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 286 | `pangomm` | debian | `cpp_heavyweight` | 58 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 287 | `nemo-preview` | mint | `desktop_c_lib` | 26 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 288 | `libpwquality` | debian | `general_c_small` | 17 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 289 | `totem-pl-parser` | debian | `interpreter_parser` | 84 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 290 | `libao` | debian | `general_c_small` | 34 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 291 | `wlroots` | raspi | `desktop_c_lib` | 642 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 292 | `libva-utils` | debian | `general_c_small` | 9 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 293 | `lcms2` | debian | `dsp_codec_compress` | 300 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 294 | `libgudev` | debian | `general_c_small` | 16 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 295 | `ethtool` | debian | `general_c_small` | 257 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 296 | `libteam` | debian | `general_c_small` | 130 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 297 | `cifs-utils` | debian | `desktop_c_lib` | 81 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 298 | `shared-mime-info` | debian | `interpreter_parser` | 40 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 299 | `cairomm` | debian | `cpp_heavyweight` | 46 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 300 | `touchegg` | mint | `cpp_heavyweight` | 210 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 301 | `kmod` | raspi | `desktop_c_lib` | 165 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 302 | `openh264` | debian | `dsp_codec_compress` | 567 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 303 | `wavpack` | debian | `dsp_codec_compress` | 240 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 304 | `gst-libav1.0` | debian | `dsp_codec_compress` | 145 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 305 | `libdca` | debian | `dsp_codec_compress` | 47 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 306 | `xdg-dbus-proxy` | debian | `general_c_small` | 24 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 307 | `xserver-xorg-input-libinput` | debian | `general_c_small` | 40 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 308 | `rtkit` | debian | `general_c_small` | 30 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 309 | `plymouth` | debian | `desktop_c_lib` | 483 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 310 | `psmisc` | debian | `general_c_small` | 46 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 311 | `exif` | debian | `general_c_small` | 17 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 312 | `libltc` | debian | `general_c_small` | 10 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 313 | `xcb-util-image` | debian | `general_c_small` | 6 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 314 | `libxshmfence` | debian | `general_c_small` | 1 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 315 | `libsixel` | debian | `dsp_codec_compress` | 146 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 316 | `libvdpau` | debian | `general_c_small` | 45 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 317 | `libimobiledevice-glue` | debian | `general_c_small` | 38 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 318 | `atkmm1.6` | debian | `cpp_heavyweight` | 113 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 319 | `netplan.io` | raspi | `general_c_small` | 258 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 320 | `libcloudproviders` | debian | `general_c_small` | 38 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 321 | `libwacom` | debian | `desktop_c_lib` | 29 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 322 | `shaderc` | debian | `cpp_heavyweight` | 5651 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** |
| 323 | `rubberband` | debian | `dsp_codec_compress` | 1250 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 324 | `malcontent` | debian | `general_c_small` | 59 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 325 | `libmd` | debian | `general_c_small` | 32 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 326 | `libmaxminddb` | debian | `general_c_small` | 26 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 327 | `xdotool` | debian | `general_c_small` | 60 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 328 | `libmnl` | debian | `general_c_small` | 10 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 329 | `dosfstools` | debian | `general_c_small` | 94 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 330 | `babl` | debian | `dsp_codec_compress` | 334 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 331 | `dash` | debian | `interpreter_parser` | 82 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 332 | `lilv` | debian | `dsp_codec_compress` | 60 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 333 | `libglib-object-introspection-perl` | debian | `general_c_small` | 47 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 334 | `ossp-uuid` | debian | `general_c_small` | 21 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 335 | `wtmpdb` | debian | `general_c_small` | 20 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 336 | `libb2` | debian | `dsp_codec_compress` | 20 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 337 | `ffmpegthumbnailer` | debian | `general_c_small` | 127 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 338 | `glib-networking` | debian | `general_c_small` | 71 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 339 | `libgxps` | debian | `desktop_c_lib` | 105 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 340 | `gnome-disk-utility` | debian | `general_c_small` | 185 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 341 | `lz4` | debian | `dsp_codec_compress` | 176 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 342 | `cinnamon-screensaver` | mint | `desktop_c_lib` | 142 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 343 | `libgnomekbd` | debian | `general_c_small` | 45 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 344 | `hyphen` | debian | `general_c_small` | 10 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 345 | `libmanette` | debian | `general_c_small` | 35 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 346 | `libdeflate` | debian | `dsp_codec_compress` | 59 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 347 | `gdisk` | debian | `cpp_heavyweight` | 445 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 348 | `gupnp-igd` | debian | `desktop_c_lib` | 12 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 349 | `wayland` | raspi | `desktop_c_lib` | 88 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 350 | `libdecor-0` | debian | `general_c_small` | 50 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 351 | `dav1d` | debian | `dsp_codec_compress` | 545 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 352 | `libsoxr` | debian | `dsp_codec_compress` | 100 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 353 | `bzip2` | debian | `dsp_codec_compress` | 67 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 354 | `libproxy` | debian | `general_c_small` | 20 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 355 | `pcsc-lite` | debian | `general_c_small` | 106 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 356 | `libimagequant` | debian | `dsp_codec_compress` | 41 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 357 | `labwc` | raspi | `desktop_c_lib` | 268 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 358 | `xdg-desktop-portal-xapp` | mint | `desktop_c_lib` | 140 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 359 | `liblc3` | debian | `dsp_codec_compress` | 50 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 360 | `cinnamon-session` | mint | `desktop_c_lib` | 180 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 361 | `cinnamon-menus` | mint | `desktop_c_lib` | 63 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 362 | `xviewer-plugins` | mint | `desktop_c_lib` | 15 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 363 | `xenity` | mint | `desktop_c_lib` | 34 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 364 | `libinih` | debian | `general_c_small` | 18 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 365 | `libqrtr-glib` | debian | `general_c_small` | 14 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 366 | `gsound` | debian | `general_c_small` | 8 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 367 | `libglib-perl` | debian | `general_c_small` | 194 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 368 | `nemo-seahorse` | mint | `desktop_c_lib` | 37 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 369 | `xdg-desktop-portal-wlr` | debian | `general_c_small` | 56 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 370 | `usbutils` | debian | `general_c_small` | 62 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 371 | `libxml-parser-perl` | debian | `general_c_small` | 47 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 372 | `uchardet` | debian | `cpp_heavyweight` | 27 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 373 | `xxhash` | debian | `dsp_codec_compress` | 72 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 374 | `bubblewrap` | debian | `general_c_small` | 37 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 375 | `gnome-online-accounts-gtk` | mint | `desktop_c_lib` | 4 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 376 | `openfec` | debian | `dsp_codec_compress` | 69 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 377 | `librist` | debian | `dsp_codec_compress` | 142 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 378 | `nemo-share` | mint | `desktop_c_lib` | 14 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 379 | `iputils` | debian | `general_c_small` | 68 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 380 | `libsfdo` | debian | `general_c_small` | 42 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 381 | `zix` | debian | `general_c_small` | 25 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 382 | `nemo-filename-repairer` | mint | `desktop_c_lib` | 11 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 383 | `sane-airscan` | debian | `general_c_small` | 270 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 384 | `pyparted` | debian | `general_c_small` | 58 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 385 | `jbigkit` | debian | `dsp_codec_compress` | 45 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 386 | `libliftoff` | raspi | `desktop_c_lib` | 15 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 387 | `nemo-image-converter` | mint | `desktop_c_lib` | 8 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 388 | `sratom` | debian | `dsp_codec_compress` | 18 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 389 | `webp-pixbuf-loader` | debian | `general_c_small` | 7 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 390 | `seatd` | debian | `general_c_small` | 58 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 391 | `nemo-python` | mint | `desktop_c_lib` | 9 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 392 | `nemo-fileroller` | mint | `desktop_c_lib` | 2 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 393 | `libdisplay-info` | debian | `desktop_c_lib` | 114 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 394 | `serd` | debian | `dsp_codec_compress` | 68 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 395 | `gnome-screenshot` | mint | `desktop_c_lib` | 20 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 396 | `raqm` | debian | `general_c_small` | 12 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 397 | `libxcvt` | debian | `general_c_small` | 4 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 398 | `libcairo-perl` | debian | `general_c_small` | 132 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 399 | `yajl` | debian | `interpreter_parser` | 26 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 400 | `libavtp` | debian | `general_c_small` | 5 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 401 | `desktop-file-utils` | debian | `interpreter_parser` | 51 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 402 | `ed` | debian | `interpreter_parser` | 32 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 403 | `sord` | debian | `dsp_codec_compress` | 22 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 404 | `liblocale-gettext-perl` | debian | `general_c_small` | 6 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 405 | `libcairo-gobject-perl` | debian | `general_c_small` | 2 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 406 | `libhtml-parser-perl` | debian | `interpreter_parser` | 29 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 407 | `wayland-utils` | debian | `general_c_small` | 14 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 408 | `libtext-charwidth-perl` | debian | `general_c_small` | 2 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 409 | `fingwit` | mint | `desktop_c_lib` | 1 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 410 | `slurp` | debian | `general_c_small` | 11 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 411 | `libtext-iconv-perl` | debian | `general_c_small` | 6 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 412 | `libfile-fcntllock-perl` | debian | `general_c_small` | 2 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 413 | `mint-info` | mint | `desktop_c_lib` | 0 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
