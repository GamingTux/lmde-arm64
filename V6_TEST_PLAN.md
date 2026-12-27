# LMDE 7 ARM64 (Pi 5) — Autotune v6 Per-Package Compiler Test Matrix

- **Generated:** 2026-12-27 19:50:39 UTC
- **Total Measurable Packages:** **397** (LPT-sorted; incl. newly added desktop targets: `gst-plugins-bad1.0`, `gtk4`, `apt`, `btrfs-progs`, `fontconfig`, `rust-rav1e`, `imagemagick`, `xauth`)
- **BOLT-22 Post-Link Targets (All custom-bench ELFs >= 256 KB, shootout-gated):** 66 Pakete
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
| 1 | `python3.13` | debian | `interpreter_parser` | 7614 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym` | `upstream_pgo_stock_a76` + **`bolt22`** |
| 2 | `warpinator` | mint | `desktop_c_lib` | 9210 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `none_skip_pgo` |
| 3 | `imagemagick` | debian | `dsp_codec_compress` | 8820 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 4 | `mozjs128` | debian | `cpp_heavyweight` | 12886 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** |
| 5 | `ffmpeg` | raspi | `dsp_codec_compress` | 22092 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll` | `gcc_partial_pgo` + **`bolt22`** |
| 6 | `gtk4` | debian | `desktop_c_lib` | 193824 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 7 | `sane-backends` | debian | `desktop_c_lib` | 6807 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 8 | `mkvtoolnix` | debian | `cpp_heavyweight` | 12059 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** |
| 9 | `transmission` | mint | `cpp_heavyweight` | 18666 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `none_skip_pgo` |
| 10 | `poppler` | debian | `cpp_heavyweight` | 2626 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** |
| 11 | `perl` | debian | `interpreter_parser` | 6444 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym` | `gcc_partial_pgo` + **`bolt22`** |
| 12 | `librsvg` | debian | `rust_hybrid` | 6233 | `stock_a76`, `rust_fatlto_a76`, `clang_o2_thinlto_rustfat` | `rust_pgo_llvm19` + **`bolt22`** |
| 13 | `gettext` | debian | `interpreter_parser` | 1553 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 14 | `glib2.0` | debian | `desktop_c_lib` | 2587 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** |
| 15 | `vim` | debian | `interpreter_parser` | 13044 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** |
| 16 | `gtk+3.0` | raspi | `desktop_c_lib` | 4624 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 17 | `gimp` | debian | `dsp_codec_compress` | 9337 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll` | `gcc_partial_pgo` |
| 18 | `vte2.91` | debian | `cpp_heavyweight` | 945 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` |
| 19 | `evolution-data-server` | debian | `desktop_c_lib` | 3890 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 20 | `fftw3` | debian | `dsp_codec_compress` | 3318 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_dsp`, `gcc_o3_lto_unroll_dsp` | `gcc_partial_pgo` + **`bolt22`** |
| 21 | `spirv-tools` | debian | `cpp_heavyweight` | 11534 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** |
| 22 | `ghostscript` | debian | `interpreter_parser` | 4066 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 23 | `7zip` | debian | `dsp_codec_compress` | 6313 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll` | `gcc_partial_pgo` + **`bolt22`** |
| 24 | `icu` | debian | `cpp_heavyweight` | 3394 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** |
| 25 | `harfbuzz` | debian | `cpp_heavyweight` | 2209 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** |
| 26 | `zsh` | debian | `interpreter_parser` | 2924 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym` | `gcc_partial_pgo` + **`bolt22`** |
| 27 | `qpdf` | debian | `cpp_heavyweight` | 2219 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** |
| 28 | `sqlite3` | debian | `interpreter_parser` | 8282 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** |
| 29 | `gst-plugins-bad1.0` | raspi | `dsp_codec_compress` | 6741 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 30 | `bash` | debian | `interpreter_parser` | 2512 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** |
| 31 | `x265` | debian | `dsp_codec_compress` | 7634 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll` | `gcc_partial_pgo` + **`bolt22`** |
| 32 | `git` | debian | `interpreter_parser` | 24072 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** |
| 33 | `jpeg-xl` | debian | `dsp_codec_compress` | 37099 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` |
| 34 | `libunistring` | debian | `desktop_c_lib` | 247 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 35 | `libidn` | debian | `desktop_c_lib` | 30 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 36 | `aom` | debian | `dsp_codec_compress` | 3411 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 37 | `libidn2` | debian | `desktop_c_lib` | 40 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 38 | `libadwaita-1` | mint | `desktop_c_lib` | 951 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 39 | `rust-rav1e` | debian | `rust_hybrid` | 3937 | `stock_a76`, `rust_fatlto_a76` | `rust_pgo_llvm19` + **`bolt22`** |
| 40 | `lxml` | debian | `interpreter_parser` | 2299 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 41 | `lua5.4` | debian | `interpreter_parser` | 691 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 42 | `libsdl2` | debian | `desktop_c_lib` | 1130 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 43 | `gst-plugins-good1.0` | debian | `dsp_codec_compress` | 3871 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 44 | `muffin` | mint | `desktop_c_lib` | 1956 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `none_skip_pgo` |
| 45 | `apt` | debian | `cpp_heavyweight` | 3007 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + **`bolt22`** |
| 46 | `appstream` | debian | `interpreter_parser` | 881 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 47 | `coreutils` | debian | `interpreter_parser` | 3584 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** |
| 48 | `svt-av1` | debian | `dsp_codec_compress` | 3214 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 49 | `libxcb` | debian | `desktop_c_lib` | 337 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 50 | `libical3` | debian | `desktop_c_lib` | 506 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 51 | `libgdata` | debian | `desktop_c_lib` | 544 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 52 | `libxml2` | debian | `interpreter_parser` | 1379 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 53 | `glibmm2.68` | debian | `cpp_heavyweight` | 1190 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 54 | `exempi` | debian | `cpp_heavyweight` | 1204 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 55 | `man-db` | debian | `general_c_small` | 377 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 56 | `gst-plugins-base1.0` | raspi | `dsp_codec_compress` | 3261 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 57 | `gegl` | debian | `dsp_codec_compress` | 1983 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` |
| 58 | `libx11` | debian | `desktop_c_lib` | 563 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 59 | `glibmm2.4` | debian | `cpp_heavyweight` | 1088 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 60 | `gmp` | debian | `dsp_codec_compress` | 364 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll` | `gcc_partial_pgo` + `ipapta` |
| 61 | `pix` | mint | `desktop_c_lib` | 1493 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 62 | `libzstd` | debian | `dsp_codec_compress` | 2124 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 63 | `libadapta-1` | mint | `desktop_c_lib` | 647 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 64 | `zeromq3` | debian | `cpp_heavyweight` | 490 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 65 | `glslang` | debian | `cpp_heavyweight` | 5812 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` |
| 66 | `srt` | debian | `cpp_heavyweight` | 3652 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` |
| 67 | `libplist` | debian | `desktop_c_lib` | 294 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 68 | `libvpx` | debian | `dsp_codec_compress` | 3151 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** |
| 69 | `nano` | debian | `interpreter_parser` | 260 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 70 | `groff` | debian | `interpreter_parser` | 1708 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 71 | `pcre2` | debian | `interpreter_parser` | 1270 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 72 | `zbar` | debian | `dsp_codec_compress` | 329 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 73 | `libnvme` | debian | `desktop_c_lib` | 245 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 74 | `nghttp2` | debian | `desktop_c_lib` | 1330 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 75 | `mate-panel` | debian | `desktop_c_lib` | 616 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 76 | `dpkg` | debian | `interpreter_parser` | 842 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 77 | `pulseaudio` | raspi | `desktop_c_lib` | 2240 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 78 | `isl` | debian | `desktop_c_lib` | 1244 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 79 | `babeltrace` | debian | `general_c_small` | 328 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 80 | `fontconfig` | debian | `desktop_c_lib` | 188 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 81 | `cairo` | raspi | `desktop_c_lib` | 976 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 82 | `spandsp` | debian | `dsp_codec_compress` | 349 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 83 | `kbd` | debian | `general_c_small` | 213 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 84 | `mjpegtools` | debian | `dsp_codec_compress` | 660 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 85 | `cwidget` | debian | `cpp_heavyweight` | 680 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 86 | `xz-utils` | debian | `dsp_codec_compress` | 210 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 87 | `findutils` | debian | `interpreter_parser` | 258 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 88 | `libnl3` | debian | `desktop_c_lib` | 507 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 89 | `expat` | debian | `interpreter_parser` | 247 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 90 | `grep` | debian | `interpreter_parser` | 139 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 91 | `cinnamon` | mint | `desktop_c_lib` | 420 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `none_skip_pgo` |
| 92 | `mpfr4` | debian | `dsp_codec_compress` | 502 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 93 | `libgpiod` | debian | `general_c_small` | 148 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 94 | `tiff` | debian | `dsp_codec_compress` | 537 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 95 | `webrtc-audio-processing` | debian | `dsp_codec_compress` | 657 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 96 | `libgav1` | debian | `dsp_codec_compress` | 939 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 97 | `libgphoto2` | debian | `desktop_c_lib` | 930 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 98 | `alsa-lib` | raspi | `desktop_c_lib` | 737 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 99 | `patch` | debian | `interpreter_parser` | 102 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 100 | `cpio` | debian | `interpreter_parser` | 162 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 101 | `gawk` | debian | `interpreter_parser` | 587 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 102 | `fcitx` | mint | `desktop_c_lib` | 716 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 103 | `nemo` | mint | `desktop_c_lib` | 2979 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 104 | `gnome-themes-extra` | debian | `general_c_small` | 2 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 105 | `brotli` | debian | `dsp_codec_compress` | 585 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 106 | `ngtcp2` | debian | `desktop_c_lib` | 422 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 107 | `pthreadpool` | debian | `general_c_small` | 51 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 108 | `tar` | debian | `interpreter_parser` | 338 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 109 | `sed` | debian | `interpreter_parser` | 79 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 110 | `mate-desktop` | debian | `desktop_c_lib` | 153 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 111 | `cups-filters` | raspi | `desktop_c_lib` | 799 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 112 | `sphinxbase` | debian | `dsp_codec_compress` | 221 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 113 | `dbus-python` | debian | `general_c_small` | 62 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 114 | `libarchive` | debian | `desktop_c_lib` | 599 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 115 | `libpipeline` | debian | `general_c_small` | 40 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 116 | `gobject-introspection` | debian | `desktop_c_lib` | 304 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 117 | `raptor2` | debian | `interpreter_parser` | 229 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 118 | `packagekit` | mint | `desktop_c_lib` | 739 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `none_skip_pgo` |
| 119 | `diffutils` | debian | `interpreter_parser` | 204 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 120 | `nautilus` | debian | `desktop_c_lib` | 767 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 121 | `libjpeg-turbo` | debian | `dsp_codec_compress` | 728 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 122 | `libsoup2.4` | debian | `desktop_c_lib` | 365 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 123 | `aspell` | debian | `cpp_heavyweight` | 560 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 124 | `flac` | debian | `dsp_codec_compress` | 466 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 125 | `btop` | debian | `cpp_heavyweight` | 842 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 126 | `v4l-utils` | debian | `desktop_c_lib` | 2382 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 127 | `slang2` | debian | `desktop_c_lib` | 1704 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 128 | `libunwind` | debian | `desktop_c_lib` | 122 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto` | `gcc_partial_pgo` + `ipapta` |
| 129 | `btrfs-progs` | debian | `desktop_c_lib` | 2737 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** |
| 130 | `libblockdev` | debian | `desktop_c_lib` | 373 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 131 | `opus` | debian | `dsp_codec_compress` | 325 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 132 | `libmbim` | debian | `desktop_c_lib` | 638 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 133 | `zvbi` | debian | `general_c_small` | 543 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 134 | `libsndfile` | debian | `dsp_codec_compress` | 424 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 135 | `metacity` | debian | `desktop_c_lib` | 381 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 136 | `libtasn1-6` | debian | `interpreter_parser` | 60 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 137 | `libxt` | debian | `general_c_small` | 262 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 138 | `cdrdao` | debian | `cpp_heavyweight` | 1322 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 139 | `freetype` | debian | `desktop_c_lib` | 514 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 140 | `libbluray` | debian | `general_c_small` | 206 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 141 | `evolution-ews` | debian | `desktop_c_lib` | 986 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 142 | `gnome-calendar` | mint | `desktop_c_lib` | 295 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 143 | `cjs` | mint | `cpp_heavyweight` | 647 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 144 | `clutter-gst-3.0` | debian | `general_c_small` | 72 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 145 | `libtheora` | debian | `dsp_codec_compress` | 387 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 146 | `libgtop2` | debian | `general_c_small` | 42 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 147 | `yyjson` | debian | `interpreter_parser` | 153 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 148 | `ntfs-3g` | debian | `general_c_small` | 828 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 149 | `libevent` | debian | `desktop_c_lib` | 422 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 150 | `mpg123` | debian | `dsp_codec_compress` | 516 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 151 | `gdk-pixbuf` | debian | `desktop_c_lib` | 169 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 152 | `xed` | mint | `desktop_c_lib` | 333 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 153 | `libnma` | raspi | `desktop_c_lib` | 266 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 154 | `x264` | debian | `dsp_codec_compress` | 1161 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll` | `gcc_partial_pgo` + **`bolt22`** + `ipapta` |
| 155 | `gnome-online-accounts` | debian | `desktop_c_lib` | 422 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 156 | `libmtp` | debian | `desktop_c_lib` | 218 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 157 | `libgsf` | debian | `general_c_small` | 145 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 158 | `libwebp` | debian | `dsp_codec_compress` | 573 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 159 | `rsync` | debian | `desktop_c_lib` | 414 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 160 | `libsigc++-3.0` | debian | `cpp_heavyweight` | 14 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 161 | `libpaper` | debian | `general_c_small` | 10 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 162 | `vulkan-loader` | debian | `desktop_c_lib` | 307 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 163 | `jq` | debian | `interpreter_parser` | 247 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 164 | `libshout` | debian | `general_c_small` | 63 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 165 | `libinput` | raspi | `desktop_c_lib` | 565 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 166 | `chromaprint` | debian | `dsp_codec_compress` | 54 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 167 | `device-tree-compiler` | debian | `interpreter_parser` | 205 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 168 | `hunspell` | debian | `cpp_heavyweight` | 354 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 169 | `gnome-terminal` | mint | `desktop_c_lib` | 304 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 170 | `mate-menus` | debian | `general_c_small` | 44 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 171 | `gzip` | debian | `dsp_codec_compress` | 59 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 172 | `liburcu` | debian | `general_c_small` | 109 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 173 | `orc` | debian | `dsp_codec_compress` | 514 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 174 | `lame` | debian | `dsp_codec_compress` | 216 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 175 | `libthai` | debian | `general_c_small` | 15 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 176 | `pangomm2.48` | debian | `cpp_heavyweight` | 74 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 177 | `openjpeg2` | debian | `dsp_codec_compress` | 575 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 178 | `xawtv` | debian | `general_c_small` | 820 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 179 | `alsa-utils` | raspi | `desktop_c_lib` | 409 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 180 | `protobuf-c` | debian | `interpreter_parser` | 202 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 181 | `xviewer` | mint | `desktop_c_lib` | 223 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 182 | `libdc1394` | debian | `general_c_small` | 139 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 183 | `cairomm1.16` | debian | `cpp_heavyweight` | 53 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 184 | `libcdio-paranoia` | debian | `general_c_small` | 61 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 185 | `libusb-1.0` | debian | `desktop_c_lib` | 63 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 186 | `lzo2` | debian | `dsp_codec_compress` | 95 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 187 | `yelp` | debian | `desktop_c_lib` | 168 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 188 | `pango1.0` | debian | `desktop_c_lib` | 346 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 189 | `libnice` | debian | `desktop_c_lib` | 208 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 190 | `libcdio` | debian | `general_c_small` | 184 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 191 | `file` | debian | `interpreter_parser` | 114 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 192 | `librda` | debian | `general_c_small` | 2 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 193 | `libgee-0.8` | debian | `general_c_small` | 539 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 194 | `libpng1.6` | debian | `dsp_codec_compress` | 157 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 195 | `pixman` | raspi | `dsp_codec_compress` | 493 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 196 | `speex` | debian | `dsp_codec_compress` | 78 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 197 | `libplacebo` | debian | `desktop_c_lib` | 5948 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` |
| 198 | `nghttp3` | debian | `desktop_c_lib` | 82 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 199 | `timeshift` | mint | `desktop_c_lib` | 714 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 200 | `mpv` | debian | `dsp_codec_compress` | 2566 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` |
| 201 | `libcap-ng` | debian | `general_c_small` | 42 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 202 | `mpclib3` | debian | `dsp_codec_compress` | 86 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 203 | `zlib` | debian | `dsp_codec_compress` | 109 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 204 | `cinnamon-control-center` | mint | `desktop_c_lib` | 299 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 205 | `libxklavier` | debian | `general_c_small` | 52 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 206 | `libepoxy` | debian | `desktop_c_lib` | 550 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 207 | `cinnamon-settings-daemon` | mint | `desktop_c_lib` | 322 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 208 | `libwnck3` | debian | `desktop_c_lib` | 148 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 209 | `pocketsphinx` | debian | `dsp_codec_compress` | 185 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 210 | `gpm` | debian | `general_c_small` | 125 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 211 | `xreader` | mint | `desktop_c_lib` | 608 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 212 | `celluloid` | debian | `general_c_small` | 186 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 213 | `xapp` | mint | `desktop_c_lib` | 156 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 214 | `file-roller` | mint | `desktop_c_lib` | 273 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 215 | `libexif` | debian | `general_c_small` | 72 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 216 | `libnftnl` | debian | `general_c_small` | 116 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 217 | `jansson` | debian | `interpreter_parser` | 36 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 218 | `libmspack` | debian | `dsp_codec_compress` | 50 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 219 | `libtimezonemap` | debian | `general_c_small` | 16 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 220 | `libxslt` | debian | `interpreter_parser` | 213 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 221 | `network-manager-applet` | debian | `general_c_small` | 308 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 222 | `popt` | debian | `desktop_c_lib` | 29 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 223 | `libchamplain` | debian | `general_c_small` | 147 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 224 | `libxmlb` | debian | `interpreter_parser` | 108 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 225 | `inotify-tools` | debian | `general_c_small` | 50 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 226 | `double-conversion` | debian | `cpp_heavyweight` | 47 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 227 | `libsamplerate` | debian | `dsp_codec_compress` | 16 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 228 | `pavucontrol` | debian | `cpp_heavyweight` | 200 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 229 | `gupnp` | debian | `desktop_c_lib` | 111 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 230 | `libgweather4` | debian | `general_c_small` | 79 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 231 | `libsigc++-2.0` | debian | `cpp_heavyweight` | 7 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 232 | `jbig2dec` | debian | `dsp_codec_compress` | 77 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 233 | `json-glib` | debian | `interpreter_parser` | 94 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 234 | `twolame` | debian | `dsp_codec_compress` | 59 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 235 | `ocl-icd` | debian | `general_c_small` | 40 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 236 | `snappy` | debian | `dsp_codec_compress` | 20 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 237 | `libogg` | debian | `dsp_codec_compress` | 10 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 238 | `qrencode` | debian | `general_c_small` | 37 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 239 | `fribidi` | debian | `general_c_small` | 18 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 240 | `slick-greeter` | mint | `desktop_c_lib` | 252 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 241 | `lsof` | debian | `general_c_small` | 221 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 242 | `html2text` | debian | `interpreter_parser` | 114 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 243 | `fstrm` | debian | `general_c_small` | 63 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 244 | `zenity` | debian | `desktop_c_lib` | 51 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 245 | `a52dec` | debian | `dsp_codec_compress` | 34 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 246 | `cinnamon-desktop` | mint | `desktop_c_lib` | 185 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 247 | `libnetfilter-conntrack` | debian | `general_c_small` | 57 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 248 | `speexdsp` | debian | `dsp_codec_compress` | 47 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 249 | `libbsd` | debian | `general_c_small` | 41 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 250 | `libdrm` | raspi | `desktop_c_lib` | 232 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 251 | `logrotate` | debian | `general_c_small` | 46 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 252 | `farmhash` | debian | `general_c_small` | 10 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 253 | `mesa-demos` | debian | `general_c_small` | 467 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 254 | `libvorbis` | debian | `dsp_codec_compress` | 105 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 255 | `libxml++2.6` | debian | `cpp_heavyweight` | 92 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 256 | `msgraph` | debian | `general_c_small` | 46 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 257 | `libva` | debian | `desktop_c_lib` | 135 | `stock_a76`, `gcc_o2_lto_vcheap`, `gcc_o3_lto`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 258 | `mawk` | debian | `interpreter_parser` | 116 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 259 | `librest` | debian | `general_c_small` | 54 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 260 | `libass` | debian | `dsp_codec_compress` | 151 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 261 | `baobab` | debian | `general_c_small` | 122 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 262 | `gtk-layer-shell` | raspi | `desktop_c_lib` | 107 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 263 | `libfido2` | debian | `general_c_small` | 205 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 264 | `libdatrie` | debian | `general_c_small` | 22 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 265 | `xdg-desktop-portal-gtk` | debian | `desktop_c_lib` | 224 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 266 | `gssdp` | debian | `desktop_c_lib` | 45 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 267 | `libunibreak` | debian | `general_c_small` | 7 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 268 | `geoclue-2.0` | debian | `general_c_small` | 249 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 269 | `gst-plugins-ugly1.0` | debian | `dsp_codec_compress` | 215 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 270 | `pangomm` | debian | `cpp_heavyweight` | 58 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 271 | `nemo-preview` | mint | `desktop_c_lib` | 26 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 272 | `libpwquality` | debian | `general_c_small` | 17 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 273 | `totem-pl-parser` | debian | `interpreter_parser` | 84 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 274 | `libao` | debian | `general_c_small` | 34 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 275 | `wlroots` | raspi | `desktop_c_lib` | 642 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 276 | `libva-utils` | debian | `general_c_small` | 9 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 277 | `lcms2` | debian | `dsp_codec_compress` | 300 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 278 | `libgudev` | debian | `general_c_small` | 16 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 279 | `ethtool` | debian | `general_c_small` | 257 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 280 | `libteam` | debian | `general_c_small` | 130 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 281 | `cifs-utils` | debian | `desktop_c_lib` | 81 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 282 | `shared-mime-info` | debian | `interpreter_parser` | 40 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 283 | `cairomm` | debian | `cpp_heavyweight` | 46 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 284 | `touchegg` | mint | `cpp_heavyweight` | 210 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 285 | `kmod` | raspi | `desktop_c_lib` | 165 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 286 | `openh264` | debian | `dsp_codec_compress` | 567 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 287 | `wavpack` | debian | `dsp_codec_compress` | 240 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 288 | `gst-libav1.0` | debian | `dsp_codec_compress` | 145 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 289 | `libdca` | debian | `dsp_codec_compress` | 47 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 290 | `xdg-dbus-proxy` | debian | `general_c_small` | 24 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 291 | `xserver-xorg-input-libinput` | debian | `general_c_small` | 40 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 292 | `rtkit` | debian | `general_c_small` | 30 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 293 | `plymouth` | debian | `desktop_c_lib` | 483 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 294 | `psmisc` | debian | `general_c_small` | 46 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 295 | `exif` | debian | `general_c_small` | 17 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 296 | `libltc` | debian | `general_c_small` | 10 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 297 | `xcb-util-image` | debian | `general_c_small` | 6 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 298 | `libxshmfence` | debian | `general_c_small` | 1 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 299 | `libsixel` | debian | `dsp_codec_compress` | 146 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 300 | `libvdpau` | debian | `general_c_small` | 45 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 301 | `libimobiledevice-glue` | debian | `general_c_small` | 38 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 302 | `atkmm1.6` | debian | `cpp_heavyweight` | 113 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 303 | `netplan.io` | raspi | `general_c_small` | 258 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 304 | `libcloudproviders` | debian | `general_c_small` | 38 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 305 | `libwacom` | debian | `desktop_c_lib` | 29 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 306 | `shaderc` | debian | `cpp_heavyweight` | 5651 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` |
| 307 | `rubberband` | debian | `dsp_codec_compress` | 1250 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 308 | `malcontent` | debian | `general_c_small` | 59 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 309 | `libmd` | debian | `general_c_small` | 32 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 310 | `libmaxminddb` | debian | `general_c_small` | 26 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 311 | `xdotool` | debian | `general_c_small` | 60 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 312 | `libmnl` | debian | `general_c_small` | 10 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 313 | `dosfstools` | debian | `general_c_small` | 94 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 314 | `babl` | debian | `dsp_codec_compress` | 334 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 315 | `dash` | debian | `interpreter_parser` | 82 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_cspgo_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 316 | `lilv` | debian | `dsp_codec_compress` | 60 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 317 | `libglib-object-introspection-perl` | debian | `general_c_small` | 47 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 318 | `ossp-uuid` | debian | `general_c_small` | 21 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 319 | `wtmpdb` | debian | `general_c_small` | 20 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 320 | `libb2` | debian | `dsp_codec_compress` | 20 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 321 | `glib-networking` | debian | `general_c_small` | 71 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 322 | `libgxps` | debian | `desktop_c_lib` | 105 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 323 | `gnome-disk-utility` | debian | `general_c_small` | 185 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 324 | `lz4` | debian | `dsp_codec_compress` | 176 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 325 | `cinnamon-screensaver` | mint | `desktop_c_lib` | 142 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 326 | `libgnomekbd` | debian | `general_c_small` | 45 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 327 | `hyphen` | debian | `general_c_small` | 10 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 328 | `libmanette` | debian | `general_c_small` | 35 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 329 | `libdeflate` | debian | `dsp_codec_compress` | 59 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 330 | `xauth` | debian | `desktop_c_lib` | 19 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 331 | `gdisk` | debian | `cpp_heavyweight` | 445 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 332 | `gupnp-igd` | debian | `desktop_c_lib` | 12 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 333 | `wayland` | raspi | `desktop_c_lib` | 88 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 334 | `libdecor-0` | debian | `general_c_small` | 50 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 335 | `dav1d` | debian | `dsp_codec_compress` | 545 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 336 | `libsoxr` | debian | `dsp_codec_compress` | 100 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 337 | `bzip2` | debian | `dsp_codec_compress` | 67 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 338 | `libproxy` | debian | `general_c_small` | 20 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 339 | `pcsc-lite` | debian | `general_c_small` | 106 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 340 | `libimagequant` | debian | `dsp_codec_compress` | 41 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `gcc_o3_lto_unroll_dsp` | `gcc_partial_pgo` + **`bolt22`** + `ipapta` |
| 341 | `labwc` | raspi | `desktop_c_lib` | 268 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 342 | `xdg-desktop-portal-xapp` | mint | `desktop_c_lib` | 140 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 343 | `liblc3` | debian | `dsp_codec_compress` | 50 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_dsp`, `clang_o3_thinlto_dsp`, `clang_o2_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 344 | `cinnamon-session` | mint | `desktop_c_lib` | 180 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 345 | `cinnamon-menus` | mint | `desktop_c_lib` | 63 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 346 | `xviewer-plugins` | mint | `desktop_c_lib` | 15 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 347 | `xenity` | mint | `desktop_c_lib` | 34 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 348 | `libinih` | debian | `general_c_small` | 18 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 349 | `libqrtr-glib` | debian | `general_c_small` | 14 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 350 | `gsound` | debian | `general_c_small` | 8 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 351 | `libglib-perl` | debian | `general_c_small` | 194 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 352 | `nemo-seahorse` | mint | `desktop_c_lib` | 37 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 353 | `xdg-desktop-portal-wlr` | debian | `general_c_small` | 56 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 354 | `usbutils` | debian | `general_c_small` | 62 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 355 | `libxml-parser-perl` | debian | `general_c_small` | 47 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 356 | `uchardet` | debian | `cpp_heavyweight` | 27 | `stock_a76`, `gcc_o2_lto_part1`, `gcc_o3_lto_part1`, `clang_o2_thinlto_wpd`, `clang_o3_thinlto_wpd` | `clang_exttsp_mfs` + `ipapta` |
| 357 | `xxhash` | debian | `dsp_codec_compress` | 72 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + **`bolt22`** + `ipapta` |
| 358 | `bubblewrap` | debian | `general_c_small` | 37 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 359 | `gnome-online-accounts-gtk` | mint | `desktop_c_lib` | 4 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 360 | `openfec` | debian | `dsp_codec_compress` | 69 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 361 | `librist` | debian | `dsp_codec_compress` | 142 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 362 | `nemo-share` | mint | `desktop_c_lib` | 14 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 363 | `iputils` | debian | `general_c_small` | 68 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 364 | `libsfdo` | debian | `general_c_small` | 42 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 365 | `zix` | debian | `general_c_small` | 25 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 366 | `nemo-filename-repairer` | mint | `desktop_c_lib` | 11 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 367 | `sane-airscan` | debian | `general_c_small` | 270 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 368 | `pyparted` | debian | `general_c_small` | 58 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 369 | `jbigkit` | debian | `dsp_codec_compress` | 45 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 370 | `libliftoff` | raspi | `desktop_c_lib` | 15 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 371 | `nemo-image-converter` | mint | `desktop_c_lib` | 8 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 372 | `sratom` | debian | `dsp_codec_compress` | 18 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 373 | `webp-pixbuf-loader` | debian | `general_c_small` | 7 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 374 | `seatd` | debian | `general_c_small` | 58 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 375 | `nemo-python` | mint | `desktop_c_lib` | 9 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 376 | `nemo-fileroller` | mint | `desktop_c_lib` | 2 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 377 | `libdisplay-info` | debian | `desktop_c_lib` | 114 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 378 | `serd` | debian | `dsp_codec_compress` | 68 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 379 | `gnome-screenshot` | mint | `desktop_c_lib` | 20 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 380 | `raqm` | debian | `general_c_small` | 12 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 381 | `libxcvt` | debian | `general_c_small` | 4 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 382 | `libcairo-perl` | debian | `general_c_small` | 132 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `gcc_o3_lto_part1`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 383 | `yajl` | debian | `interpreter_parser` | 26 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 384 | `libavtp` | debian | `general_c_small` | 5 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 385 | `desktop-file-utils` | debian | `interpreter_parser` | 51 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 386 | `ed` | debian | `interpreter_parser` | 32 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 387 | `sord` | debian | `dsp_codec_compress` | 22 | `stock_a76`, `gcc_o2_lto`, `gcc_o3_lto_part1`, `gcc_o3_lto_unroll`, `clang_o2_thinlto`, `clang_o3_thinlto` | `clang_exttsp_mfs` + `ipapta` |
| 388 | `liblocale-gettext-perl` | debian | `general_c_small` | 6 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 389 | `libcairo-gobject-perl` | debian | `general_c_small` | 2 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 390 | `libhtml-parser-perl` | debian | `interpreter_parser` | 29 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 391 | `wayland-utils` | debian | `general_c_small` | 14 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 392 | `libtext-charwidth-perl` | debian | `general_c_small` | 2 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 393 | `fingwit` | mint | `desktop_c_lib` | 1 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
| 394 | `slurp` | debian | `general_c_small` | 11 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 395 | `libtext-iconv-perl` | debian | `general_c_small` | 6 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 396 | `libfile-fcntllock-perl` | debian | `general_c_small` | 2 | `stock_a76`, `gcc_o2_lto_part1_vcheap`, `clang_o2_thinlto` | `none_tiny_ts` |
| 397 | `mint-info` | mint | `desktop_c_lib` | 0 | `stock_a76`, `gcc_o2_lto_bsym_vcheap`, `gcc_o3_lto_bsym`, `clang_o2_thinlto_bsym`, `clang_o3_thinlto_bsym` | `clang_exttsp_mfs` + `ipapta` |
