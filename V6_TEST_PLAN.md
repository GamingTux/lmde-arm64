# LMDE 7 ARM64 (Pi 5) — Autotune v6 Per-Package Compiler Test Matrix

- **Generated:** 2026-12-27 14:49:34 UTC
- **Total Measurable Packages:** **397** (LPT-sorted; incl. newly added desktop targets: `gst-plugins-bad1.0`, `gtk4`, `apt`, `btrfs-progs`, `fontconfig`, `rust-rav1e`, `imagemagick`, `xauth`)
- **BOLT-22 Post-Link Targets (Top 7 I-Cache Monsters):** `bash`, `icu`, `mozjs128`, `perl`, `python3.13`, `sqlite3`, `vim`
- **Global v6 Baseline Upgrades:** Zero-risk `stock_a76` now ships RELR (`-Wl,-z,pack-relative-relocs`), `-Wl,-O1`, and exact BCM2712 cache params (`--param l1-cache-size=64 --param l1-cache-line-size=64 --param l2-cache-size=512`); `ld.lld` + `--icf=safe` on ALL Clang builds, fixed `-Wl,-mllvm,-split-machine-functions` + Ext-TSP on Clang PGO, `-fprofile-partial-training` on GCC PGO, Interleaved A/B/C Shootout.

## Archetype Breakdown

| Archetype | Packages | Tailored v6 Strategy |
| :--- | ---: | :--- |
| `desktop_c_lib` | 115 | `-Wl,-Bsymbolic-non-weak-functions` / `-Bsymbolic-functions` + RELR + compact `-O2` (`very-cheap` vec) + Clang Ext-TSP PGO |
| `dsp_codec_compress` | 82 | GCC `-O3` LTO (`-flto-partition=one` ≤2MB, selective `-funroll-loops`, DSP-math) vs Clang `-O3` ThinLTO |
| `general_c_small` | 115 | `stock_a76` + RELR vs GCC `-O2/-O3` LTO (`part1`) vs Clang ThinLTO |
| `interpreter_parser` | 47 | Clang Thin/Full-LTO + Split-PGO + Ext-TSP + MFS (+ `llvm-bolt-22` on Top-7 > 1.5 MB incl. `python3.13`/`perl`) |
| `cpp_heavyweight` | 36 | Clang `-fwhole-program-vtables` + `--icf=safe` + `-Bsymbolic-non-weak-functions` + Ext-TSP PGO (+ BOLT on `mozjs128`/`icu`) |
| `rust_hybrid` | 2 | `CARGO_PROFILE_RELEASE_LTO=fat` + `CODEGEN_UNITS=1` + `target-cpu=cortex-a76` + Rust 2-Pass PGO (`llvm-profdata-19`) |

## Complete Per-Package Test Matrix

| # | Package | Origin | Archetype | `.text` KB | Phase-1 Tailored Candidates | PGO / BOLT Stage |
| ---: | :--- | :--- | :--- | ---: | :--- | :--- |
| 1 | `python3.13` | debian | `interpreter_parser` | 7621 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym` | `upstream_pgo_stock_a76` + **`bolt22`** |
| 2 | `imagemagick` | debian | `dsp_codec_compress` | 8820 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` |
| 3 | `mozjs128` | debian | `cpp_heavyweight` | 12886 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** |
| 4 | `warpinator` | mint | `desktop_c_lib` | 6284 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `none_skip_pgo` |
| 5 | `transmission` | mint | `cpp_heavyweight` | 10016 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `none_skip_pgo` |
| 6 | `mkvtoolnix` | debian | `cpp_heavyweight` | 12059 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` |
| 7 | `gtk4` | debian | `desktop_c_lib` | 193824 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` |
| 8 | `vim` | debian | `interpreter_parser` | 13044 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** |
| 9 | `ffmpeg` | raspi | `dsp_codec_compress` | 22092 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll` | `gcc_partial_pgo` |
| 10 | `sane-backends` | debian | `desktop_c_lib` | 6807 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 11 | `vte2.91` | debian | `cpp_heavyweight` | 945 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` |
| 12 | `gettext` | debian | `interpreter_parser` | 1553 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 13 | `gtk+3.0` | raspi | `desktop_c_lib` | 4624 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` |
| 14 | `perl` | debian | `interpreter_parser` | 13222 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym` | `gcc_partial_pgo` + **`bolt22`** |
| 15 | `7zip` | debian | `dsp_codec_compress` | 6313 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll` | `gcc_partial_pgo` |
| 16 | `glib2.0` | debian | `desktop_c_lib` | 6394 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 17 | `poppler` | debian | `cpp_heavyweight` | 2626 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` |
| 18 | `libadwaita-1` | mint | `desktop_c_lib` | 759 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 19 | `spirv-tools` | debian | `cpp_heavyweight` | 11534 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` |
| 20 | `evolution-data-server` | debian | `desktop_c_lib` | 4768 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 21 | `icu` | debian | `cpp_heavyweight` | 3394 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** |
| 22 | `harfbuzz` | debian | `cpp_heavyweight` | 2209 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` |
| 23 | `qpdf` | debian | `cpp_heavyweight` | 2219 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` |
| 24 | `gimp` | debian | `dsp_codec_compress` | 9337 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll` | `gcc_partial_pgo` |
| 25 | `librsvg` | debian | `rust_hybrid` | 6233 | `stock_a76`, `rust_fatlto_a76`, `clang_o2_thinlto_rustfat` | `rust_pgo_llvm19` |
| 26 | `sqlite3` | debian | `interpreter_parser` | 8282 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** |
| 27 | `gst-plugins-bad1.0` | raspi | `dsp_codec_compress` | 6741 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` |
| 28 | `bash` | debian | `interpreter_parser` | 2512 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** |
| 29 | `git` | debian | `interpreter_parser` | 24072 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` |
| 30 | `rust-rav1e` | debian | `rust_hybrid` | 3937 | `stock_a76`, `rust_fatlto_a76` | `rust_pgo_llvm19` |
| 31 | `ghostscript` | debian | `interpreter_parser` | 4066 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 32 | `fftw3` | debian | `dsp_codec_compress` | 3318 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_dsp`, `gcc_o3_lto_unroll_dsp` | `gcc_partial_pgo` |
| 33 | `glibmm2.68` | debian | `cpp_heavyweight` | 1190 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` |
| 34 | `zsh` | debian | `interpreter_parser` | 2924 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym` | `gcc_partial_pgo` |
| 35 | `libunistring` | debian | `desktop_c_lib` | 247 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 36 | `gst-plugins-base1.0` | raspi | `dsp_codec_compress` | 3261 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` |
| 37 | `libidn2` | debian | `desktop_c_lib` | 40 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 38 | `aom` | debian | `dsp_codec_compress` | 3411 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` |
| 39 | `muffin` | mint | `desktop_c_lib` | 1880 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `none_skip_pgo` |
| 40 | `lua5.4` | debian | `interpreter_parser` | 691 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 41 | `libxcb` | debian | `desktop_c_lib` | 337 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 42 | `svt-av1` | debian | `dsp_codec_compress` | 3214 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` |
| 43 | `libx11` | debian | `desktop_c_lib` | 563 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 44 | `libsdl2` | debian | `desktop_c_lib` | 2322 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` |
| 45 | `gst-plugins-good1.0` | debian | `dsp_codec_compress` | 3871 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` |
| 46 | `appstream` | debian | `interpreter_parser` | 881 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 47 | `glibmm2.4` | debian | `cpp_heavyweight` | 1088 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 48 | `x265` | debian | `dsp_codec_compress` | 7634 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll` | `gcc_partial_pgo` |
| 49 | `libidn` | debian | `desktop_c_lib` | 30 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 50 | `srt` | debian | `cpp_heavyweight` | 3652 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` |
| 51 | `man-db` | debian | `general_c_small` | 377 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 52 | `nano` | debian | `interpreter_parser` | 260 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 53 | `exempi` | debian | `cpp_heavyweight` | 1204 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 54 | `jpeg-xl` | debian | `dsp_codec_compress` | 37099 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` |
| 55 | `apt` | debian | `cpp_heavyweight` | 3007 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` |
| 56 | `gnome-calendar` | mint | `desktop_c_lib` | 295 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 57 | `libical3` | debian | `desktop_c_lib` | 506 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 58 | `mate-panel` | debian | `desktop_c_lib` | 616 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 59 | `lxml` | debian | `interpreter_parser` | 2299 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 60 | `pix` | mint | `desktop_c_lib` | 1492 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 61 | `libvpx` | debian | `dsp_codec_compress` | 3151 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` |
| 62 | `nghttp2` | debian | `desktop_c_lib` | 1330 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 63 | `gegl` | debian | `dsp_codec_compress` | 1983 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` |
| 64 | `fontconfig` | debian | `desktop_c_lib` | 188 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 65 | `libadapta-1` | mint | `desktop_c_lib` | 650 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 66 | `spandsp` | debian | `dsp_codec_compress` | 349 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 67 | `glslang` | debian | `cpp_heavyweight` | 5812 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` |
| 68 | `coreutils` | debian | `interpreter_parser` | 3584 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` |
| 69 | `zeromq3` | debian | `cpp_heavyweight` | 490 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 70 | `libzstd` | debian | `dsp_codec_compress` | 2124 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` |
| 71 | `gnome-themes-extra` | debian | `general_c_small` | 2 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 72 | `libgphoto2` | debian | `desktop_c_lib` | 930 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 73 | `findutils` | debian | `interpreter_parser` | 258 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 74 | `fcitx` | mint | `desktop_c_lib` | 685 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 75 | `pcre2` | debian | `interpreter_parser` | 1270 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 76 | `nemo` | mint | `desktop_c_lib` | 2112 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 77 | `libxml2` | debian | `interpreter_parser` | 1379 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + `ipapta` |
| 78 | `btrfs-progs` | debian | `desktop_c_lib` | 2737 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 79 | `libplist` | debian | `desktop_c_lib` | 294 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 80 | `libnvme` | debian | `desktop_c_lib` | 245 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 81 | `tar` | debian | `interpreter_parser` | 338 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 82 | `pulseaudio` | raspi | `desktop_c_lib` | 2240 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 83 | `v4l-utils` | debian | `desktop_c_lib` | 2382 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 84 | `dpkg` | debian | `interpreter_parser` | 842 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 85 | `cinnamon` | mint | `desktop_c_lib` | 422 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `none_skip_pgo` |
| 86 | `kbd` | debian | `general_c_small` | 213 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 87 | `zbar` | debian | `dsp_codec_compress` | 329 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 88 | `libblockdev` | debian | `desktop_c_lib` | 373 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 89 | `opus` | debian | `dsp_codec_compress` | 325 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 90 | `xz-utils` | debian | `dsp_codec_compress` | 210 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 91 | `cairo` | raspi | `desktop_c_lib` | 976 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 92 | `metacity` | debian | `desktop_c_lib` | 381 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 93 | `groff` | debian | `interpreter_parser` | 1708 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 94 | `libgav1` | debian | `dsp_codec_compress` | 939 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 95 | `mpfr4` | debian | `dsp_codec_compress` | 502 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 96 | `packagekit` | mint | `desktop_c_lib` | 694 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `none_skip_pgo` |
| 97 | `brotli` | debian | `dsp_codec_compress` | 585 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 98 | `webrtc-audio-processing` | debian | `dsp_codec_compress` | 657 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 99 | `cpio` | debian | `interpreter_parser` | 162 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 100 | `cjs` | mint | `cpp_heavyweight` | 586 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 101 | `gmp` | debian | `dsp_codec_compress` | 364 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll` | `gcc_partial_pgo` + `ipapta` |
| 102 | `cups-filters` | raspi | `desktop_c_lib` | 799 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 103 | `gawk` | debian | `interpreter_parser` | 587 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + `ipapta` |
| 104 | `grep` | debian | `interpreter_parser` | 139 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + `ipapta` |
| 105 | `sed` | debian | `interpreter_parser` | 79 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + `ipapta` |
| 106 | `libgdata` | debian | `desktop_c_lib` | 1002 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 107 | `ngtcp2` | debian | `desktop_c_lib` | 422 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 108 | `nautilus` | debian | `desktop_c_lib` | 767 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 109 | `sphinxbase` | debian | `dsp_codec_compress` | 221 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 110 | `pthreadpool` | debian | `general_c_small` | 51 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 111 | `pocketsphinx` | debian | `dsp_codec_compress` | 185 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 112 | `libsoup2.4` | debian | `desktop_c_lib` | 641 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 113 | `libmbim` | debian | `desktop_c_lib` | 638 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 114 | `libjpeg-turbo` | debian | `dsp_codec_compress` | 728 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 115 | `aspell` | debian | `cpp_heavyweight` | 560 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 116 | `hunspell` | debian | `cpp_heavyweight` | 354 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 117 | `expat` | debian | `interpreter_parser` | 247 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 118 | `zvbi` | debian | `general_c_small` | 543 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 119 | `gobject-introspection` | debian | `desktop_c_lib` | 304 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 120 | `slang2` | debian | `desktop_c_lib` | 1704 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 121 | `isl` | debian | `desktop_c_lib` | 1244 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 122 | `libbluray` | debian | `general_c_small` | 206 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 123 | `libinput` | raspi | `desktop_c_lib` | 565 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 124 | `evolution-ews` | debian | `desktop_c_lib` | 986 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 125 | `mate-menus` | debian | `general_c_small` | 44 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 126 | `babeltrace` | debian | `general_c_small` | 328 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 127 | `ntfs-3g` | debian | `general_c_small` | 828 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 128 | `liburcu` | debian | `general_c_small` | 109 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 129 | `libgtop2` | debian | `general_c_small` | 42 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 130 | `libarchive` | debian | `desktop_c_lib` | 599 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 131 | `protobuf-c` | debian | `interpreter_parser` | 202 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 132 | `cwidget` | debian | `cpp_heavyweight` | 680 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 133 | `cdrdao` | debian | `cpp_heavyweight` | 1322 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 134 | `libunwind` | debian | `desktop_c_lib` | 122 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto` | `gcc_partial_pgo` + `ipapta` |
| 135 | `xreader` | mint | `desktop_c_lib` | 605 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 136 | `xed` | mint | `desktop_c_lib` | 328 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 137 | `libxt` | debian | `general_c_small` | 262 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 138 | `freetype` | debian | `desktop_c_lib` | 1099 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 139 | `libwebp` | debian | `dsp_codec_compress` | 573 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 140 | `raptor2` | debian | `interpreter_parser` | 229 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 141 | `alsa-lib` | raspi | `desktop_c_lib` | 737 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 142 | `mjpegtools` | debian | `dsp_codec_compress` | 660 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 143 | `libtheora` | debian | `dsp_codec_compress` | 387 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 144 | `dbus-python` | debian | `general_c_small` | 63 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 145 | `gdk-pixbuf` | debian | `desktop_c_lib` | 289 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 146 | `libgpiod` | debian | `general_c_small` | 148 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 147 | `alsa-utils` | raspi | `desktop_c_lib` | 409 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 148 | `libnl3` | debian | `desktop_c_lib` | 507 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 149 | `clutter-gst-3.0` | debian | `general_c_small` | 72 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 150 | `gzip` | debian | `dsp_codec_compress` | 59 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 151 | `libpaper` | debian | `general_c_small` | 10 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 152 | `libnma` | raspi | `desktop_c_lib` | 266 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 153 | `libtasn1-6` | debian | `interpreter_parser` | 60 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 154 | `tiff` | debian | `dsp_codec_compress` | 537 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 155 | `xviewer` | mint | `desktop_c_lib` | 279 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 156 | `gnome-terminal` | mint | `desktop_c_lib` | 206 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 157 | `libmtp` | debian | `desktop_c_lib` | 218 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 158 | `libusb-1.0` | debian | `desktop_c_lib` | 63 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 159 | `mpv` | debian | `dsp_codec_compress` | 2566 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` |
| 160 | `libevent` | debian | `desktop_c_lib` | 422 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 161 | `patch` | debian | `interpreter_parser` | 102 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 162 | `x264` | debian | `dsp_codec_compress` | 1161 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll` | `gcc_partial_pgo` + `ipapta` |
| 163 | `gnome-online-accounts` | debian | `desktop_c_lib` | 422 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 164 | `timeshift` | mint | `desktop_c_lib` | 598 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 165 | `mate-desktop` | debian | `desktop_c_lib` | 153 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 166 | `rsync` | debian | `desktop_c_lib` | 414 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 167 | `pavucontrol` | debian | `cpp_heavyweight` | 200 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 168 | `vulkan-loader` | debian | `desktop_c_lib` | 307 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 169 | `diffutils` | debian | `interpreter_parser` | 204 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 170 | `libcdio-paranoia` | debian | `general_c_small` | 61 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 171 | `libpipeline` | debian | `general_c_small` | 40 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 172 | `file` | debian | `interpreter_parser` | 114 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 173 | `libsigc++-2.0` | debian | `cpp_heavyweight` | 7 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 174 | `libchamplain` | debian | `general_c_small` | 147 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 175 | `flac` | debian | `dsp_codec_compress` | 466 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 176 | `libsndfile` | debian | `dsp_codec_compress` | 424 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 177 | `zlib` | debian | `dsp_codec_compress` | 109 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 178 | `libplacebo` | debian | `desktop_c_lib` | 5948 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 179 | `libgsf` | debian | `general_c_small` | 145 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 180 | `pango1.0` | debian | `desktop_c_lib` | 487 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 181 | `cinnamon-settings-daemon` | mint | `desktop_c_lib` | 259 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 182 | `pangomm2.48` | debian | `cpp_heavyweight` | 74 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 183 | `btop` | debian | `cpp_heavyweight` | 842 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 184 | `openjpeg2` | debian | `dsp_codec_compress` | 575 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 185 | `libtimezonemap` | debian | `general_c_small` | 16 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 186 | `slick-greeter` | mint | `desktop_c_lib` | 224 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 187 | `libcdio` | debian | `general_c_small` | 184 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 188 | `yelp` | debian | `desktop_c_lib` | 168 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 189 | `libgweather4` | debian | `general_c_small` | 79 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 190 | `chromaprint` | debian | `dsp_codec_compress` | 54 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 191 | `mpclib3` | debian | `dsp_codec_compress` | 86 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 192 | `libthai` | debian | `general_c_small` | 15 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 193 | `orc` | debian | `dsp_codec_compress` | 514 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 194 | `cairomm1.16` | debian | `cpp_heavyweight` | 53 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 195 | `libxslt` | debian | `interpreter_parser` | 213 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 196 | `libpng1.6` | debian | `dsp_codec_compress` | 157 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 197 | `lzo2` | debian | `dsp_codec_compress` | 95 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 198 | `xawtv` | debian | `general_c_small` | 820 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 199 | `file-roller` | mint | `desktop_c_lib` | 266 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 200 | `yyjson` | debian | `interpreter_parser` | 153 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 201 | `libnice` | debian | `desktop_c_lib` | 208 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 202 | `libdatrie` | debian | `general_c_small` | 22 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 203 | `xapp` | mint | `desktop_c_lib` | 151 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 204 | `libexif` | debian | `general_c_small` | 72 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 205 | `librda` | debian | `general_c_small` | 2 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 206 | `libgee-0.8` | debian | `general_c_small` | 539 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 207 | `libwnck3` | debian | `desktop_c_lib` | 148 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 208 | `network-manager-applet` | debian | `general_c_small` | 308 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 209 | `jq` | debian | `interpreter_parser` | 247 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + `ipapta` |
| 210 | `celluloid` | debian | `general_c_small` | 186 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 211 | `touchegg` | mint | `cpp_heavyweight` | 166 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 212 | `mpg123` | debian | `dsp_codec_compress` | 516 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 213 | `libdc1394` | debian | `general_c_small` | 139 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 214 | `inotify-tools` | debian | `general_c_small` | 50 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 215 | `libvorbis` | debian | `dsp_codec_compress` | 105 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 216 | `libxklavier` | debian | `general_c_small` | 52 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 217 | `jansson` | debian | `interpreter_parser` | 36 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 218 | `speex` | debian | `dsp_codec_compress` | 78 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 219 | `pangomm` | debian | `cpp_heavyweight` | 58 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 220 | `libepoxy` | debian | `desktop_c_lib` | 550 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 221 | `libfido2` | debian | `general_c_small` | 205 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 222 | `gtk-layer-shell` | raspi | `desktop_c_lib` | 107 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 223 | `gpm` | debian | `general_c_small` | 125 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 224 | `lame` | debian | `dsp_codec_compress` | 216 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 225 | `zenity` | debian | `desktop_c_lib` | 51 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 226 | `geoclue-2.0` | debian | `general_c_small` | 304 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 227 | `libcap-ng` | debian | `general_c_small` | 42 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 228 | `libsigc++-3.0` | debian | `cpp_heavyweight` | 14 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 229 | `shaderc` | debian | `cpp_heavyweight` | 5651 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` |
| 230 | `libass` | debian | `dsp_codec_compress` | 151 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 231 | `libshout` | debian | `general_c_small` | 63 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 232 | `libxmlb` | debian | `interpreter_parser` | 283 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 233 | `device-tree-compiler` | debian | `interpreter_parser` | 205 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 234 | `kmod` | raspi | `desktop_c_lib` | 165 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 235 | `libmspack` | debian | `dsp_codec_compress` | 50 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 236 | `libva-utils` | debian | `general_c_small` | 9 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 237 | `plymouth` | debian | `desktop_c_lib` | 483 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 238 | `popt` | debian | `desktop_c_lib` | 29 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 239 | `openh264` | debian | `dsp_codec_compress` | 567 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 240 | `nghttp3` | debian | `desktop_c_lib` | 82 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 241 | `libnetfilter-conntrack` | debian | `general_c_small` | 57 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 242 | `cinnamon-control-center` | mint | `desktop_c_lib` | 294 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 243 | `libbsd` | debian | `general_c_small` | 41 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 244 | `libnftnl` | debian | `general_c_small` | 116 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 245 | `atkmm1.6` | debian | `cpp_heavyweight` | 113 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 246 | `speexdsp` | debian | `dsp_codec_compress` | 47 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 247 | `gst-plugins-ugly1.0` | debian | `dsp_codec_compress` | 215 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 248 | `wavpack` | debian | `dsp_codec_compress` | 240 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 249 | `pixman` | raspi | `dsp_codec_compress` | 493 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 250 | `cifs-utils` | debian | `desktop_c_lib` | 81 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 251 | `malcontent` | debian | `general_c_small` | 59 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 252 | `psmisc` | debian | `general_c_small` | 46 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 253 | `libpwquality` | debian | `general_c_small` | 17 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 254 | `rubberband` | debian | `dsp_codec_compress` | 1250 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 255 | `xserver-xorg-input-libinput` | debian | `general_c_small` | 40 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 256 | `qrencode` | debian | `general_c_small` | 37 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 257 | `lsof` | debian | `general_c_small` | 221 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 258 | `jbig2dec` | debian | `dsp_codec_compress` | 77 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 259 | `logrotate` | debian | `general_c_small` | 46 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 260 | `twolame` | debian | `dsp_codec_compress` | 59 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 261 | `librest` | debian | `general_c_small` | 54 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 262 | `libimobiledevice-glue` | debian | `general_c_small` | 38 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 263 | `fribidi` | debian | `general_c_small` | 18 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 264 | `exif` | debian | `general_c_small` | 17 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 265 | `xcb-util-image` | debian | `general_c_small` | 6 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 266 | `html2text` | debian | `interpreter_parser` | 114 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 267 | `ocl-icd` | debian | `general_c_small` | 40 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 268 | `libsixel` | debian | `dsp_codec_compress` | 146 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 269 | `nemo-preview` | mint | `desktop_c_lib` | 25 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 270 | `libogg` | debian | `dsp_codec_compress` | 10 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 271 | `babl` | debian | `dsp_codec_compress` | 334 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 272 | `a52dec` | debian | `dsp_codec_compress` | 34 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 273 | `farmhash` | debian | `general_c_small` | 10 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 274 | `libva` | debian | `desktop_c_lib` | 135 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 275 | `libmd` | debian | `general_c_small` | 32 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 276 | `lcms2` | debian | `dsp_codec_compress` | 300 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 277 | `cinnamon-menus` | mint | `desktop_c_lib` | 86 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 278 | `msgraph` | debian | `general_c_small` | 46 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 279 | `libunibreak` | debian | `general_c_small` | 7 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 280 | `baobab` | debian | `general_c_small` | 122 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 281 | `shared-mime-info` | debian | `interpreter_parser` | 40 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 282 | `mesa-demos` | debian | `general_c_small` | 467 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 283 | `libgudev` | debian | `general_c_small` | 16 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 284 | `libgxps` | debian | `desktop_c_lib` | 105 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 285 | `libxml++2.6` | debian | `cpp_heavyweight` | 92 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 286 | `totem-pl-parser` | debian | `interpreter_parser` | 84 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 287 | `fstrm` | debian | `general_c_small` | 63 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 288 | `wlroots` | raspi | `desktop_c_lib` | 642 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 289 | `double-conversion` | debian | `cpp_heavyweight` | 47 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 290 | `ethtool` | debian | `general_c_small` | 257 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 291 | `gssdp` | debian | `desktop_c_lib` | 45 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 292 | `libb2` | debian | `dsp_codec_compress` | 20 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 293 | `cinnamon-desktop` | mint | `desktop_c_lib` | 183 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 294 | `libsamplerate` | debian | `dsp_codec_compress` | 16 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 295 | `libgnomekbd` | debian | `general_c_small` | 45 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 296 | `libao` | debian | `general_c_small` | 34 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 297 | `netplan.io` | raspi | `general_c_small` | 258 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 298 | `libdecor-0` | debian | `general_c_small` | 67 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 299 | `libteam` | debian | `general_c_small` | 130 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 300 | `gupnp` | debian | `desktop_c_lib` | 111 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 301 | `libdca` | debian | `dsp_codec_compress` | 47 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 302 | `libvdpau` | debian | `general_c_small` | 45 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 303 | `xauth` | debian | `desktop_c_lib` | 19 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 304 | `json-glib` | debian | `interpreter_parser` | 94 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 305 | `bzip2` | debian | `dsp_codec_compress` | 67 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 306 | `labwc` | raspi | `desktop_c_lib` | 268 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 307 | `libxshmfence` | debian | `general_c_small` | 1 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 308 | `cinnamon-screensaver` | mint | `desktop_c_lib` | 135 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 309 | `rtkit` | debian | `general_c_small` | 30 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 310 | `ossp-uuid` | debian | `general_c_small` | 21 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 311 | `libltc` | debian | `general_c_small` | 10 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 312 | `gsound` | debian | `general_c_small` | 8 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 313 | `libcloudproviders` | debian | `general_c_small` | 38 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 314 | `snappy` | debian | `dsp_codec_compress` | 20 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 315 | `dosfstools` | debian | `general_c_small` | 94 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 316 | `libmaxminddb` | debian | `general_c_small` | 26 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 317 | `libdrm` | raspi | `desktop_c_lib` | 356 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 318 | `glib-networking` | debian | `general_c_small` | 175 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 319 | `wtmpdb` | debian | `general_c_small` | 20 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 320 | `libqrtr-glib` | debian | `general_c_small` | 14 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 321 | `gnome-disk-utility` | debian | `general_c_small` | 185 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 322 | `libmnl` | debian | `general_c_small` | 10 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 323 | `libglib-perl` | debian | `general_c_small` | 194 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 324 | `mawk` | debian | `interpreter_parser` | 116 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 325 | `libglib-object-introspection-perl` | debian | `general_c_small` | 47 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 326 | `lz4` | debian | `dsp_codec_compress` | 176 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 327 | `dash` | debian | `interpreter_parser` | 82 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + `ipapta` |
| 328 | `cairomm` | debian | `cpp_heavyweight` | 46 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 329 | `gnome-screenshot` | mint | `desktop_c_lib` | 18 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 330 | `nemo-seahorse` | mint | `desktop_c_lib` | 34 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 331 | `xenity` | mint | `desktop_c_lib` | 34 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 332 | `cinnamon-session` | mint | `desktop_c_lib` | 135 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 333 | `xdg-dbus-proxy` | debian | `general_c_small` | 35 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 334 | `xdg-desktop-portal-gtk` | debian | `desktop_c_lib` | 224 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 335 | `wayland` | raspi | `desktop_c_lib` | 88 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 336 | `libimagequant` | debian | `dsp_codec_compress` | 41 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `gcc_o3_lto_unroll_dsp` | `gcc_partial_pgo` + `ipapta` |
| 337 | `libmanette` | debian | `general_c_small` | 35 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 338 | `zix` | debian | `general_c_small` | 25 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 339 | `gupnp-igd` | debian | `desktop_c_lib` | 12 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 340 | `hyphen` | debian | `general_c_small` | 10 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 341 | `gst-libav1.0` | debian | `dsp_codec_compress` | 145 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 342 | `libsoxr` | debian | `dsp_codec_compress` | 100 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 343 | `iputils` | debian | `general_c_small` | 68 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 344 | `pyparted` | debian | `general_c_small` | 58 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 345 | `librist` | debian | `dsp_codec_compress` | 142 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 346 | `libwacom` | debian | `desktop_c_lib` | 29 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 347 | `nemo-python` | mint | `desktop_c_lib` | 9 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 348 | `pcsc-lite` | debian | `general_c_small` | 106 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 349 | `liblc3` | debian | `dsp_codec_compress` | 50 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 350 | `libproxy` | debian | `general_c_small` | 20 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 351 | `sane-airscan` | debian | `general_c_small` | 270 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 352 | `libdisplay-info` | debian | `desktop_c_lib` | 114 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 353 | `xdotool` | debian | `general_c_small` | 60 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 354 | `dav1d` | debian | `dsp_codec_compress` | 545 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 355 | `lilv` | debian | `dsp_codec_compress` | 60 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 356 | `usbutils` | debian | `general_c_small` | 62 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 357 | `libinih` | debian | `general_c_small` | 18 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 358 | `xdg-desktop-portal-xapp` | mint | `desktop_c_lib` | 68 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 359 | `seatd` | debian | `general_c_small` | 58 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 360 | `raqm` | debian | `general_c_small` | 12 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 361 | `libxml-parser-perl` | debian | `general_c_small` | 47 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 362 | `uchardet` | debian | `cpp_heavyweight` | 27 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 363 | `xxhash` | debian | `dsp_codec_compress` | 72 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 364 | `libdeflate` | debian | `dsp_codec_compress` | 59 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 365 | `libcairo-perl` | debian | `general_c_small` | 132 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 366 | `openfec` | debian | `dsp_codec_compress` | 69 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 367 | `jbigkit` | debian | `dsp_codec_compress` | 45 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 368 | `yajl` | debian | `interpreter_parser` | 26 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 369 | `sord` | debian | `dsp_codec_compress` | 22 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 370 | `gdisk` | debian | `cpp_heavyweight` | 445 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 371 | `desktop-file-utils` | debian | `interpreter_parser` | 51 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 372 | `xviewer-plugins` | mint | `desktop_c_lib` | 14 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 373 | `fingwit` | mint | `desktop_c_lib` | 1 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 374 | `libsfdo` | debian | `general_c_small` | 42 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 375 | `serd` | debian | `dsp_codec_compress` | 68 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 376 | `libhtml-parser-perl` | debian | `interpreter_parser` | 29 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 377 | `sratom` | debian | `dsp_codec_compress` | 18 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 378 | `libliftoff` | raspi | `desktop_c_lib` | 15 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 379 | `webp-pixbuf-loader` | debian | `general_c_small` | 7 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 380 | `wayland-utils` | debian | `general_c_small` | 14 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 381 | `gnome-online-accounts-gtk` | mint | `desktop_c_lib` | 4 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 382 | `xdg-desktop-portal-wlr` | debian | `general_c_small` | 56 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 383 | `bubblewrap` | debian | `general_c_small` | 37 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 384 | `nemo-share` | mint | `desktop_c_lib` | 14 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 385 | `libavtp` | debian | `general_c_small` | 5 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 386 | `libxcvt` | debian | `general_c_small` | 4 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 387 | `nemo-filename-repairer` | mint | `desktop_c_lib` | 10 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 388 | `ed` | debian | `interpreter_parser` | 32 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 389 | `nemo-image-converter` | mint | `desktop_c_lib` | 8 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 390 | `liblocale-gettext-perl` | debian | `general_c_small` | 6 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 391 | `libfile-fcntllock-perl` | debian | `general_c_small` | 2 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 392 | `libcairo-gobject-perl` | debian | `general_c_small` | 2 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 393 | `libtext-iconv-perl` | debian | `general_c_small` | 6 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 394 | `nemo-fileroller` | mint | `desktop_c_lib` | 2 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 395 | `libtext-charwidth-perl` | debian | `general_c_small` | 2 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 396 | `slurp` | debian | `general_c_small` | 11 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 397 | `mint-info` | mint | `desktop_c_lib` | 0 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
