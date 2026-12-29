# LMDE 7 ARM64 (Pi 5) — Autotune Performance Report (v6 Per-Package Plan + Interleaved A/B + BOLT)

- **Updated:** 2026-12-29 02:30:47 UTC
- **Toolchain:** GCC `gcc (Debian 14.2.0-19) 14.2.0` · Clang `Debian clang version 22.1.8 (1~deb13u5)`
- **Progress:** **412 / 412** packages tested (100.0%)
- **Dynamic Pool (20 workers):** `W1:14 · W2:80 · W3:65 · W4:46 · W5:50 · W6:89 · W7:108 · W8:113 · W9:85 · W10:109 · W11:119 · W12:102 · W13:124 · W14:128 · W15:96 · W16:47 · W17:46 · W18:63 · W19:49 · W20:35`
- **Currently Building (19 active):** `W1:imagemagick · W2:gimp · W4:python3.13 · W5:mkvtoolnix · W6:mozjs128 · W7:libunistring · W8:git · W9:bash · W10:lxml · W11:libsdl2 · W12:coreutils · W13:x265 · W14:lua5.4 · W15:libvpx · W16:gst-plugins-bad1.0 · W17:gst-plugins-good1.0 · W18:gtk4 · W19:apt · W20:gst-plugins-base1.0`
- **Keep Optimized (provably beats Stock & `stock_a76`):** 73
- **Keep `stock_a76` (pure upstream flags + `-mcpu=cortex-a76+crypto`):** 275
- **Keep Mandatory Mint/LMDE ARM64:** 41
- **Stock by Security Policy (constant-time crypto / SUID-root):** 0
- **Stock by Hardware Core (Kernel / Mesa / Glibc / PipeWire / Firmware):** 0
- **Drop → Debian Stock:** 11
- **Legacy Stock (v4 unmeasured):** 360
- **Failed:** 2

## 🏆 Top Measured Speedups vs. Stock Debian/Pi OS & Current LMDE

| Package | Winner | vs Stock | Multi-Run Med | vs Current LMDE | Stock (s) | Winner (s) | `.text` (KB) | Method / PGO |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `libical3` | `clang_o3_fulllto_bsym_pgo_smf` | **+37.4%** | +38.1% (3×) | n/a | 2.91 | 1.8417 | 585.0 | testsuite (check_unsplit) |
| `jq` | `clang_o2_thinlto_bsym_pgo_smf` | **+32.3%** | +31.6% (5×) | **-3.1%** | 0.2983 | 0.2004 | 246.2 | custom-bench (custom_split) |
| `icu` | `clang_o2_thinlto_cspgo_smf` | **+30.2%** | +30.4% (7×) | **-14.1%** | 0.7081 | 0.496 | 3039.2 | custom-bench (cspgo_split) |
| `gst-plugins-base1.0` | `gcc_o3_lto_unroll_bolt` | **+29.0%** | +28.6% (5×) | n/a | 4.8032 | 3.4122 | 3451.2 | custom-bench |
| `bash` | `clang_o3_thinlto_bsym_pgo_bolt` | **+24.8%** | +25.1% (6×) | **-0.4%** | 0.473 | 0.3555 | 1784.9 | custom-bench (custom_split) |
| `jpeg-xl` | `clang_o2_thinlto_pgo_smf` | **+23.0%** | +13.2% (4×) | **+22.4%** | 0.546 | 0.4199 | 17311.4 | custom-bench (custom_split) |
| `coreutils` | `gcc_o3_lto_bsym` | **+22.4%** | +39.7% (7×) | **-0.4%** | 0.1603 | 0.1248 | 2837.6 | custom-bench |
| `gawk` | `clang_o2_thinlto_bsym_pgo_bolt` | **+19.7%** | +24.8% (6×) | **-8.4%** | 0.271 | 0.2176 | 91.4 | custom-bench (custom_split) |
| `pixman` | `gcc_o3_lto_unroll_pgo_bolt` | **+19.3%** | +12.8% (7×) | **+1.0%** | 0.2695 | 0.217 | 9.5 | custom-bench (custom_split) |
| `sqlite3` | `clang_o2_thinlto_bsym_pgo_bolt` | **+19.0%** | +19.3% (5×) | **+0.3%** | 0.406 | 0.3289 | 7481.8 | custom-bench (custom_split) |
| `glslang` | `clang_o3_thinlto_wpd_pgo_smf` | **+18.9%** (vs a76) | +13.9% (3×) | n/a | None | 5.4779 | 5989.7 | testsuite (check_unsplit) |
| `glib2.0` | `clang_o3_thinlto_bsym_cspgo_smf` | **+18.1%** | +6.0% (7×) | **+6.6%** | 0.4017 | 0.328 | 2274.3 | custom-bench (cspgo_split) |
| `dash` | `clang_o3_fulllto_bsym` | **+17.8%** | +17.9% (4×) | **+0.3%** | 0.318 | 0.2614 | 126.7 | custom-bench |
| `zsh` | `gcc_o3_lto_bsym_bolt` | **+16.5%** | +10.3% (5×) | **+7.1%** | 0.1701 | 0.142 | 2897.0 | custom-bench |
| `libzstd` | `clang_o3_fulllto_bolt` | **+15.4%** | +15.0% (6×) | **-0.8%** | 0.6459 | 0.5484 | 1273.1 | custom-bench |
| `isl` | `gcc_o3_lto_bsym_ipapta` | **+15.0%** (vs a76) | +10.0% (2×) | n/a | None | 10.1299 | 1881.4 | testsuite |
| `libwebp` | `clang_o3_fulllto_bolt` | **+14.7%** | +14.1% (5×) | **-0.4%** | 0.5733 | 0.4897 | 473.5 | custom-bench |
| `libsoxr` | `clang_o3_thinlto_dsp_pgo_smf` | **+14.4%** | +14.0% (4×) | **-1.4%** | 0.088 | 0.0753 | 112.0 | custom-bench (custom_split) |
| `flac` | `clang_o2_thinlto_bolt` | **+14.3%** | +11.4% (6×) | **+0.4%** | 0.2385 | 0.2044 | 238.6 | custom-bench |
| `vim` | `gcc_o3_lto_bsym_pgo` | **+13.5%** | +19.8% (3×) | **-2.7%** | 0.1794 | 0.1539 | 20710.1 | custom-bench (custom_split) |
| `aom` | `clang_o2_thinlto_cspgo_bolt` | **+13.3%** | +13.5% (6×) | **-1.4%** | 0.6361 | 0.5509 | 1201.9 | custom-bench (cspgo_split) |
| `libvorbis` | `clang_o2_fulllto` | **+13.0%** (vs a76) | +8.2% (2×) | n/a | None | 1.9114 | 158.5 | testsuite |
| `sed` | `clang_o3_thinlto_bsym_pgo_smf` | **+12.6%** | +12.4% (5×) | **-0.9%** | 0.3516 | 0.3064 | 80.0 | custom-bench (custom_split) |
| `harfbuzz` | `clang_o2_thinlto_wpd_bolt` | **+12.5%** | +9.7% (8×) | **+0.2%** | 0.2363 | 0.2069 | 2354.4 | custom-bench |
| `x264` | `gcc_o3_lto_part1_ipapta_bolt` | **+12.1%** | +1.1% (4×) | n/a | 0.2714 | 0.2341 | 295.5 | custom-bench |
| `apt` | `clang_o3_fulllto_wpd_pgo_bolt` | **+11.8%** | +10.0% (3×) | n/a | 0.2344 | 0.208 | 1559.3 | custom-bench (custom_split) |
| `opus` | `clang_o3_fulllto_dsp` | **+11.8%** (vs a76) | +6.0% (4×) | n/a | None | 26.5697 | 499.0 | testsuite |
| `freetype` | `clang_o3_thinlto_bsym_pgo_bolt` | **+11.6%** | +10.9% (7×) | **+0.6%** | 0.1113 | 0.0984 | 44.5 | custom-bench (custom_split) |
| `kbd` | `gcc_o3_lto_part1` | **+11.3%** (vs a76) | +8.6% (3×) | n/a | None | 0.5009 | 160.9 | testsuite |
| `mpfr4` | `clang_o2_thinlto_pgo_smf` | **+11.2%** | +11.2% (5×) | n/a | 6.0146 | 5.3428 | 763.0 | testsuite (check_unsplit) |
| `expat` | `clang_o3_fulllto_bsym_pgo_smf` | **+10.2%** (vs a76) | +15.1% (4×) | n/a | None | 14.6266 | 312.9 | testsuite (check_unsplit) |
| `libidn2` | `gcc_o3_lto_bsym` | **+9.0%** | +9.0% (5×) | n/a | 1.9401 | 1.8037 | 19.9 | testsuite |
| `libvpx` | `clang_o2_fulllto_bolt` | **+8.9%** | +8.5% (7×) | **+0.2%** | 1.1544 | 1.0512 | 696.4 | custom-bench |
| `qpdf` | `clang_o2_thinlto_pgo_bolt` | **+8.8%** | +8.2% (6×) | **+7.0%** | 0.2434 | 0.2222 | 710.1 | custom-bench (custom_split) |
| `lcms2` | `gcc_o3_lto_part1` | **+7.9%** (vs a76) | +7.2% (4×) | n/a | None | 65.0236 | 470.4 | testsuite |
| `celluloid` | `gcc_o2_lto_part1_vcheap_ipapta` | **+7.9%** (vs a76) | +1.0% (2×) | n/a | None | 0.4995 | 122.2 | testsuite |
| `jbigkit` | `clang_o3_thinlto_pgo_smf` | **+7.7%** | +9.5% (4×) | n/a | 4.4345 | 3.9805 | 64.2 | testsuite (check_unsplit) |
| `perl` | `gcc_o3_lto_bsym_pgo_bolt` | **+7.6%** | +7.5% (3×) | **+1.4%** | 0.2629 | 0.2431 | 10217.9 | custom-bench (custom_split) |
| `hunspell` | `gcc_o2_lto_part1` | **+7.3%** (vs a76) | +3.3% (3×) | n/a | None | 2.8376 | 313.7 | testsuite |
| `pango1.0` | `clang_o3_thinlto_bsym_cspgo_bolt` | **+6.8%** | +4.3% (5×) | n/a | 0.1953 | 0.1825 | 166.1 | custom-bench (cspgo_split) |
| `yajl` | `gcc_o2_lto_bsym_vcheap_ipapta` | **+5.7%** (vs a76) | -0.2% (2×) | n/a | None | 2.1086 | 23.9 | testsuite |
| `imagemagick` | `gcc_o3_lto_unroll` | **+5.6%** | +5.6% (2×) | n/a | 0.9343 | 0.8955 | 13224.9 | custom-bench |
| `mozjs128` | `gcc_o2_lto_bolt` | **+5.6%** | - | n/a | 0.2331 | 0.2207 | 1318.2 | custom-bench |
| `btrfs-progs` | `clang_o2_thinlto_bsym_pgo_smf` | **+5.2%** | +2.7% (2×) | n/a | 0.2444 | 0.2324 | 3373.2 | custom-bench (custom_split) |
| `git` | `clang_o3_thinlto_bsym_pgo_smf` | **+5.1%** | +1.0% (5×) | n/a | 0.1182 | 0.1115 | 13849.3 | custom-bench (custom_split) |
| `libpng1.6` | `gcc_o3_lto_unroll_ipapta_pgo` | **+5.1%** | +5.0% (4×) | n/a | 13.9725 | 13.2957 | 320.1 | testsuite (check_unsplit) |
| `gtk+3.0` | `clang_o2_thinlto_pgo_smf` | **+4.9%** | +4.9% (6×) | **-0.6%** | 0.3756 | 0.356 | 4322.5 | custom-bench (custom_split) |
| `libimagequant` | `gcc_o3_lto_part1` | **+4.9%** | +3.6% (4×) | n/a | 0.1766 | 0.1685 | 41.1 | custom-bench |
| `qrencode` | `clang_o2_thinlto` | **+4.8%** (vs a76) | +16.0% (2×) | n/a | None | 6.5622 | 61.8 | testsuite |
| `poppler` | `clang_o2_thinlto_pgo_smf` | **+4.6%** | +2.6% (6×) | **-0.2%** | 0.4022 | 0.3823 | 2442.0 | custom-bench (custom_split) |
| `lame` | `gcc_o3_lto_dsp_bolt` | **+4.3%** | +8.2% (5×) | **-6.1%** | 0.3073 | 0.2943 | 126.4 | custom-bench |
| `python3.13` | `gcc_o2_lto_bsym_vcheap_bolt` | **+4.3%** | +4.3% (5×) | **+0.9%** | 0.4214 | 0.4031 | 5547.8 | custom-bench |
| `vte2.91` | `gcc_o3_lto_part1` | **+4.1%** (vs a76) | +5.4% (4×) | n/a | None | 21.2466 | 908.4 | testsuite |
| `gdk-pixbuf` | `clang_o2_thinlto_bsym_pgo_smf` | **+4.0%** | +4.8% (4×) | n/a | 0.3191 | 0.3069 | 161.9 | custom-bench (custom_split) |
| `openjpeg2` | `gcc_o3_lto_part1` | **+3.8%** | +3.5% (5×) | n/a | 0.8919 | 0.8712 | 489.5 | custom-bench |
| `rubberband` | `clang_o3_thinlto_dsp_pgo_smf` | **+3.6%** (vs a76) | +1.8% (2×) | n/a | None | 4.338 | 1144.9 | testsuite (check_unsplit) |
| `snappy` | `gcc_o2_lto_ipapta` | **+3.5%** | +3.3% (4×) | n/a | 3.2933 | 3.2667 | 19.6 | testsuite |
| `mkvtoolnix` | `clang_o3_thinlto_pgo_bolt` | **+3.4%** | +5.2% (2×) | n/a | 0.274 | 0.2675 | 6517.7 | custom-bench (custom_split) |
| `librsvg` | `rust_fatlto_a76` | **+3.3%** | +1.9% (5×) | n/a | 3.319 | 3.2492 | 5663.0 | custom-bench |
| `openfec` | `clang_o2_fulllto_pgo_smf` | **+3.3%** | +0.4% (3×) | n/a | 3.9341 | 3.8966 | 74.8 | testsuite (check_unsplit) |
| `gpm` | `gcc_o2_lto_part1_vcheap` | **+3.2%** (vs a76) | +2.2% (2×) | n/a | None | 0.913 | 111.6 | testsuite |
| `jansson` | `gcc_o2_lto_bsym_vcheap_ipapta` | **+3.2%** (vs a76) | +1.1% (2×) | n/a | None | 1.0286 | 37.0 | testsuite |
| `libxmlb` | `gcc_o2_lto_bsym_vcheap_ipapta` | **+3.2%** (vs a76) | -0.1% (2×) | n/a | None | 0.569 | 104.8 | testsuite |
| `libunistring` | `gcc_o3_lto_bsym` | **+3.1%** (vs a76) | +1.4% (3×) | n/a | None | 11.6283 | 310.4 | testsuite |
| `bzip2` | `clang_o3_thinlto` | **+3.1%** | +1.9% (3×) | n/a | 0.5788 | 0.5626 | 78.3 | custom-bench |
| `fstrm` | `gcc_o2_lto_part1_vcheap_ipapta` | **+3.0%** (vs a76) | +1.1% (2×) | n/a | None | 3.5878 | 56.2 | testsuite |
| `x265` | `gcc_o3_lto_bolt` | **+2.8%** | +1.7% (5×) | n/a | 0.4265 | 0.4144 | 553.0 | custom-bench |
| `lua5.4` | `gcc_o3_lto` | **+2.7%** (vs a76) | +0.4% (3×) | n/a | None | 1.1568 | 790.6 | testsuite |
| `totem-pl-parser` | `gcc_o3_lto_bsym_ipapta` | **+2.5%** (vs a76) | +1.0% (2×) | n/a | None | 4.17 | 80.7 | testsuite |
| `libxslt` | `clang_o2_thinlto_bsym` | **+2.5%** (vs a76) | +0.6% (3×) | n/a | None | 9.6371 | 228.0 | testsuite |
| `gzip` | `gcc_o3_lto_part1_ipapta` | **+2.4%** | +3.0% (5×) | **+1.2%** | 0.6563 | 0.6402 | 74.3 | custom-bench |
| `libdeflate` | `clang_o3_thinlto_pgo_smf` | **+2.4%** | +2.4% (3×) | n/a | 0.3049 | 0.2974 | 78.5 | custom-bench (custom_split) |
| `7zip` | `gcc_o2_lto` | **+1.7%** | -0.1% (6×) | **+1.0%** | 0.4077 | 0.3961 | 6319.8 | custom-bench |

## 🧱 `stock_a76` Base System (275 packages — 33 measured, 242 build-verified)

| Package | `stock_a76` vs Stock | Stock (s) | `stock_a76` (s) | `.text` (KB) | Method |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `ffmpeg` | **+31.49%** | 0.8998 | 0.6458 | 21854.6 | custom-bench |
| `grep` | **+2.32%** | 0.1843 | 0.1807 | 135.6 | custom-bench |
| `device-tree-compiler` | **+2.16%** | 2.8505 | 2.7924 | 195.2 | testsuite |
| `lz4` | **+1.94%** | 0.5278 | 0.5196 | 170.3 | custom-bench |
| `libdrm` | **+1.38%** | 0.7957 | 0.7951 | 215.0 | testsuite |
| `libxml2` | **+1.12%** | 0.2377 | 0.2352 | 1333.4 | custom-bench |
| `pcre2` | **+1.10%** | 9.8964 | 9.7872 | 1251.5 | testsuite |
| `gimp` | **+1.03%** | 18.2784 | 18.1973 | 9007.1 | testsuite |
| `zlib` | **+0.92%** | 0.6927 | 0.6856 | 102.2 | custom-bench |
| `gmp` | **+0.86%** | 6.2753 | 6.2216 | 360.1 | testsuite |
| `libidn` | **+0.71%** | 0.5831 | 0.5792 | 29.1 | testsuite |
| `gst-plugins-good1.0` | **+0.64%** | 1.1975 | 1.1927 | 3754.7 | custom-bench |
| `wavpack` | **+0.60%** | 0.1348 | 0.1328 | 237.2 | custom-bench |
| `yyjson` | **+0.55%** | 0.6602 | 0.6552 | 153.1 | testsuite |
| `xz-utils` | **+0.47%** | 1.3973 | 1.517 | 204.4 | custom-bench |
| `gtk4` | **+0.42%** | 0.2537 | 0.2571 | 9937.1 | custom-bench |
| `libjpeg-turbo` | **+0.41%** | 0.1728 | 0.1709 | 682.8 | custom-bench |
| `babeltrace` | **+0.35%** | 2.4797 | 2.4713 | 315.2 | testsuite |
| `gegl` | **+0.24%** | 14.5074 | 14.4728 | 1893.7 | testsuite |
| `cairo` | **+0.21%** | 0.217 | 0.2166 | 938.3 | custom-bench |
| `gst-plugins-bad1.0` | **+0.16%** | 1.5035 | 1.4746 | 6505.3 | custom-bench |
| `zbar` | **+0.04%** | 14.2261 | 14.2237 | 309.1 | testsuite |
| `fontconfig` | **+0.01%** | 2.104 | 2.1045 | 180.8 | custom-bench |
| `libfido2` | **+0.01%** | 10.0882 | 10.0872 | 190.2 | testsuite |
| `libcap-ng` | **-0.01%** | 3.3348 | 3.3367 | 40.8 | testsuite |
| `mpclib3` | **-0.01%** | 6.1257 | 6.1291 | 85.0 | testsuite |
| `libsdl2` | **-0.03%** | 50.5414 | 50.5546 | 1078.2 | testsuite |
| `gtk-layer-shell` | **-0.13%** | 5.8202 | 5.827 | 94.3 | testsuite |
| `libarchive` | **-0.14%** | 0.6256 | 0.6253 | 585.2 | custom-bench |
| `fftw3` | **-0.53%** | 0.2539 | 0.2595 | 3301.2 | custom-bench |
| `libnvme` | **-0.71%** | 0.9836 | 0.9932 | 235.7 | testsuite |
| `brotli` | **-0.88%** | 0.1123 | 0.114 | 577.0 | custom-bench |
| `rust-rav1e` | **-0.95%** | 3.5581 | 3.5723 | 4042.2 | custom-bench |

## 🧹 Dropped → Debian Stock (Equal or < +3%)

| Package | Best Built Variant | vs Stock | Stock (s) | Best Built (s) | Method |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `svt-av1` | `clang_o3_thinlto_cspgo_bolt` | +3.9% | 0.2618 | 0.2507 | custom-bench |
| `tiff` | `gcc_o2_lto_ipapta_bolt` | +2.7% | 0.1679 | 0.1651 | custom-bench |
| `xxhash` | `gcc_o3_lto_unroll` | +1.9% | 0.1812 | 0.178 | custom-bench |
| `kms++` | `gcc_o2_lto` | +0.6% | 0.3286 | 0.3265 | testsuite |
| `libtasn1-6` | `gcc_o2_lto_bsym_vcheap` | +0.2% | 0.7168 | 0.7215 | testsuite |
| `pthreadpool` | `gcc_o2_lto_part1_vcheap` | +0.2% | 1.7077 | 1.712 | testsuite |
| `libcamera` | `clang_o3_thinlto` | +0.2% | 10.0058 | 10.0035 | testsuite |
| `zenoty` | `gcc_o2_lto_ipapta` | +0.1% | 0.3044 | 0.3041 | testsuite |
| `flashrom` | `gcc_o2_lto` | -0.1% | 0.9429 | 0.9437 | testsuite |
| `libpisp` | `gcc_o2_lto_ipapta` | -0.7% | 0.3094 | 0.3115 | testsuite |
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
| `cjs` | `stock_a76` | 646.9 | build+size |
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

360 packages have no automated CPU benchmark and stay cleanly on official Debian/Pi OS Stock unless a benchmark is added.

## ❌ Failed Packages

- `libcaca`: 0_stock: no-custom-bench
- `vulkan-tools`: 0_stock: no-custom-bench
