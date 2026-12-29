# LMDE 7 ARM64 (Pi 5) — Autotune Performance Report (v6 Per-Package Plan + Interleaved A/B + BOLT)

- **Updated:** 2026-12-29 05:07:02 UTC
- **Toolchain:** GCC `gcc (Debian 14.2.0-19) 14.2.0` · Clang `Debian clang version 22.1.8 (1~deb13u5)`
- **Progress:** **412 / 412** packages tested (100.0%)
- **Dynamic Pool (20 workers):** `W1:14 · W2:82 · W3:73 · W4:75 · W5:61 · W6:103 · W7:134 · W8:136 · W9:102 · W10:136 · W11:139 · W12:128 · W13:153 · W14:153 · W15:118 · W16:51 · W17:49 · W18:63 · W19:54 · W20:51`
- **Currently Building (15 active):** `W1:imagemagick · W2:qpdf · W3:babl · W5:gdisk · W7:librist · W8:serd · W9:lcms2 · W11:libfile-fcntllock-perl · W12:slurp · W13:rubberband · W14:libhtml-parser-perl · W15:yajl · W18:gtk4 · W21:pillow · W22:dav1d`
- **Keep Optimized (provably beats Stock & `stock_a76`):** 89
- **Keep `stock_a76` (pure upstream flags + `-mcpu=cortex-a76+crypto`):** 274
- **Keep Mandatory Mint/LMDE ARM64:** 40
- **Stock by Security Policy (constant-time crypto / SUID-root):** 0
- **Stock by Hardware Core (Kernel / Mesa / Glibc / PipeWire / Firmware):** 0
- **Drop → Debian Stock:** 10
- **Legacy Stock (v4 unmeasured):** 342
- **Failed:** 7

## 🏆 Top Measured Speedups vs. Stock Debian/Pi OS & Current LMDE

| Package | Winner | vs Stock | Multi-Run Med | vs Current LMDE | Stock (s) | Winner (s) | `.text` (KB) | Method / PGO |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `nghttp2` | `clang_o2_thinlto_bsym_pgo_smf` | **+41.3%** | +4.3% (4×) | **+40.7%** | 0.0312 | 0.0182 | 1409.4 | custom-bench (custom_split) |
| `jq` | `clang_o2_thinlto_bsym_pgo_smf` | **+32.8%** | +31.9% (6×) | **-5.6%** | 0.2819 | 0.188 | 246.2 | custom-bench (custom_split) |
| `libical3` | `clang_o2_thinlto_bsym` | **+31.9%** | +37.8% (4×) | n/a | 2.3703 | 1.5634 | 770.0 | testsuite |
| `coreutils` | `clang_o2_thinlto_bsym_pgo_smf` | **+30.5%** | +41.3% (8×) | **+4.2%** | 0.1429 | 0.0811 | 2608.2 | custom-bench (custom_split) |
| `icu` | `clang_o2_thinlto_cspgo_smf` | **+30.2%** | +30.4% (7×) | **-14.1%** | 0.7081 | 0.496 | 3039.2 | custom-bench (cspgo_split) |
| `sphinxbase` | `gcc_o3_lto_part1_ipapta` | **+29.9%** (vs a76) | +7.4% (2×) | n/a | None | 2.9053 | 311.7 | testsuite |
| `gst-plugins-base1.0` | `gcc_o2_lto_pgo` | **+28.5%** | +28.6% (6×) | **-1.1%** | 4.7602 | 3.4046 | 4008.6 | custom-bench (custom_split) |
| `bash` | `clang_o3_thinlto_bsym_pgo_smf` | **+24.7%** | +25.5% (7×) | **-0.2%** | 0.474 | 0.3563 | 2462.6 | custom-bench (custom_split) |
| `glslang` | `clang_o2_thinlto_wpd_pgo_smf` | **+24.1%** (vs a76) | +13.9% (3×) | n/a | None | 5.8847 | 5991.9 | testsuite (check_unsplit) |
| `jpeg-xl` | `clang_o2_thinlto_pgo_smf` | **+23.0%** | +13.2% (4×) | **+22.4%** | 0.546 | 0.4199 | 17311.4 | custom-bench (custom_split) |
| `dash` | `clang_o3_fulllto_bsym_pgo_smf` | **+22.2%** | +17.9% (5×) | **-0.4%** | 0.4147 | 0.3221 | 126.7 | custom-bench (custom_split) |
| `gawk` | `gcc_o3_lto_bsym_bolt` | **+21.6%** | +21.6% (7×) | **-12.8%** | 0.373 | 0.2933 | 821.2 | custom-bench |
| `sqlite3` | `clang_o2_thinlto_bsym_cspgo_smf` | **+20.3%** | +19.8% (6×) | **-1.9%** | 0.5904 | 0.4615 | 8624.2 | custom-bench (cspgo_split) |
| `dpkg` | `clang_o2_thinlto_bsym_pgo_smf` | **+20.3%** | +1.2% (4×) | **+20.0%** | 0.0712 | 0.0564 | 740.1 | custom-bench (custom_split) |
| `glib2.0` | `clang_o3_thinlto_bsym_cspgo_smf` | **+18.1%** | +6.0% (7×) | **+6.6%** | 0.4017 | 0.328 | 2274.3 | custom-bench (cspgo_split) |
| `pixman` | `clang_o2_thinlto_pgo_bolt` | **+17.9%** | +13.0% (8×) | **+0.2%** | 0.2818 | 0.2333 | 560.8 | custom-bench (custom_split) |
| `isl` | `gcc_o2_lto_bsym_vcheap` | **+17.6%** (vs a76) | +10.0% (2×) | n/a | None | 9.7538 | 1626.2 | testsuite |
| `zsh` | `gcc_o3_lto_bsym_bolt` | **+16.3%** | +10.4% (6×) | **-0.3%** | 0.1696 | 0.1424 | 3912.8 | custom-bench |
| `libwebp` | `clang_o3_fulllto` | **+14.6%** | +14.2% (6×) | **+0.7%** | 0.5788 | 0.4934 | 838.7 | custom-bench |
| `ghostscript` | `clang_o3_thinlto_bsym_pgo_bolt` | **+14.4%** | +0.9% (4×) | n/a | 0.0862 | 0.0744 | 5321.7 | custom-bench (custom_split) |
| `libsoxr` | `gcc_o3_lto_dsp_pgo` | **+14.1%** | +14.0% (5×) | **+1.4%** | 0.0732 | 0.0631 | 170.4 | custom-bench (custom_split) |
| `libvorbis` | `clang_o2_fulllto_pgo_smf` | **+13.8%** (vs a76) | +8.2% (2×) | n/a | None | 1.891 | 158.0 | testsuite (check_unsplit) |
| `vim` | `gcc_o3_lto_bsym_pgo` | **+13.5%** | +19.8% (3×) | **-2.7%** | 0.1794 | 0.1539 | 20710.1 | custom-bench (custom_split) |
| `flac` | `clang_o3_fulllto_pgo_smf` | **+13.3%** | +12.8% (7×) | **-1.2%** | 0.7261 | 0.6295 | 328.4 | custom-bench (custom_split) |
| `aom` | `clang_o2_thinlto_cspgo_smf` | **+12.8%** | +13.3% (7×) | **-0.7%** | 0.6369 | 0.5555 | 4654.9 | custom-bench (cspgo_split) |
| `sed` | `clang_o3_thinlto_bsym_pgo_smf` | **+12.6%** | +12.5% (6×) | **-0.1%** | 0.3319 | 0.2902 | 80.0 | custom-bench (custom_split) |
| `harfbuzz` | `clang_o2_thinlto_wpd_bolt` | **+12.5%** | +9.7% (8×) | **+0.2%** | 0.2363 | 0.2069 | 2354.4 | custom-bench |
| `freetype` | `clang_o2_fulllto_bsym_pgo_smf` | **+11.9%** | +11.0% (8×) | **+0.1%** | 0.6357 | 0.56 | 691.5 | custom-bench (custom_split) |
| `apt` | `clang_o3_thinlto_wpd_cspgo_smf` | **+11.0%** | +10.9% (4×) | **+2.0%** | 0.2723 | 0.2405 | 2654.8 | custom-bench (cspgo_split) |
| `opus` | `gcc_o3_lto_part1_ipapta` | **+10.7%** (vs a76) | +6.0% (4×) | n/a | None | 32.2232 | 476.5 | testsuite |
| `expat` | `clang_o2_thinlto_bsym_pgo_smf` | **+10.7%** (vs a76) | +15.1% (4×) | n/a | None | 13.4914 | 311.9 | testsuite (check_unsplit) |
| `libidn2` | `gcc_o3_lto_bsym` | **+10.5%** | +9.1% (6×) | n/a | 1.3048 | 1.1505 | 19.9 | testsuite |
| `libcdio-paranoia` | `gcc_o3_lto_part1_ipapta_pgo` | **+10.4%** (vs a76) | +1.9% (2×) | n/a | None | 0.8111 | 81.2 | testsuite (check_unsplit) |
| `kbd` | `gcc_o3_lto_part1_ipapta` | **+9.2%** (vs a76) | +8.6% (3×) | n/a | None | 0.5414 | 160.9 | testsuite |
| `lame` | `clang_o3_dsp_noltoextra_pgo_smf` | **+8.9%** | +8.6% (6×) | **+4.7%** | 0.7689 | 0.7008 | 259.5 | custom-bench (custom_split) |
| `qpdf` | `clang_o2_thinlto_pgo_bolt` | **+8.8%** | +8.2% (6×) | **+7.0%** | 0.2434 | 0.2222 | 710.1 | custom-bench (custom_split) |
| `libgav1` | `clang_o3_fulllto_pgo_smf` | **+8.3%** | +6.3% (2×) | **+7.4%** | 0.5091 | 0.4694 | 1393.5 | custom-bench (custom_split) |
| `patch` | `gcc_o3_lto_bsym_ipapta_pgo` | **+8.1%** (vs a76) | +3.1% (2×) | n/a | None | 1.2191 | 123.5 | testsuite (check_unsplit) |
| `lcms2` | `gcc_o3_lto_part1` | **+7.9%** (vs a76) | +7.2% (4×) | n/a | None | 65.0236 | 470.4 | testsuite |
| `libvpx` | `clang_o2_thinlto_pgo_smf` | **+7.7%** | +8.5% (8×) | **-0.9%** | 1.1474 | 1.05 | 2329.1 | custom-bench (custom_split) |
| `mpfr4` | `clang_o2_fulllto` | **+7.7%** | +11.3% (6×) | n/a | 6.0486 | 5.5778 | 456.8 | testsuite |
| `perl` | `gcc_o3_lto_bsym_pgo_bolt` | **+7.6%** | +7.5% (3×) | **+1.4%** | 0.2629 | 0.2431 | 10217.9 | custom-bench (custom_split) |
| `raptor2` | `gcc_o3_lto_bsym` | **+7.5%** (vs a76) | +6.6% (2×) | n/a | None | 28.7476 | 299.2 | testsuite |
| `jbigkit` | `clang_o2_thinlto_pgo_smf` | **+7.3%** | +9.2% (5×) | n/a | 3.9439 | 3.5335 | 62.6 | testsuite (check_unsplit) |
| `pocketsphinx` | `gcc_o3_lto_unroll_pgo` | **+7.2%** (vs a76) | +1.8% (3×) | n/a | None | 10.4356 | 294.3 | testsuite (check_unsplit) |
| `fontconfig` | `gcc_o3_lto_bsym_ipapta` | **+6.8%** | +3.4% (2×) | **+5.4%** | 4.4023 | 4.0976 | 233.0 | custom-bench |
| `libpng1.6` | `gcc_o3_lto_unroll_pgo` | **+6.8%** | +5.0% (5×) | **-0.3%** | 0.1907 | 0.1778 | 320.1 | custom-bench (custom_split) |
| `mpv` | `clang_o2_fulllto` | **+6.5%** | +0.6% (4×) | **+5.6%** | 0.3104 | 0.2893 | 3408.6 | custom-bench |
| `mkvtoolnix` | `clang_o2_thinlto_pgo_smf` | **+6.2%** | +6.9% (3×) | **-3.3%** | 0.2308 | 0.218 | 8561.8 | custom-bench (custom_split) |
| `wavpack` | `clang_o2_thinlto_pgo_smf` | **+6.2%** | +4.8% (5×) | **+5.3%** | 0.6581 | 0.6199 | 264.9 | custom-bench (custom_split) |
| `libzstd` | `clang_o2_thinlto_pgo_smf` | **+6.1%** | +14.8% (7×) | **+1.1%** | 0.3206 | 0.3006 | 1741.2 | custom-bench (custom_split) |
| `pygobject` | `clang_o3_thinlto_pgo_bolt` | **+5.9%** | - | n/a | 7.671 | 7.2488 | 302.8 | custom-bench (custom_split) |
| `mozjs128` | `clang_o2_pgo_smf` | **+5.8%** | +5.6% (2×) | **+1.3%** | 0.2242 | 0.211 | 9705.9 | custom-bench (custom_split) |
| `yajl` | `gcc_o2_lto_bsym_vcheap_ipapta` | **+5.7%** (vs a76) | -0.2% (2×) | n/a | None | 2.1086 | 23.9 | testsuite |
| `imagemagick` | `gcc_o3_lto_unroll` | **+5.6%** | +5.6% (2×) | n/a | 0.9343 | 0.8955 | 13224.9 | custom-bench |
| `snappy` | `clang_o3_fulllto` | **+5.4%** | +3.5% (5×) | n/a | 3.3824 | 3.3772 | 23.2 | testsuite |
| `xz-utils` | `clang_o3_fulllto` | **+5.4%** | +7.2% (7×) | **+3.0%** | 1.132 | 1.1007 | 261.8 | custom-bench |
| `pango1.0` | `clang_o2_thinlto_bsym_pgo_smf` | **+5.2%** | +4.5% (6×) | **-1.2%** | 0.1842 | 0.1781 | 399.3 | custom-bench (custom_split) |
| `qrencode` | `clang_o2_thinlto` | **+5.2%** (vs a76) | +16.0% (2×) | n/a | None | 6.5537 | 61.8 | testsuite |
| `libmbim` | `clang_o3_thinlto_bsym` | **+5.0%** (vs a76) | +0.1% (2×) | n/a | None | 14.5664 | 822.5 | testsuite |
| `gtk+3.0` | `clang_o2_thinlto_pgo_smf` | **+4.9%** | +4.9% (6×) | **-0.6%** | 0.3756 | 0.356 | 4322.5 | custom-bench (custom_split) |
| `openjpeg2` | `gcc_o3_lto_unroll_ipapta` | **+4.7%** | +3.7% (6×) | **+0.7%** | 0.7563 | 0.7223 | 636.7 | custom-bench |
| `poppler` | `clang_o2_thinlto_pgo_smf` | **+4.6%** | +2.6% (6×) | **-0.2%** | 0.4022 | 0.3823 | 2442.0 | custom-bench (custom_split) |
| `gdk-pixbuf` | `clang_o2_fulllto_bsym` | **+4.6%** | +4.6% (5×) | **+1.3%** | 0.3302 | 0.3131 | 180.0 | custom-bench |
| `gpm` | `gcc_o2_lto_part1_vcheap` | **+4.4%** (vs a76) | +2.2% (2×) | n/a | None | 0.5501 | 111.6 | testsuite |
| `libimagequant` | `gcc_o3_lto_part1` | **+4.3%** | +3.8% (5×) | **+0.2%** | 0.1777 | 0.1711 | 41.1 | custom-bench |
| `svt-av1` | `clang_o3_thinlto_cspgo_smf` | **+4.3%** | +4.3% (6×) | **-0.1%** | 0.2648 | 0.2556 | 2861.8 | custom-bench (cspgo_split) |
| `libcairo-perl` | `gcc_o3_lto_part1` | **+4.1%** (vs a76) | +1.5% (3×) | n/a | None | 0.5505 | 155.5 | testsuite |
| `vte2.91` | `gcc_o3_lto_part1` | **+4.1%** (vs a76) | +5.4% (4×) | n/a | None | 21.2466 | 908.4 | testsuite |
| `libarchive` | `clang_o2_thinlto_bsym_pgo_smf` | **+3.9%** | -0.1% (5×) | **+4.1%** | 0.521 | 0.5 | 661.3 | custom-bench (custom_split) |
| `libusb-1.0` | `gcc_o3_lto_bsym_ipapta` | **+3.8%** (vs a76) | +0.4% (2×) | n/a | None | 2.6958 | 65.4 | testsuite |
| `rubberband` | `clang_o3_thinlto_dsp_pgo_smf` | **+3.6%** (vs a76) | +1.8% (2×) | n/a | None | 4.338 | 1144.9 | testsuite (check_unsplit) |
| `libsigc++-3.0` | `gcc_o3_lto_part1_ipapta` | **+3.5%** (vs a76) | +0.3% (2×) | n/a | None | 0.4791 | 25.2 | testsuite |
| `libexif` | `gcc_o2_lto_part1_vcheap_ipapta` | **+3.5%** (vs a76) | +2.4% (2×) | n/a | None | 0.8449 | 101.4 | testsuite |
| `librsvg` | `rust_fatlto_a76` | **+3.3%** | +1.9% (5×) | n/a | 3.319 | 3.2492 | 5663.0 | custom-bench |
| `mpg123` | `gcc_o3_lto_unroll_ipapta` | **+3.3%** | +2.5% (3×) | **+3.4%** | 0.2525 | 0.2444 | 617.5 | custom-bench |
| `bzip2` | `clang_o2_fulllto` | **+3.1%** | +2.5% (4×) | **+1.6%** | 0.7175 | 0.6962 | 80.4 | custom-bench |
| `mate-panel` | `gcc_o3_lto_bsym_ipapta` | **+2.9%** (vs a76) | +3.8% (3×) | n/a | None | 1.2675 | 631.9 | testsuite |
| `tiff` | `gcc_o2_lto_ipapta_bolt` | **+2.8%** | +0.7% (6×) | **-0.3%** | 0.171 | 0.166 | 640.7 | custom-bench |
| `git` | `clang_o2_thinlto_bsym_pgo_smf` | **+2.8%** | +0.5% (6×) | **+0.8%** | 0.1002 | 0.0989 | 13875.1 | custom-bench (custom_split) |
| `tar` | `clang_o2_thinlto_bsym_pgo_smf` | **+2.8%** | +2.1% (5×) | **+2.5%** | 0.357 | 0.345 | 320.4 | custom-bench (custom_split) |
| `btrfs-progs` | `clang_o2_thinlto_bsym_pgo_smf` | **+2.7%** | +0.1% (3×) | **+0.1%** | 0.2085 | 0.209 | 3373.2 | custom-bench (custom_split) |
| `jansson` | `gcc_o3_lto_bsym` | **+2.7%** (vs a76) | +1.1% (2×) | n/a | None | 1.1144 | 49.7 | testsuite |
| `gzip` | `gcc_o3_lto_part1_ipapta` | **+2.6%** | +2.8% (6×) | **-0.1%** | 0.9797 | 0.9546 | 74.3 | custom-bench |
| `libjpeg-turbo` | `clang_o3_noltoextra_bolt` | **+2.1%** | +2.0% (6×) | **+4.6%** | 0.1367 | 0.1341 | 1073.1 | custom-bench |
| `openfec` | `clang_o2_thinlto` | **+2.0%** | +1.7% (4×) | n/a | 4.0051 | 3.9328 | 81.8 | testsuite |
| `libdeflate` | `clang_o3_fulllto_pgo_smf` | **+1.8%** | +2.1% (4×) | **+1.5%** | 0.7113 | 0.6969 | 79.8 | custom-bench (custom_split) |
| `7zip` | `gcc_o2_lto` | **+1.7%** | -0.1% (6×) | **+1.0%** | 0.4077 | 0.3961 | 6319.8 | custom-bench |
| `shaderc` | `clang_o3_thinlto_wpd_pgo_smf` | **+1.4%** | +0.1% (3×) | **-1.8%** | 1.5861 | 1.5609 | 5597.1 | custom-bench (custom_split) |

## 🧱 `stock_a76` Base System (274 packages — 30 measured, 244 build-verified)

| Package | `stock_a76` vs Stock | Stock (s) | `stock_a76` (s) | `.text` (KB) | Method |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `ffmpeg` | **+31.49%** | 0.8998 | 0.6458 | 21854.6 | custom-bench |
| `device-tree-compiler` | **+3.10%** | 2.6824 | 2.5569 | 195.2 | testsuite |
| `python3.13` | **+2.31%** | 0.4129 | 0.4056 | 7404.0 | custom-bench |
| `libxml2` | **+1.55%** | 0.1618 | 0.1593 | 1333.4 | custom-bench |
| `gstreamer1.0` | **+1.54%** | 0.517 | 0.512 | 2001.8 | custom-bench |
| `x265` | **+1.42%** | 0.4299 | 0.4233 | 7274.4 | custom-bench |
| `pcre2` | **+1.23%** | 9.399 | 9.3188 | 1251.5 | testsuite |
| `grep` | **+0.96%** | 0.1279 | 0.1284 | 135.6 | custom-bench |
| `zlib` | **+0.92%** | 0.6927 | 0.6856 | 102.2 | custom-bench |
| `gimp` | **+0.90%** | 16.7944 | 16.6193 | 9007.1 | testsuite |
| `libsdl2` | **+0.79%** | 51.514 | 50.69 | 1078.2 | testsuite |
| `libidn` | **+0.71%** | 0.5831 | 0.5792 | 29.1 | testsuite |
| `x264` | **+0.70%** | 0.1967 | 0.1955 | 1151.7 | custom-bench |
| `gst-plugins-good1.0` | **+0.64%** | 1.195 | 1.1864 | 3754.7 | custom-bench |
| `libdrm` | **+0.60%** | 0.527 | 0.5301 | 215.0 | testsuite |
| `gmp` | **+0.58%** | 4.645 | 4.631 | 360.1 | testsuite |
| `gtk4` | **+0.42%** | 0.2537 | 0.2571 | 9937.1 | custom-bench |
| `cairo` | **+0.18%** | 0.2161 | 0.2162 | 938.3 | custom-bench |
| `babeltrace` | **+0.16%** | 2.1802 | 2.1812 | 315.2 | testsuite |
| `lz4` | **+0.15%** | 0.799 | 0.7978 | 170.3 | custom-bench |
| `gegl` | **+0.07%** | 14.0306 | 14.0546 | 1893.7 | testsuite |
| `zbar` | **+0.05%** | 14.2774 | 14.2683 | 309.1 | testsuite |
| `libcap-ng` | **+0.03%** | 3.1972 | 3.1954 | 40.8 | testsuite |
| `libfido2` | **+0.03%** | 10.1324 | 10.1287 | 190.2 | testsuite |
| `mpclib3` | **-0.03%** | 6.0895 | 6.0931 | 85.0 | testsuite |
| `gtk-layer-shell` | **-0.04%** | 6.0121 | 6.0146 | 94.3 | testsuite |
| `libtasn1-6` | **-0.45%** | 0.6754 | 0.673 | 58.1 | testsuite |
| `fftw3` | **-0.53%** | 0.2539 | 0.2595 | 3301.2 | custom-bench |
| `libnvme` | **-0.72%** | 1.0594 | 1.0671 | 235.7 | testsuite |
| `python-apt` | **-0.72%** | 0.1517 | 0.1542 | 146.3 | custom-bench |

## 🧹 Dropped → Debian Stock (Equal or < +3%)

| Package | Best Built Variant | vs Stock | Stock (s) | Best Built (s) | Method |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `xxhash` | `gcc_o3_lto_unroll` | +1.1% | 0.1758 | 0.1738 | custom-bench |
| `kms++` | `gcc_o2_lto` | +0.6% | 0.3286 | 0.3265 | testsuite |
| `brotli` | `clang_o2_thinlto` | +0.6% | 0.6764 | 0.6743 | custom-bench |
| `libcamera` | `clang_o3_thinlto` | +0.2% | 10.0058 | 10.0035 | testsuite |
| `pthreadpool` | `gcc_o2_lto_part1_vcheap` | +0.1% | 1.6502 | 1.6173 | testsuite |
| `zenoty` | `gcc_o2_lto_ipapta` | +0.1% | 0.3044 | 0.3041 | testsuite |
| `flashrom` | `gcc_o2_lto` | -0.1% | 0.9429 | 0.9437 | testsuite |
| `libpisp` | `gcc_o2_lto_ipapta` | -0.7% | 0.3094 | 0.3115 | testsuite |
| `gst-plugins-bad1.0` | `stock_a76` | -1.6% | 1.947 | 1.978 | custom-bench |
| `spirv-tools` | `gcc_o2_lto` | -2.2% | 0.1721 | 0.1787 | custom-bench |

## 🌿 Mandatory Mint / LMDE ARM64 Packages

| Package | Best Profile | `.text` (KB) | Method |
| :--- | :--- | :---: | :--- |
| `cinnamon` | `stock_a76` | 419.9 | build+size |
| `cinnamon-control-center` | `stock_a76` | 299.1 | build+size |
| `cinnamon-desktop` | `stock_a76` | 184.6 | build+size |
| `cinnamon-menus` | `stock_a76` | 63.2 | build+size |
| `cinnamon-screensaver` | `stock_a76` | 141.6 | build+size |
| `cinnamon-session` | `stock_a76` | 180.1 | build+size |
| `cinnamon-settings-daemon` | `stock_a76` | 321.5 | build+size |
| `fcitx` | `stock_a76` | 715.9 | build+size |
| `file-roller` | `stock_a76` | 272.9 | build+size |
| `fingwit` | `stock_a76` | 1.1 | build+size |
| `gnome-calendar` | `stock_a76` | 294.6 | build+size |
| `gnome-online-accounts-gtk` | `stock_a76` | 4.0 | build+size |
| `gnome-screenshot` | `stock_a76` | 19.7 | build+size |
| `gnome-terminal` | `stock_a76` | 303.6 | build+size |
| `libadapta-1` | `stock_a76` | 646.7 | build+size |
| `libadwaita-1` | `gcc_o2_lto_bsym_vcheap_pgo` | 812.2 | testsuite |
| `mint-info` | `stock_a76` | 0.0 | build+size |
| `muffin` | `stock_a76` | 1955.7 | build+size |
| `nemo` | `stock_a76` | 2978.6 | build+size |
| `nemo-filename-repairer` | `stock_a76` | 10.8 | build+size |
| `nemo-fileroller` | `stock_a76` | 2.3 | build+size |
| `nemo-image-converter` | `stock_a76` | 7.7 | build+size |
| `nemo-preview` | `stock_a76` | 26.0 | build+size |
| `nemo-python` | `stock_a76` | 9.2 | build+size |
| `nemo-seahorse` | `stock_a76` | 36.9 | build+size |
| `nemo-share` | `stock_a76` | 13.9 | build+size |
| `packagekit` | `stock_a76` | 739.4 | build+size |
| `pix` | `stock_a76` | 1493.0 | build+size |
| `slick-greeter` | `stock_a76` | 251.6 | build+size |
| `timeshift` | `stock_a76` | 713.7 | build+size |
| `touchegg` | `stock_a76` | 210.1 | build+size |
| `transmission` | `stock_a76` | 18665.6 | build+size |
| `warpinator` | `stock_a76` | 9210.3 | build+size |
| `xapp` | `stock_a76` | 156.3 | build+size |
| `xdg-desktop-portal-xapp` | `stock_a76` | 140.1 | build+size |
| `xed` | `stock_a76` | 333.3 | build+size |
| `xenity` | `stock_a76` | 34.4 | build+size |
| `xreader` | `stock_a76` | 607.8 | build+size |
| `xviewer` | `stock_a76` | 222.8 | build+size |
| `xviewer-plugins` | `stock_a76` | 14.7 | build+size |

## 📦 Debian Stock (No Automated CPU Benchmark Yet)

342 packages have no automated CPU benchmark and stay cleanly on official Debian/Pi OS Stock unless a benchmark is added.

## ❌ Failed Packages

- `cjs`: 0_current: bench-failed(rc=240): 
- `dav1d`: 0_current: bench-failed(rc=1): 
- `libavif`: 0_stock: bench-failed(rc=1): 
- `libcaca`: 0_stock: no-custom-bench
- `pillow`: 0_stock: bench-failed(rc=1): tmp/lmde-autotune-v6-w10-cq7f_xrz/pillow/bench_tmp_test/pil.jpg',quality=85); Image.open('/tmp/lmde-autotune-v6-w10-cq7f_xrz/pillow/bench_tmp_test/pil.jpg').load() |                          
- `rust-rav1e`: exception: name 'rust_merged' is not defined
- `vulkan-tools`: 0_stock: no-custom-bench
