# LMDE 7 ARM64 (Pi 5) — Autotune Performance Report (v5 Full Cortex-A76 + Split-PGO)

- **Updated:** 2026-12-27 13:16:06 UTC
- **Toolchain:** GCC `gcc (Debian 14.2.0-19) 14.2.0` · Clang `Debian clang version 22.1.8 (1~deb13u5)`
- **Progress:** **348 / 348** packages tested (100.0%)
- **Dynamic Pool (20 workers):** `W1:12 · W2:73 · W3:52 · W4:6 · W5:11 · W6:64 · W7:67 · W8:84 · W9:56 · W10:59 · W11:69 · W12:65 · W13:90 · W14:83 · W15:62 · W16:5 · W17:5 · W18:8 · W19:7 · W20:5`
- **Currently Building (19 active):** `W1:python3.13 · W2:sane-backends · W4:libidn · W5:appstream · W6:raptor2 · W7:freetype · W8:libpng1.6 · W9:gnome-themes-extra · W10:diffutils · W11:libxslt · W12:lzo2 · W13:libplist · W14:libblockdev · W15:alsa-utils · W16:libsoup2.4 · W17:ngtcp2 · W18:cwidget · W19:libwebp · W20:libzstd`
- **Keep Optimized (provably beats Stock & `stock_a76`):** 94
- **Keep `stock_a76` (pure upstream flags + `-mcpu=cortex-a76+crypto`):** 34
- **Keep Mandatory Mint/LMDE ARM64:** 0
- **Stock by Security Policy (constant-time crypto / SUID-root):** 0
- **Stock by Hardware Core (Kernel / Mesa / Glibc / PipeWire / Firmware):** 0
- **Drop → Debian Stock:** 218
- **Legacy Stock (v4 unmeasured):** 1
- **Failed:** 1

## 🏆 Top Measured Speedups vs. Stock Debian/Pi OS & Current LMDE

| Package | Winner | vs Stock | Multi-Run Med | vs Current LMDE | Stock (s) | Winner (s) | `.text` (KB) | Method / PGO |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `libunwind` | `gcc_o3_lto` | **+76.0%** | +76.3% (2×) | **+75.9%** | 10.3538 | 2.4806 | 117.0 | testsuite |
| `coreutils` | `clang_o3_thinlto_cspgo_smf` | **+43.2%** | +43.1% (4×) | **+5.3%** | 0.1481 | 0.0839 | 2600.3 | custom-bench (cspgo_split) |
| `babl` | `gcc_o3_lto` | **+40.7%** | +31.3% (2×) | **+41.5%** | 2.289 | 1.357 | 459.6 | testsuite |
| `libical3` | `clang_o3_fulllto_cspgo_smf` | **+38.9%** | +38.9% (2×) | n/a | 2.9647 | 1.7895 | 591.0 | testsuite (cspgo_unsplit) |
| `jq` | `clang_o2_thinlto_pgo_smf` | **+31.6%** | +32.1% (2×) | **-5.6%** | 0.2799 | 0.1915 | 240.4 | custom-bench (custom_split) |
| `icu` | `clang_o2_thinlto_cspgo_smf` | **+30.3%** | +30.3% (4×) | **-13.0%** | 0.7125 | 0.498 | 3040.9 | custom-bench (cspgo_split) |
| `sphinxbase` | `gcc_o3_lto_pgo` | **+29.6%** | - | n/a | 3.0893 | 2.1733 | 426.5 | testsuite (check_unsplit) |
| `gawk` | `clang_o3_thinlto_pgo_smf` | **+29.6%** | +29.6% (2×) | **-1.9%** | 0.3738 | 0.2631 | 540.6 | custom-bench (custom_split) |
| `gst-plugins-base1.0` | `gcc_o3_lto` | **+27.7%** | - | n/a | 4.755 | 3.4399 | 3742.8 | custom-bench |
| `lzo2` | `clang_o2_thinlto` | **+25.8%** | +25.8% (2×) | n/a | 16.376 | 12.1485 | 132.9 | testsuite |
| `bash` | `clang_o3_fulllto_pgo_smf` | **+24.8%** | +25.1% (4×) | **-1.4%** | 0.4772 | 0.3589 | 2462.2 | custom-bench (custom_split) |
| `dash` | `clang_o3_thinlto` | **+23.3%** | +20.2% (2×) | **+2.2%** | 0.4136 | 0.3172 | 133.3 | custom-bench |
| `vim` | `clang_o2_thinlto_pgo_smf` | **+19.8%** | - | n/a | 0.25 | 0.2004 | 12859.6 | custom-bench (custom_split) |
| `sqlite3` | `clang_o2_fulllto_pgo_smf` | **+19.3%** | +20.2% (3×) | **+0.1%** | 0.4016 | 0.324 | 8775.1 | custom-bench (custom_split) |
| `libva` | `gcc_o3_lto_pgo` | **+17.1%** | +9.1% (2×) | n/a | 0.2353 | 0.1951 | 155.6 | testsuite (check_unsplit) |
| `babeltrace` | `clang_o2_fulllto` | **+16.1%** | +15.7% (2×) | **+16.4%** | 2.1877 | 1.836 | 293.0 | testsuite |
| `libzstd` | `clang_o2_thinlto_cspgo_smf` | **+15.2%** | +15.0% (2×) | n/a | 0.4425 | 0.3754 | 1747.7 | custom-bench (cspgo_split) |
| `libcdio` | `gcc_o3_lto_ipapta` | **+14.3%** | - | n/a | 0.8872 | 0.76 | 184.0 | testsuite |
| `bubblewrap` | `gcc_o2_lto_ipapta` | **+14.3%** | - | n/a | 0.4522 | 0.3874 | 32.0 | testsuite |
| `libsoxr` | `clang_o3_thinlto_dsp_pgo_smf` | **+13.5%** | +13.8% (2×) | **-2.1%** | 0.0883 | 0.0764 | 112.1 | custom-bench (custom_split) |
| `lxml` | `clang_o3_fulllto_pgo_smf` | **+13.2%** | +3.1% (4×) | **+7.5%** | 3.9586 | 3.4346 | 2990.5 | testsuite (check_unsplit) |
| `gupnp-igd` | `gcc_o3_lto` | **+13.0%** | - | n/a | 9.0655 | 7.8837 | 12.3 | testsuite |
| `jpeg-xl` | `gcc_o3_lto_ipapta` | **+13.0%** | +13.0% (3×) | **+12.2%** | 0.3728 | 0.3245 | 23993.2 | testsuite |
| `pixman` | `gcc_o3_lto_ipapta` | **+12.8%** | +13.0% (4×) | **+4.4%** | 27.9158 | 26.6018 | 834.0 | testsuite |
| `glslang` | `clang_o2_thinlto_pgo_smf` | **+12.5%** | +13.9% (3×) | **+12.5%** | 6.9344 | 6.067 | 5996.3 | testsuite (check_unsplit) |
| `libwebp` | `clang_o2_fulllto_pgo_smf` | **+12.1%** | +13.1% (2×) | **-2.4%** | 0.6211 | 0.5457 | 744.5 | custom-bench (custom_split) |
| `vulkan-loader` | `clang_o2_fulllto` | **+12.1%** | +11.8% (2×) | **+11.3%** | 0.4994 | 0.4391 | 290.7 | testsuite |
| `libqrtr-glib` | `clang_o3_thinlto_pgo_smf` | **+11.8%** | +12.9% (2×) | **+11.3%** | 2.2548 | 1.9879 | 12.0 | testsuite (check_unsplit) |
| `mpfr4` | `clang_o2_fulllto_pgo_smf` | **+11.0%** | +11.2% (4×) | n/a | 6.0472 | 5.3564 | 729.5 | testsuite (check_unsplit) |
| `mate-panel` | `clang_o2_fulllto_cspgo_smf` | **+10.8%** | +3.8% (3×) | n/a | 1.4516 | 1.2944 | 600.8 | testsuite (cspgo_unsplit) |
| `freetype` | `clang_o2_thinlto_pgo_smf` | **+10.8%** | +10.8% (3×) | **+0.1%** | 0.0863 | 0.077 | 1244.7 | custom-bench (custom_split) |
| `qrencode` | `clang_o3_fulllto` | **+10.5%** | - | n/a | 6.0573 | 5.4186 | 58.4 | testsuite |
| `aom` | `clang_o3_thinlto` | **+10.3%** | +13.8% (3×) | **-3.2%** | 0.8507 | 0.7576 | 4718.6 | custom-bench |
| `zsh` | `gcc_o3_lto` | **+10.1%** | +10.3% (3×) | **+0.3%** | 0.1138 | 0.1025 | 3567.4 | custom-bench |
| `wavpack` | `clang_o3_thinlto_pgo_smf` | **+10.1%** | +7.4% (2×) | **+3.5%** | 0.1327 | 0.1193 | 262.1 | custom-bench (custom_split) |
| `sed` | `clang_o3_thinlto_cspgo_smf` | **+10.0%** | +10.6% (2×) | **-1.5%** | 0.0977 | 0.0879 | 79.6 | custom-bench (cspgo_split) |
| `flac` | `clang_o3_thinlto_pgo_smf` | **+9.9%** | +11.4% (2×) | **+0.6%** | 0.2153 | 0.1939 | 334.2 | custom-bench (custom_split) |
| `jbigkit` | `clang_o2_fulllto_pgo_smf` | **+9.8%** | +9.8% (2×) | **+2.7%** | 4.4131 | 3.9804 | 58.8 | testsuite (check_unsplit) |
| `libidn2` | `clang_o2_fulllto_pgo_smf` | **+9.3%** | +9.0% (4×) | **+1.0%** | 1.9764 | 1.7925 | 20.9 | testsuite (check_unsplit) |
| `libvpx` | `clang_o3_fulllto_pgo_smf` | **+9.1%** | +8.5% (4×) | **+0.5%** | 1.1257 | 1.0233 | 2349.4 | custom-bench (custom_split) |
| `yelp` | `gcc_o2_lto_ipapta_pgo` | **+8.9%** | - | n/a | 0.1654 | 0.1506 | 171.7 | testsuite (check_unsplit) |
| `kbd` | `gcc_o3_lto_ipapta` | **+8.6%** | +7.4% (2×) | **+8.8%** | 0.566 | 0.5175 | 160.9 | testsuite |
| `expat` | `clang_o2_thinlto` | **+8.5%** | +15.1% (4×) | **+10.3%** | 16.1228 | 16.0127 | 273.9 | testsuite |
| `spirv-tools` | `gcc_o2_lto_ipapta` | **+8.3%** | +8.3% (3×) | **+5.7%** | 0.1622 | 0.1487 | 6169.8 | custom-bench |
| `lame` | `clang_o3_dsp_pgo_smf` | **+8.2%** | +8.6% (2×) | **-1.1%** | 0.0778 | 0.0714 | 259.4 | custom-bench (custom_split) |
| `qpdf` | `clang_o3_thinlto_pgo_smf` | **+7.9%** | +6.8% (4×) | **+4.6%** | 0.0995 | 0.0916 | 1994.4 | custom-bench (custom_split) |
| `harfbuzz` | `clang_o3_thinlto` | **+7.6%** | +8.2% (4×) | **+7.0%** | 9.9472 | 9.7868 | 2126.2 | testsuite |
| `gnome-themes-extra` | `gcc_o3_lto_ipapta_pgo` | **+7.5%** | - | n/a | 0.3437 | 0.3181 | 1.7 | testsuite (check_unsplit) |
| `lcms2` | `gcc_o3_lto` | **+7.2%** | +7.2% (4×) | **+9.4%** | 72.0797 | 64.9675 | 470.3 | testsuite |
| `zbar` | `gcc_o3_lto` | **+7.1%** | +3.3% (3×) | n/a | 14.0764 | 12.5424 | 384.6 | testsuite |
| `groff` | `gcc_o3_lto_pgo` | **+7.1%** | +5.6% (2×) | n/a | 2.7204 | 2.5281 | 1891.4 | testsuite (check_unsplit) |
| `evolution-data-server` | `clang_o2_thinlto_cspgo_smf` | **+7.0%** | +0.8% (4×) | n/a | 2.4905 | 2.3159 | 4414.1 | testsuite (cspgo_unsplit) |
| `libxml2` | `clang_o2_pgo_smf` | **+7.0%** | +6.8% (2×) | **-2.0%** | 0.1538 | 0.1431 | 1061.2 | custom-bench (custom_split) |
| `orc` | `gcc_o3_lto_ipapta` | **+6.6%** | +4.8% (2×) | n/a | 0.507 | 0.4735 | 793.3 | testsuite |
| `xz-utils` | `gcc_o3_lto_ipapta` | **+6.2%** | +17.9% (3×) | **-1.3%** | 1.163 | 1.2089 | 261.9 | custom-bench |
| `gettext` | `gcc_o3_lto` | **+5.9%** | +5.9% (2×) | n/a | 51.7775 | 50.4887 | 1372.6 | testsuite |
| `snappy` | `gcc_o2_lto_ipapta` | **+5.5%** | +4.0% (2×) | n/a | 3.6646 | 3.4612 | 19.6 | testsuite |
| `vte2.91` | `gcc_o3_lto` | **+5.4%** | +5.4% (4×) | **+5.3%** | 22.2086 | 21.0145 | 906.9 | testsuite |
| `wtmpdb` | `gcc_o3_lto` | **+5.3%** | - | n/a | 0.4227 | 0.4001 | 20.0 | testsuite |
| `cifs-utils` | `gcc_o2_pgo` | **+5.2%** | - | n/a | 0.1639 | 0.1553 | 83.6 | testsuite (check_unsplit) |
| `raptor2` | `clang_o2_pgo_smf` | **+5.2%** | - | n/a | 30.8651 | 29.2492 | 224.0 | testsuite (check_unsplit) |
| `libepoxy` | `gcc_o3_lto` | **+5.1%** | - | n/a | 0.4279 | 0.4061 | 513.6 | testsuite |
| `libpng1.6` | `clang_o3_pgo_smf` | **+5.0%** | +5.0% (2×) | **-0.1%** | 13.9447 | 13.2406 | 197.5 | testsuite (check_unsplit) |
| `shared-mime-info` | `gcc_o3_lto_ipapta` | **+4.9%** | - | n/a | 0.7031 | 0.6689 | 48.2 | testsuite |
| `metacity` | `gcc_o2_lto` | **+4.7%** | - | n/a | 0.2582 | 0.246 | 356.0 | testsuite |
| `alsa-lib` | `gcc_o3_lto_ipapta` | **+4.5%** | - | n/a | 0.4152 | 0.3967 | 898.4 | testsuite |
| `svt-av1` | `clang_o3_thinlto_cspgo_smf` | **+4.4%** | +3.8% (2×) | n/a | 0.2644 | 0.2528 | 2871.9 | custom-bench (cspgo_split) |
| `ossp-uuid` | `gcc_o2_lto_ipapta` | **+4.3%** | - | n/a | 2.379 | 2.2766 | 21.2 | testsuite |
| `gtk+3.0` | `clang_o2_thinlto` | **+4.1%** | - | n/a | 0.547 | 0.5244 | 6019.8 | custom-bench |
| `seatd` | `gcc_o2_lto_ipapta` | **+4.1%** | - | n/a | 0.3248 | 0.3116 | 54.5 | testsuite |
| `libass` | `gcc_o2_lto_ipapta` | **+4.0%** | +2.5% (2×) | n/a | 0.2101 | 0.2016 | 149.7 | testsuite |
| `brotli` | `clang_o3_thinlto` | **+3.9%** | - | n/a | 0.213 | 0.2046 | 756.6 | custom-bench |
| `xdg-desktop-portal-gtk` | `gcc_o2_lto` | **+3.9%** | - | n/a | 0.3166 | 0.3042 | 108.6 | testsuite |
| `libvorbis` | `clang_o2_fulllto_cspgo_smf` | **+3.8%** | - | n/a | 2.4448 | 2.3521 | 156.9 | testsuite (cspgo_unsplit) |
| `protobuf-c` | `gcc_o3_lto_ipapta` | **+3.7%** | - | n/a | 0.2599 | 0.2502 | 116.4 | testsuite |
| `libnftnl` | `gcc_o3_lto` | **+3.6%** | +3.6% (2×) | **+2.4%** | 0.2577 | 0.2485 | 128.9 | testsuite |
| `libimobiledevice-glue` | `gcc_o3_lto_ipapta` | **+3.6%** | - | n/a | 0.1512 | 0.1458 | 55.2 | testsuite |
| `xxhash` | `clang_o3_thinlto` | **+3.5%** | - | n/a | 0.0539 | 0.052 | 78.2 | custom-bench |
| `spandsp` | `gcc_o2_lto_ipapta` | **+3.5%** | - | n/a | 0.1949 | 0.1881 | 362.8 | testsuite |
| `libdeflate` | `clang_o3_fulllto_pgo_smf` | **+3.4%** | - | n/a | 0.306 | 0.2956 | 79.6 | custom-bench (custom_split) |
| `pthreadpool` | `clang_o3_fulllto` | **+3.4%** | +4.2% (2×) | **+8.4%** | 1.7269 | 1.6685 | 48.2 | testsuite |
| `device-tree-compiler` | `gcc_o2_lto_ipapta` | **+3.4%** | - | n/a | 2.9234 | 2.8256 | 172.1 | testsuite |
| `perl` | `gcc_o3_lto` | **+3.4%** | - | n/a | 0.1821 | 0.176 | 13583.3 | custom-bench |
| `speex` | `gcc_o2_lto` | **+3.3%** | +2.1% (2×) | n/a | 0.2708 | 0.2618 | 89.9 | testsuite |
| `libltc` | `gcc_o2_lto_pgo` | **+3.3%** | - | n/a | 0.2098 | 0.2029 | 14.2 | testsuite (check_unsplit) |
| `gzip` | `clang_o2_thinlto_pgo_smf` | **+3.0%** | +3.1% (2×) | **+0.4%** | 0.6789 | 0.6583 | 67.9 | custom-bench (custom_split) |
| `rsync` | `clang_o2_thinlto` | **+3.0%** | +3.5% (4×) | **-0.8%** | 47.4224 | 49.595 | 486.6 | testsuite |
| `pcre2` | `clang_o2_thinlto_pgo_smf` | **+2.9%** | +6.7% (4×) | **+3.9%** | 9.6035 | 9.3231 | 1952.7 | testsuite (check_unsplit) |
| `pocketsphinx` | `clang_o2_fulllto` | **+2.9%** | +1.8% (3×) | **+3.3%** | 22.9672 | 22.3059 | 221.5 | testsuite |
| `gmp` | `gcc_o3_lto` | **+2.8%** | +2.7% (2×) | n/a | 4.7395 | 4.5437 | 420.9 | testsuite |
| `cpio` | `gcc_o3_lto` | **+2.8%** | +1.6% (2×) | n/a | 0.4808 | 0.4762 | 158.6 | testsuite |
| `libsndfile` | `clang_o2_fulllto_pgo_smf` | **+2.3%** | +2.3% (3×) | n/a | 6.5848 | 6.4308 | 483.2 | testsuite (check_unsplit) |
| `rubberband` | `clang_o3_fulllto_dsp_pgo_smf` | **+2.3%** | +1.8% (2×) | n/a | 5.2666 | 5.1437 | 1117.9 | testsuite (check_unsplit) |
| `librsvg` | `clang_o2` | **+1.7%** | +1.6% (3×) | n/a | 6.2963 | 6.199 | 6646.4 | testsuite |

## 🧱 `stock_a76` Base System (34 packages — 32 measured, 2 build-verified)

| Package | `stock_a76` vs Stock | Stock (s) | `stock_a76` (s) | `.text` (KB) | Method |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `ffmpeg` | **+15.59%** | 0.9708 | 0.8195 | 21874.6 | custom-bench |
| `glib2.0` | **+6.01%** | 0.1149 | 0.108 | 6130.4 | custom-bench |
| `libgphoto2` | **+2.78%** | 0.5034 | 0.4894 | 901.4 | testsuite |
| `libunistring` | **+2.75%** | 11.9874 | 11.6581 | 241.1 | testsuite |
| `libnvme` | **+2.53%** | 1.068 | 1.041 | 235.7 | testsuite |
| `srt` | **+2.28%** | 56.6837 | 55.3912 | 3474.4 | testsuite |
| `gupnp` | **+2.08%** | 47.7874 | 46.7929 | 106.8 | testsuite |
| `git` | **+1.44%** | 0.1042 | 0.1027 | 23240.8 | custom-bench |
| `exempi` | **+1.42%** | 0.2894 | 0.2853 | 1152.3 | testsuite |
| `libsdl2` | **+1.32%** | 51.3639 | 50.6874 | 2238.3 | testsuite |
| `gimp` | **+1.05%** | 12.1311 | 12.0038 | 9007.1 | testsuite |
| `nghttp2` | **+1.00%** | 0.5016 | 0.4966 | 1275.6 | testsuite |
| `glibmm2.4` | **+0.96%** | 0.4803 | 0.4757 | 991.8 | testsuite |
| `libx11` | **+0.92%** | 0.4543 | 0.4501 | 538.4 | testsuite |
| `v4l-utils` | **+0.92%** | 0.3462 | 0.343 | 2260.8 | testsuite |
| `x265` | **+0.54%** | 0.4287 | 0.4264 | 7274.4 | custom-bench |
| `lua5.4` | **+0.39%** | 1.2565 | 1.2516 | 657.2 | testsuite |
| `libmbim` | **+0.34%** | 15.3077 | 15.2549 | 623.1 | testsuite |
| `fftw3` | **+0.26%** | 0.227 | 0.2264 | 3325.2 | custom-bench |
| `gst-plugins-good1.0` | **+0.23%** | 26.7323 | 26.6712 | 3754.7 | testsuite |
| `libgdata` | **+0.19%** | 3.0055 | 2.9997 | 955.2 | testsuite |
| `ghostscript` | **+0.08%** | 0.2485 | 0.2483 | 3984.7 | testsuite |
| `lz4` | **+0.07%** | 0.5335 | 0.5331 | 170.3 | custom-bench |
| `libsamplerate` | **+0.02%** | 28.2108 | 28.2049 | 16.1 | testsuite |
| `libxcb` | **-0.02%** | 0.5614 | 0.5615 | 303.6 | testsuite |
| `poppler` | **-0.09%** | 4.7642 | 4.7686 | 2528.6 | custom-bench |
| `librist` | **-0.10%** | 36.9598 | 36.9986 | 138.6 | testsuite |
| `libnice` | **-0.19%** | 37.8523 | 37.926 | 202.4 | testsuite |
| `dpkg` | **-0.21%** | 19.556 | 19.5967 | 802.3 | testsuite |
| `findutils` | **-0.26%** | 28.0155 | 28.0878 | 248.6 | testsuite |
| `nano` | **-0.97%** | 0.1956 | 0.1975 | 248.3 | testsuite |
| `zeromq3` | **+0.00%** | 51.4008 | 51.4 | 464.3 | testsuite |

## 🧹 Dropped → Debian Stock (Equal or < +3%)

| Package | Best Built Variant | vs Stock | Stock (s) | Best Built (s) | Method |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `html2text` | `gcc_o3_lto_ipapta_pgo` | +3.0% | 0.2458 | 0.2385 | testsuite |
| `libidn` | `gcc_o3_lto_ipapta` | +2.9% | 0.6878 | 0.6545 | testsuite |
| `ngtcp2` | `gcc_o3_lto_ipapta` | +2.9% | 0.6969 | 0.6767 | testsuite |
| `libdrm` | `gcc_o3_lto_ipapta` | +2.9% | 0.7916 | 0.769 | testsuite |
| `slurp` | `gcc_o2_lto` | +2.8% | 0.3082 | 0.2995 | testsuite |
| `libimagequant` | `gcc_o2_lto` | +2.8% | 0.1624 | 0.1579 | custom-bench |
| `chromaprint` | `gcc_o2_lto` | +2.7% | 0.3175 | 0.3088 | testsuite |
| `libxslt` | `clang_o2_fulllto` | +2.7% | 16.5815 | 16.1302 | testsuite |
| `opus` | `gcc_o3_lto` | +2.6% | 33.1993 | 32.2597 | testsuite |
| `libexif` | `gcc_o2_lto` | +2.5% | 0.5507 | 0.5368 | testsuite |
| `mpg123` | `clang_o3_fulllto_pgo_smf` | +2.5% | 0.3639 | 0.3548 | testsuite |
| `libva-utils` | `gcc_o2_lto_ipapta_pgo` | +2.5% | 0.2041 | 0.199 | testsuite |
| `python3.13` | `gcc_o2_lto` | +2.5% | 0.0659 | 0.0643 | custom-bench |
| `libgsf` | `gcc_o3_lto_ipapta_pgo` | +2.5% | 0.4111 | 0.4009 | testsuite |
| `liburcu` | `gcc_o2_lto` | +2.5% | 0.6981 | 0.6808 | testsuite |
| `libsigc++-2.0` | `gcc_o2_lto_pgo` | +2.4% | 0.4873 | 0.4754 | testsuite |
| `pango1.0` | `gcc_o2_lto` | +2.4% | 0.693 | 0.6763 | testsuite |
| `libb2` | `gcc_o2_lto_ipapta` | +2.2% | 0.2262 | 0.2211 | testsuite |
| `iputils` | `gcc_o3_lto_ipapta` | +2.2% | 0.7333 | 0.7168 | testsuite |
| `webrtc-audio-processing` | `gcc_o3_lto_dsp` | +2.2% | 0.3325 | 0.3252 | testsuite |
| `twolame` | `gcc_o2_lto` | +2.2% | 0.406 | 0.3971 | testsuite |
| `gpm` | `gcc_o3_lto` | +2.1% | 0.8963 | 0.877 | testsuite |
| `kmod` | `gcc_o2_ipapta` | +2.1% | 1.8529 | 1.813 | testsuite |
| `libbsd` | `gcc_o2` | +2.1% | 1.351 | 1.3219 | testsuite |
| `mate-menus` | `gcc_o2_lto` | +2.1% | 0.1532 | 0.15 | testsuite |
| `pyparted` | `gcc_o2_lto` | +2.1% | 0.3201 | 0.3135 | testsuite |
| `libpaper` | `gcc_o2_lto` | +2.0% | 0.2724 | 0.2669 | testsuite |
| `libblockdev` | `gcc_o3_lto_ipapta` | +2.0% | 0.309 | 0.3028 | testsuite |
| `libsfdo` | `gcc_o3_lto` | +2.0% | 0.3385 | 0.3318 | testsuite |
| `libtext-iconv-perl` | `gcc_o2_lto` | +1.9% | 0.1586 | 0.1555 | testsuite |
| `malcontent` | `gcc_o2_lto` | +1.9% | 0.4741 | 0.4651 | testsuite |
| `libjpeg-turbo` | `clang_o2` | +1.9% | 0.18 | 0.1766 | custom-bench |
| `libbluray` | `gcc_o3_lto_ipapta` | +1.9% | 0.7816 | 0.7669 | testsuite |
| `libchamplain` | `gcc_o3_lto` | +1.9% | 0.3712 | 0.3643 | testsuite |
| `serd` | `gcc_o2_lto_pgo` | +1.9% | 0.6648 | 0.6525 | testsuite |
| `libwnck3` | `gcc_o3_lto_ipapta` | +1.8% | 0.3419 | 0.3356 | testsuite |
| `libtext-charwidth-perl` | `gcc_o2_lto` | +1.8% | 0.1785 | 0.1753 | testsuite |
| `mpv` | `gcc_o2_lto` | +1.7% | 0.3391 | 0.3332 | testsuite |
| `libgtop2` | `gcc_o2_lto` | +1.7% | 0.2258 | 0.2219 | testsuite |
| `libshout` | `gcc_o2_lto` | +1.7% | 0.1805 | 0.1774 | testsuite |
| `libmd` | `gcc_o2_lto` | +1.7% | 0.2208 | 0.217 | testsuite |
| `gegl` | `gcc_o2_lto_ipapta` | +1.7% | 9.7956 | 9.628 | testsuite |
| `fribidi` | `gcc_o2_lto` | +1.7% | 0.7834 | 0.77 | testsuite |
| `libxklavier` | `gcc_o3_lto` | +1.7% | 0.1659 | 0.1631 | testsuite |
| `sane-airscan` | `gcc_o3_lto` | +1.7% | 0.1725 | 0.1696 | testsuite |
| `ethtool` | `gcc_o2_lto` | +1.7% | 0.1866 | 0.1835 | testsuite |
| `liblocale-gettext-perl` | `gcc_o2_lto_ipapta` | +1.7% | 0.2528 | 0.2486 | testsuite |
| `hyphen` | `gcc_o2_lto` | +1.6% | 0.6056 | 0.5957 | testsuite |
| `libcloudproviders` | `gcc_o3_lto` | +1.6% | 0.1965 | 0.1934 | testsuite |
| `ed` | `gcc_o3_lto_ipapta` | +1.5% | 0.5118 | 0.5039 | testsuite |
| `libinih` | `gcc_o3_lto` | +1.5% | 0.2351 | 0.2315 | testsuite |
| `aspell` | `gcc_o2_lto` | +1.5% | 0.1582 | 0.1558 | testsuite |
| `libmanette` | `gcc_o2_lto` | +1.5% | 0.3565 | 0.3511 | testsuite |
| `totem-pl-parser` | `gcc_o2_lto` | +1.5% | 4.419 | 4.3534 | testsuite |
| `gdk-pixbuf` | `clang_o3_thinlto` | +1.5% | 5.1621 | 5.0863 | testsuite |
| `x264` | `gcc_o2_lto` | +1.5% | 0.2651 | 0.2612 | custom-bench |
| `file` | `gcc_o2_lto_ipapta` | +1.4% | 1.062 | 1.0467 | testsuite |
| `gsound` | `gcc_o2_lto` | +1.4% | 0.319 | 0.3144 | testsuite |
| `libmnl` | `gcc_o2_lto` | +1.4% | 0.232 | 0.2287 | testsuite |
| `gst-libav1.0` | `gcc_o2_lto` | +1.4% | 0.8057 | 0.7943 | testsuite |
| `glibmm2.68` | `gcc_o2_lto` | +1.4% | 0.7099 | 0.7 | testsuite |
| `jbig2dec` | `gcc_o2_lto` | +1.4% | 0.1723 | 0.1699 | testsuite |
| `openjpeg2` | `gcc_o2_lto` | +1.4% | 0.9076 | 0.8951 | custom-bench |
| `libogg` | `gcc_o2_lto_pgo` | +1.4% | 0.1824 | 0.1799 | testsuite |
| `ntfs-3g` | `gcc_o3_lto` | +1.3% | 0.1595 | 0.1574 | testsuite |
| `network-manager-applet` | `gcc_o2_lto` | +1.3% | 0.3876 | 0.3825 | testsuite |
| `gst-plugins-ugly1.0` | `gcc_o2_lto_ipapta` | +1.3% | 0.5517 | 0.5444 | testsuite |
| `libmspack` | `gcc_o2_lto` | +1.3% | 0.1778 | 0.1755 | testsuite |
| `openh264` | `gcc_o2_lto_ipapta` | +1.3% | 0.2276 | 0.2247 | testsuite |
| `jansson` | `gcc_o2_lto` | +1.3% | 1.0139 | 1.0011 | testsuite |
| `libplist` | `gcc_o3_lto` | +1.2% | 0.7356 | 0.7265 | testsuite |
| `xawtv` | `gcc_o2_lto` | +1.2% | 0.1626 | 0.1607 | testsuite |
| `libcairo-gobject-perl` | `gcc_o3_lto` | +1.2% | 0.1959 | 0.1936 | testsuite |
| `libplacebo` | `gcc_o3_lto` | +1.2% | 0.4674 | 0.462 | testsuite |
| `gobject-introspection` | `clang_o2_fulllto` | +1.1% | 2.6842 | 2.6532 | testsuite |
| `plymouth` | `gcc_o3_lto` | +1.1% | 0.3144 | 0.3109 | testsuite |
| `libgee-0.8` | `gcc_o2_lto` | +1.1% | 3.0971 | 3.063 | testsuite |
| `libnetfilter-conntrack` | `gcc_o2_lto` | +1.1% | 0.2651 | 0.2622 | testsuite |
| `librda` | `gcc_o2_lto` | +1.1% | 0.2761 | 0.2731 | testsuite |
| `celluloid` | `gcc_o2_lto` | +1.1% | 0.5643 | 0.5582 | testsuite |
| `popt` | `gcc_o2_lto` | +1.1% | 0.9434 | 0.9334 | testsuite |
| `a52dec` | `gcc_o2_lto` | +1.0% | 0.2068 | 0.2047 | testsuite |
| `inotify-tools` | `gcc_o2_lto` | +1.0% | 1.5019 | 1.4875 | testsuite |
| `libpwquality` | `gcc_o2_lto` | +0.9% | 0.3037 | 0.3009 | testsuite |
| `libao` | `gcc_o3_lto` | +0.9% | 0.1766 | 0.175 | testsuite |
| `nghttp3` | `gcc_o2_lto_ipapta` | +0.9% | 0.5479 | 0.5432 | testsuite |
| `libliftoff` | `gcc_o3_lto_ipapta` | +0.8% | 0.5781 | 0.5733 | testsuite |
| `pangomm2.48` | `gcc_o2_lto` | +0.8% | 0.3637 | 0.3607 | testsuite |
| `libxml-parser-perl` | `gcc_o3_lto_ipapta` | +0.8% | 0.526 | 0.5217 | testsuite |
| `bzip2` | `gcc_o2_lto_ipapta` | +0.8% | 0.7051 | 0.6994 | custom-bench |
| `clutter-gst-3.0` | `gcc_o2_lto` | +0.8% | 0.2372 | 0.2353 | testsuite |
| `yyjson` | `gcc_o2_lto` | +0.8% | 0.6737 | 0.6683 | testsuite |
| `libusb-1.0` | `clang_o2_fulllto_pgo_smf` | +0.8% | 2.8624 | 2.8398 | testsuite |
| `libgnomekbd` | `gcc_o2_lto_ipapta` | +0.8% | 0.1905 | 0.189 | testsuite |
| `libthai` | `gcc_o2_lto` | +0.8% | 0.1675 | 0.1662 | testsuite |
| `libavtp` | `gcc_o2_lto_ipapta` | +0.8% | 0.2085 | 0.2069 | testsuite |
| `man-db` | `gcc_o2` | +0.8% | 7.9493 | 7.9105 | testsuite |
| `libpipeline` | `gcc_o2_lto` | +0.7% | 0.3495 | 0.3469 | testsuite |
| `grep` | `gcc_o2_lto` | +0.7% | 0.0545 | 0.0541 | custom-bench |
| `tiff` | `clang_o2_fulllto` | +0.7% | 0.209 | 0.2075 | custom-bench |
| `lilv` | `gcc_o2_lto` | +0.7% | 0.5104 | 0.5068 | testsuite |
| `libevent` | `gcc_o3_lto_ipapta` | +0.7% | 0.2197 | 0.2182 | testsuite |
| `cups-filters` | `gcc_o2_lto` | +0.7% | 0.284 | 0.2821 | testsuite |
| `ocl-icd` | `gcc_o2_lto` | +0.7% | 0.5524 | 0.5487 | testsuite |
| `sord` | `gcc_o2_lto` | +0.7% | 0.2128 | 0.2114 | testsuite |
| `libcdio-paranoia` | `gcc_o2_lto` | +0.7% | 1.3095 | 1.301 | testsuite |
| `libdc1394` | `gcc_o2_lto` | +0.6% | 0.1723 | 0.1712 | testsuite |
| `libwacom` | `gcc_o2_lto` | +0.6% | 0.3147 | 0.3127 | testsuite |
| `cairomm` | `gcc_o2_lto` | +0.6% | 0.2206 | 0.2192 | testsuite |
| `mawk` | `gcc_o2_lto` | +0.6% | 0.1626 | 0.1616 | testsuite |
| `isl` | `gcc_o3_lto` | +0.6% | 7.2498 | 7.2081 | testsuite |
| `uchardet` | `gcc_o2_lto` | +0.5% | 0.1654 | 0.1645 | testsuite |
| `mate-desktop` | `gcc_o2_lto` | +0.5% | 0.1703 | 0.1694 | testsuite |
| `baobab` | `gcc_o2_lto` | +0.5% | 0.2205 | 0.2194 | testsuite |
| `libnma` | `gcc_o2_lto` | +0.5% | 0.3759 | 0.3741 | testsuite |
| `libcairo-perl` | `gcc_o2_lto` | +0.5% | 0.6106 | 0.6077 | testsuite |
| `libxshmfence` | `gcc_o3_lto` | +0.5% | 1.156 | 1.1507 | testsuite |
| `dav1d` | `gcc_o2_lto` | +0.4% | 0.2811 | 0.2799 | testsuite |
| `exif` | `gcc_o2_lto` | +0.4% | 1.1529 | 1.1481 | testsuite |
| `openfec` | `clang_o3_thinlto_pgo_smf` | +0.4% | 3.9133 | 3.8971 | testsuite |
| `xserver-xorg-input-libinput` | `gcc_o2_lto` | +0.4% | 0.2013 | 0.2005 | testsuite |
| `xcb-util-image` | `gcc_o2_lto` | +0.4% | 0.2327 | 0.2318 | testsuite |
| `atkmm1.6` | `gcc_o2_lto` | +0.3% | 0.3416 | 0.3404 | testsuite |
| `tar` | `gcc_o2_lto_ipapta` | +0.3% | 63.1826 | 65.0234 | testsuite |
| `zvbi` | `gcc_o2` | +0.3% | 2.0965 | 2.0893 | testsuite |
| `slang2` | `gcc_o3_lto_ipapta` | +0.3% | 23.8122 | 23.7327 | testsuite |
| `xdg-dbus-proxy` | `gcc_o2_lto` | +0.3% | 0.4231 | 0.4217 | testsuite |
| `webp-pixbuf-loader` | `gcc_o3_lto` | +0.3% | 0.7141 | 0.7118 | testsuite |
| `nautilus` | `gcc_o2_lto_ipapta` | +0.3% | 0.2288 | 0.2281 | testsuite |
| `xdotool` | `gcc_o2_lto` | +0.3% | 0.3936 | 0.3924 | testsuite |
| `dbus-python` | `gcc_o2_lto` | +0.3% | 4.6146 | 4.6013 | testsuite |
| `libgpiod` | `gcc_o2_lto` | +0.3% | 0.1709 | 0.1704 | testsuite |
| `zix` | `gcc_o2_lto` | +0.3% | 1.4577 | 1.4534 | testsuite |
| `logrotate` | `clang_o3_fulllto` | +0.3% | 11.9392 | 11.9072 | testsuite |
| `libunibreak` | `gcc_o2_lto` | +0.2% | 0.1581 | 0.1577 | testsuite |
| `speexdsp` | `gcc_o2_lto` | +0.2% | 0.2532 | 0.2526 | testsuite |
| `diffutils` | `clang_o2_fulllto` | +0.2% | 8.0185 | 8.0011 | testsuite |
| `wayland` | `gcc_o2_lto` | +0.2% | 4.8648 | 4.8548 | testsuite |
| `netplan.io` | `gcc_o2_lto` | +0.2% | 0.3797 | 0.3789 | testsuite |
| `libdecor-0` | `gcc_o2_lto` | +0.2% | 0.1901 | 0.1897 | testsuite |
| `libtasn1-6` | `gcc_o2_lto` | +0.2% | 1.0217 | 1.0197 | testsuite |
| `double-conversion` | `gcc_o2_lto_ipapta` | +0.2% | 0.3718 | 0.3711 | testsuite |
| `libvdpau` | `gcc_o3_lto_ipapta` | +0.2% | 0.3182 | 0.3176 | testsuite |
| `pulseaudio` | `gcc_o2_lto` | +0.2% | 0.2202 | 0.2198 | testsuite |
| `glib-networking` | `gcc_o2_lto_ipapta` | +0.2% | 3.3731 | 3.3678 | testsuite |
| `msgraph` | `gcc_o2_lto` | +0.1% | 0.3369 | 0.3364 | testsuite |
| `wayland-utils` | `gcc_o2_lto` | +0.1% | 0.2999 | 0.2995 | testsuite |
| `shaderc` | `gcc_o2_lto` | +0.1% | 0.1827 | 0.1825 | testsuite |
| `libtimezonemap` | `gcc_o2_lto` | +0.1% | 0.3942 | 0.3939 | testsuite |
| `libglib-object-introspection-perl` | `gcc_o2_lto_ipapta` | +0.1% | 1.1045 | 1.1036 | testsuite |
| `pavucontrol` | `gcc_o2_lto_ipapta` | +0.1% | 0.329 | 0.3288 | testsuite |
| `appstream` | `gcc_o2_lto` | +0.1% | 25.0232 | 25.0109 | testsuite |
| `cairo` | `gcc_o2_lto` | +0.1% | 0.2173 | 0.2172 | custom-bench |
| `mjpegtools` | `gcc_o2_lto_ipapta` | +0.1% | 0.1909 | 0.1908 | testsuite |
| `libfido2` | `gcc_o2_lto` | +0.0% | 10.1148 | 10.1109 | testsuite |
| `libgweather4` | `gcc_o2_lto` | +0.0% | 6.0001 | 5.9997 | testsuite |
| `btop` | `gcc_o2_lto` | -0.0% | 0.4164 | 0.4165 | testsuite |
| `lsof` | `gcc_o2_lto` | -0.0% | 13.3631 | 13.3674 | testsuite |
| `wlroots` | `gcc_o3_lto` | -0.1% | 0.2056 | 0.2057 | testsuite |
| `libsixel` | `gcc_o2_lto` | -0.1% | 0.1876 | 0.1877 | testsuite |
| `libsoup2.4` | `gcc_o2_lto` | -0.1% | 13.2585 | 13.2664 | testsuite |
| `fstrm` | `gcc_o3_lto_ipapta` | -0.1% | 3.6269 | 3.6291 | testsuite |
| `libmaxminddb` | `gcc_o2_lto` | -0.1% | 0.1708 | 0.1709 | testsuite |
| `alsa-utils` | `gcc_o2_lto` | -0.1% | 7.4984 | 7.5048 | testsuite |
| `libxmlb` | `gcc_o2_lto_ipapta` | -0.1% | 0.5537 | 0.5542 | testsuite |
| `cairomm1.16` | `gcc_o2_lto` | -0.1% | 0.403 | 0.4034 | testsuite |
| `json-glib` | `gcc_o2_lto` | -0.1% | 1.3075 | 1.309 | testsuite |
| `libarchive` | `gcc_o2_lto` | -0.1% | 0.6008 | 0.6015 | custom-bench |
| `zlib` | `clang_o3_fulllto` | -0.2% | 0.7097 | 0.7111 | custom-bench |
| `libxcvt` | `gcc_o2_lto` | -0.2% | 0.2982 | 0.2988 | testsuite |
| `rtkit` | `gcc_o2_lto_ipapta` | -0.2% | 0.3593 | 0.3602 | testsuite |
| `libsigc++-3.0` | `gcc_o2_lto` | -0.3% | 0.5152 | 0.5167 | testsuite |
| `sratom` | `gcc_o2_lto` | -0.3% | 0.1998 | 0.2004 | testsuite |
| `mesa-demos` | `gcc_o2_lto` | -0.3% | 0.1916 | 0.1922 | testsuite |
| `libteam` | `gcc_o2_lto_ipapta` | -0.3% | 0.1708 | 0.1714 | testsuite |
| `sane-backends` | `gcc_o2_lto` | -0.4% | 0.4971 | 0.4901 | testsuite |
| `gnome-disk-utility` | `gcc_o3_lto_ipapta` | -0.4% | 0.3762 | 0.3776 | testsuite |
| `libmtp` | `gcc_o2_lto` | -0.4% | 0.6963 | 0.699 | testsuite |
| `7zip` | `gcc_o3_lto` | -0.5% | 0.454 | 0.4561 | custom-bench |
| `pcsc-lite` | `gcc_o2_lto` | -0.5% | 0.36 | 0.3618 | testsuite |
| `mpclib3` | `clang_o2_thinlto` | -0.5% | 4.8423 | 4.8677 | testsuite |
| `libfile-fcntllock-perl` | `clang_o3_thinlto` | -0.5% | 6.1602 | 6.1923 | testsuite |
| `libxt` | `clang_o3_thinlto_pgo_smf` | -0.5% | 3.2194 | 3.2365 | testsuite |
| `geoclue-2.0` | `gcc_o2_lto` | -0.5% | 0.339 | 0.3408 | testsuite |
| `usbutils` | `gcc_o2_lto` | -0.5% | 0.1855 | 0.1865 | testsuite |
| `libcap-ng` | `clang_o3_thinlto_pgo_smf` | -0.6% | 3.3548 | 3.3737 | testsuite |
| `libglib-perl` | `gcc_o2_lto` | -0.6% | 2.993 | 3.0099 | testsuite |
| `libdatrie` | `gcc_o2_lto` | -0.6% | 0.2445 | 0.2459 | testsuite |
| `raqm` | `gcc_o2_lto` | -0.6% | 1.7006 | 1.7104 | testsuite |
| `libproxy` | `gcc_o2_lto` | -0.6% | 0.2663 | 0.2679 | testsuite |
| `libxml++2.6` | `gcc_o2_lto` | -0.6% | 0.3914 | 0.3938 | testsuite |
| `libinput` | `clang_o2_fulllto_pgo_smf` | -0.6% | 3.5193 | 3.5414 | testsuite |
| `dosfstools` | `gcc_o2_lto_ipapta` | -0.6% | 0.176 | 0.1771 | testsuite |
| `libnl3` | `gcc_o2_lto` | -0.7% | 0.2237 | 0.2252 | testsuite |
| `libdca` | `gcc_o2_lto` | -0.7% | 0.1865 | 0.1878 | testsuite |
| `liblc3` | `gcc_o2_lto` | -0.7% | 0.2821 | 0.2841 | testsuite |
| `pangomm` | `gcc_o2_lto` | -0.8% | 0.2895 | 0.2917 | testsuite |
| `desktop-file-utils` | `gcc_o2_lto` | -0.8% | 0.1848 | 0.1863 | testsuite |
| `hunspell` | `gcc_o2_lto` | -0.8% | 4.2441 | 4.279 | testsuite |
| `patch` | `gcc_o2_lto` | -0.8% | 1.3257 | 1.337 | testsuite |
| `xdg-desktop-portal-wlr` | `gcc_o2_lto_ipapta` | -0.9% | 0.1863 | 0.1879 | testsuite |
| `gtk-layer-shell` | `clang_o2_fulllto_pgo_smf` | -0.9% | 6.0191 | 6.0715 | testsuite |
| `evolution-ews` | `gcc_o2_lto` | -1.0% | 0.2059 | 0.208 | testsuite |
| `cwidget` | `clang_o3_thinlto_pgo_smf` | -1.5% | 2.5166 | 2.5542 | testsuite |
| `labwc` | `gcc_o2_lto` | -1.5% | 0.3541 | 0.3595 | testsuite |
| `libtheora` | `gcc_o2_lto` | -1.6% | 0.3236 | 0.3286 | testsuite |
| `gnome-online-accounts` | `gcc_o2_lto_ipapta` | -1.6% | 0.3469 | 0.3523 | testsuite |
| `zenity` | `gcc_o2_lto` | -1.7% | 0.3499 | 0.3559 | testsuite |
| `libgxps` | `gcc_o2_lto` | -1.9% | 0.2992 | 0.3048 | testsuite |
| `libhtml-parser-perl` | `gcc_o2_lto` | -2.6% | 2.3583 | 2.4186 | testsuite |
| `libdisplay-info` | `gcc_o2_lto` | -3.0% | 0.3851 | 0.3968 | testsuite |
| `psmisc` | `gcc_o2_lto` | -6.9% | 1.6906 | 1.8078 | testsuite |
| `gdisk` | `gcc_o2_lto` | +0.0% | 16.5273 | 16.5267 | testsuite |
| `gssdp` | `gcc_o2_lto` | +0.0% | 20.9991 | 20.9988 | testsuite |
| `farmhash` | `gcc_o2_lto` | +0.0% | 0.2263 | 0.2263 | testsuite |
| `yajl` | `gcc_o2_lto` | +0.0% | 2.1115 | 2.1115 | testsuite |
| `librest` | `gcc_o2_lto` | +0.0% | 0.2037 | 0.2037 | testsuite |
| `libgudev` | `gcc_o2_lto` | +0.0% | 0.1873 | 0.1873 | testsuite |

## 📦 Debian Stock (No Automated CPU Benchmark Yet)

1 packages have no automated CPU benchmark and stay cleanly on official Debian/Pi OS Stock unless a benchmark is added.

## ❌ Failed Packages

- `mozjs128`: 0_stock: split=test runs=[0.232, 0.23, 0.229]
