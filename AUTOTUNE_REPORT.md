# LMDE 7 ARM64 (Pi 5) — Autotune Performance Report (v5 Full Cortex-A76 + Split-PGO)

- **Updated:** 2026-12-27 11:30:13 UTC
- **Toolchain:** GCC `gcc (Debian 14.2.0-19) 14.2.0` · Clang `Debian clang version 22.1.8 (1~deb13u5)`
- **Progress:** **762 / 762** packages tested (100.0%)
- **Dynamic Pool (19 workers):** `W1:11 · W2:73 · W3:50 · W4:4 · W5:7 · W6:60 · W7:63 · W8:80 · W9:53 · W10:54 · W11:64 · W12:63 · W13:87 · W14:78 · W15:58 · W16:1 · W17:1 · W18:1 · W19:2`
- **Currently Building (19 active):** `W1:ffmpeg · W2:jpeg-xl · W3:findutils · W4:glslang · W5:libidn · W6:x265 · W7:appstream · W8:slang2 · W9:svt-av1 · W10:libgdata · W11:pcre2 · W12:libsdl2 · W13:isl · W14:glibmm2.4 · W15:librist · W16:mozjs128 · W17:librsvg · W18:lxml · W21:mkvtoolnix`
- **Keep Optimized (provably beats Stock & `stock_a76`):** 92
- **Keep `stock_a76` (pure upstream flags + `-mcpu=cortex-a76+crypto`):** 1
- **Keep Mandatory Mint/LMDE ARM64:** 41
- **Stock by Security Policy (constant-time crypto / SUID-root):** 0
- **Stock by Hardware Core (Kernel / Mesa / Glibc / PipeWire / Firmware):** 0
- **Drop → Debian Stock:** 256
- **Legacy Stock (v4 unmeasured):** 368
- **Failed:** 4

## 🏆 Top Measured Speedups vs. Stock Debian/Pi OS & Current LMDE

| Package | Winner | vs Stock | Multi-Run Med | vs Current LMDE | Stock (s) | Winner (s) | `.text` (KB) | Method / PGO |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `libunwind` | `gcc_o3_lto` | **+76.0%** | +76.3% (2×) | **+75.9%** | 10.3538 | 2.4806 | 117.0 | testsuite |
| `coreutils` | `clang_o3_thinlto_cspgo_smf` | **+43.1%** | +43.0% (3×) | **+5.5%** | 0.1473 | 0.0839 | 2600.3 | custom-bench (cspgo_split) |
| `babl` | `gcc_o3_lto` | **+40.7%** | +31.3% (2×) | **+41.5%** | 2.289 | 1.357 | 459.6 | testsuite |
| `jq` | `clang_o2_thinlto_pgo_smf` | **+31.6%** | +32.1% (2×) | **-5.6%** | 0.2799 | 0.1915 | 240.4 | custom-bench (custom_split) |
| `icu` | `clang_o2_thinlto_cspgo_smf` | **+30.4%** | +30.4% (3×) | **-12.1%** | 0.7096 | 0.4939 | 3040.9 | custom-bench (cspgo_split) |
| `sphinxbase` | `gcc_o3_lto_pgo` | **+29.6%** | - | n/a | 3.0893 | 2.1733 | 426.5 | testsuite (check_unsplit) |
| `gawk` | `clang_o3_thinlto_pgo_smf` | **+29.6%** | +29.6% (2×) | **-1.9%** | 0.3738 | 0.2631 | 540.6 | custom-bench (custom_split) |
| `gst-plugins-base1.0` | `gcc_o3_lto` | **+27.7%** | - | n/a | 4.755 | 3.4399 | 3742.8 | custom-bench |
| `lzo2` | `clang_o2_thinlto` | **+25.8%** | +25.8% (2×) | n/a | 16.376 | 12.1485 | 132.9 | testsuite |
| `bash` | `clang_o3_thinlto_cspgo_smf` | **+25.6%** | +25.5% (3×) | **+0.3%** | 0.3433 | 0.2547 | 2454.8 | custom-bench (cspgo_split) |
| `dash` | `clang_o3_thinlto` | **+23.3%** | +20.2% (2×) | **+2.2%** | 0.4136 | 0.3172 | 133.3 | custom-bench |
| `sqlite3` | `clang_o3_thinlto_pgo_smf` | **+20.2%** | +20.9% (2×) | **+15.8%** | 0.607 | 0.4845 | 8613.6 | custom-bench (custom_split) |
| `vim` | `clang_o2_thinlto_pgo_smf` | **+19.8%** | - | n/a | 0.25 | 0.2004 | 12859.6 | custom-bench (custom_split) |
| `expat` | `clang_o2_thinlto_cspgo_smf` | **+18.3%** | +15.1% (3×) | **+18.0%** | 16.6454 | 13.6042 | 298.6 | testsuite (cspgo_unsplit) |
| `xz-utils` | `clang_o2_fulllto_cspgo_smf` | **+17.9%** | +17.9% (2×) | n/a | 1.6663 | 1.368 | 254.4 | custom-bench (cspgo_split) |
| `libva` | `gcc_o3_lto_pgo` | **+17.1%** | +9.1% (2×) | n/a | 0.2353 | 0.1951 | 155.6 | testsuite (check_unsplit) |
| `babeltrace` | `clang_o2_fulllto` | **+16.1%** | +15.7% (2×) | **+16.4%** | 2.1877 | 1.836 | 293.0 | testsuite |
| `libzstd` | `clang_o2_thinlto_cspgo_smf` | **+15.2%** | +15.0% (2×) | n/a | 0.4425 | 0.3754 | 1747.7 | custom-bench (cspgo_split) |
| `libcdio` | `gcc_o3_lto_ipapta` | **+14.3%** | - | n/a | 0.8872 | 0.76 | 184.0 | testsuite |
| `bubblewrap` | `gcc_o2_lto_ipapta` | **+14.3%** | - | n/a | 0.4522 | 0.3874 | 32.0 | testsuite |
| `aom` | `clang_o3_fulllto_cspgo_smf` | **+13.8%** | +14.3% (2×) | **+6.6%** | 0.6353 | 0.5474 | 4571.3 | custom-bench (cspgo_split) |
| `ffmpeg` | `gcc_o3_lto` | **+13.7%** | +13.9% (2×) | **+13.4%** | 1.2874 | 1.1106 | 22876.1 | custom-bench |
| `libsoxr` | `clang_o3_thinlto_dsp_pgo_smf` | **+13.5%** | +13.8% (2×) | **-2.1%** | 0.0883 | 0.0764 | 112.1 | custom-bench (custom_split) |
| `glslang` | `clang_o2_fulllto_pgo_smf` | **+13.2%** | +15.8% (2×) | n/a | 6.9714 | 6.0535 | 5837.8 | testsuite (check_unsplit) |
| `pixman` | `gcc_o3_lto_ipapta` | **+13.0%** | +13.3% (3×) | **+13.4%** | 35.0972 | 30.4173 | 834.0 | testsuite |
| `gupnp-igd` | `gcc_o3_lto` | **+13.0%** | - | n/a | 9.0655 | 7.8837 | 12.3 | testsuite |
| `mpfr4` | `clang_o3_thinlto_pgo_smf` | **+12.2%** | +11.1% (3×) | n/a | 6.0869 | 5.3462 | 739.0 | testsuite (check_unsplit) |
| `libwebp` | `clang_o2_fulllto_pgo_smf` | **+12.1%** | +13.1% (2×) | **-2.4%** | 0.6211 | 0.5457 | 744.5 | custom-bench (custom_split) |
| `vulkan-loader` | `clang_o2_fulllto` | **+12.1%** | +11.8% (2×) | **+11.3%** | 0.4994 | 0.4391 | 290.7 | testsuite |
| `libqrtr-glib` | `clang_o3_thinlto_pgo_smf` | **+11.8%** | +12.9% (2×) | **+11.3%** | 2.2548 | 1.9879 | 12.0 | testsuite (check_unsplit) |
| `freetype` | `clang_o3_fulllto_pgo_smf` | **+11.0%** | +10.9% (2×) | **-0.1%** | 0.1118 | 0.0995 | 1346.8 | custom-bench (custom_split) |
| `qrencode` | `clang_o3_fulllto` | **+10.5%** | - | n/a | 6.0573 | 5.4186 | 58.4 | testsuite |
| `zsh` | `gcc_o3_lto` | **+10.3%** | +10.1% (2×) | **+1.1%** | 0.1137 | 0.102 | 3567.4 | custom-bench |
| `wavpack` | `clang_o3_thinlto_pgo_smf` | **+10.1%** | +7.4% (2×) | **+3.5%** | 0.1327 | 0.1193 | 262.1 | custom-bench (custom_split) |
| `sed` | `clang_o3_thinlto_cspgo_smf` | **+10.0%** | +10.6% (2×) | **-1.5%** | 0.0977 | 0.0879 | 79.6 | custom-bench (cspgo_split) |
| `harfbuzz` | `clang_o3_thinlto` | **+10.0%** | +8.8% (3×) | **+8.9%** | 11.2006 | 9.8156 | 2126.2 | testsuite |
| `flac` | `clang_o3_thinlto_pgo_smf` | **+9.9%** | +11.4% (2×) | **+0.6%** | 0.2153 | 0.1939 | 334.2 | custom-bench (custom_split) |
| `jbigkit` | `clang_o2_fulllto_pgo_smf` | **+9.8%** | +9.8% (2×) | **+2.7%** | 4.4131 | 3.9804 | 58.8 | testsuite (check_unsplit) |
| `jpeg-xl` | `gcc_o3_lto` | **+9.4%** | +11.4% (2×) | **+9.8%** | 0.49 | 0.4441 | 23949.3 | testsuite |
| `yelp` | `gcc_o2_lto_ipapta_pgo` | **+8.9%** | - | n/a | 0.1654 | 0.1506 | 171.7 | testsuite (check_unsplit) |
| `kbd` | `gcc_o3_lto_ipapta` | **+8.6%** | +7.4% (2×) | **+8.8%** | 0.566 | 0.5175 | 160.9 | testsuite |
| `libidn2` | `gcc_o3_lto` | **+8.5%** | +8.7% (3×) | **+0.3%** | 1.9786 | 1.807 | 19.9 | testsuite |
| `spirv-tools` | `gcc_o2_lto_ipapta` | **+8.3%** | +8.3% (3×) | **+5.7%** | 0.1622 | 0.1487 | 6169.8 | custom-bench |
| `lame` | `clang_o3_dsp_pgo_smf` | **+8.2%** | +8.6% (2×) | **-1.1%** | 0.0778 | 0.0714 | 259.4 | custom-bench (custom_split) |
| `libvpx` | `clang_o2_fulllto_cspgo_smf` | **+8.0%** | +8.5% (3×) | **+0.7%** | 0.9508 | 0.8748 | 2372.7 | custom-bench (cspgo_split) |
| `pcre2` | `clang_o2_fulllto_pgo_smf` | **+8.0%** | +6.7% (2×) | **+8.4%** | 9.3812 | 8.6331 | 1847.8 | testsuite (check_unsplit) |
| `gnome-themes-extra` | `gcc_o3_lto_ipapta_pgo` | **+7.5%** | - | n/a | 0.3437 | 0.3181 | 1.7 | testsuite (check_unsplit) |
| `lcms2` | `gcc_o3_lto` | **+7.1%** | +7.1% (3×) | **+7.2%** | 57.8836 | 53.832 | 470.3 | testsuite |
| `libxml2` | `clang_o2_pgo_smf` | **+7.0%** | +6.8% (2×) | **-2.0%** | 0.1538 | 0.1431 | 1061.2 | custom-bench (custom_split) |
| `orc` | `gcc_o3_lto_ipapta` | **+6.6%** | +4.8% (2×) | n/a | 0.507 | 0.4735 | 793.3 | testsuite |
| `gettext` | `gcc_o3_lto` | **+5.9%** | +5.9% (2×) | n/a | 51.7775 | 50.4887 | 1372.6 | testsuite |
| `glib2.0` | `clang_o3_thinlto_pgo_smf` | **+5.7%** | +6.0% (3×) | **+4.9%** | 0.1083 | 0.1021 | 5776.1 | custom-bench (custom_split) |
| `snappy` | `gcc_o2_lto_ipapta` | **+5.5%** | +4.0% (2×) | n/a | 3.6646 | 3.4612 | 19.6 | testsuite |
| `qpdf` | `clang_o2_thinlto_pgo_smf` | **+5.4%** | +5.7% (3×) | **+3.8%** | 0.1044 | 0.0985 | 1994.4 | custom-bench (custom_split) |
| `vte2.91` | `gcc_o3_lto` | **+5.4%** | +5.4% (3×) | **+5.3%** | 22.2435 | 21.0523 | 906.9 | testsuite |
| `wtmpdb` | `gcc_o3_lto` | **+5.3%** | - | n/a | 0.4227 | 0.4001 | 20.0 | testsuite |
| `cifs-utils` | `gcc_o2_pgo` | **+5.2%** | - | n/a | 0.1639 | 0.1553 | 83.6 | testsuite (check_unsplit) |
| `raptor2` | `clang_o2_pgo_smf` | **+5.2%** | - | n/a | 30.8651 | 29.2492 | 224.0 | testsuite (check_unsplit) |
| `libepoxy` | `gcc_o3_lto` | **+5.1%** | - | n/a | 0.4279 | 0.4061 | 513.6 | testsuite |
| `libpng1.6` | `clang_o3_pgo_smf` | **+5.0%** | +5.0% (2×) | **-0.1%** | 13.9447 | 13.2406 | 197.5 | testsuite (check_unsplit) |
| `shared-mime-info` | `gcc_o3_lto_ipapta` | **+4.9%** | - | n/a | 0.7031 | 0.6689 | 48.2 | testsuite |
| `metacity` | `gcc_o2_lto` | **+4.7%** | - | n/a | 0.2582 | 0.246 | 356.0 | testsuite |
| `alsa-lib` | `gcc_o3_lto_ipapta` | **+4.5%** | - | n/a | 0.4152 | 0.3967 | 898.4 | testsuite |
| `libsndfile` | `clang_o3_fulllto_pgo_smf` | **+4.3%** | +2.7% (2×) | n/a | 9.9821 | 9.5527 | 474.6 | testsuite (check_unsplit) |
| `ossp-uuid` | `gcc_o2_lto_ipapta` | **+4.3%** | - | n/a | 2.379 | 2.2766 | 21.2 | testsuite |
| `gtk+3.0` | `clang_o2_thinlto` | **+4.1%** | - | n/a | 0.547 | 0.5244 | 6019.8 | custom-bench |
| `groff` | `clang_o3_thinlto_cspgo_smf` | **+4.1%** | - | n/a | 3.593 | 3.4453 | 2085.8 | testsuite (cspgo_unsplit) |
| `seatd` | `gcc_o2_lto_ipapta` | **+4.1%** | - | n/a | 0.3248 | 0.3116 | 54.5 | testsuite |
| `libass` | `gcc_o2_lto_ipapta` | **+4.0%** | +2.5% (2×) | n/a | 0.2101 | 0.2016 | 149.7 | testsuite |
| `mate-panel` | `gcc_o3_lto_ipapta` | **+4.0%** | +3.7% (2×) | n/a | 1.5334 | 1.4541 | 630.1 | testsuite |
| `exempi` | `gcc_o2_lto_ipapta_pgo` | **+4.0%** | +4.0% (3×) | **+4.6%** | 0.2886 | 0.2772 | 1153.2 | testsuite (check_unsplit) |
| `libgphoto2` | `gcc_o2_lto_ipapta` | **+4.0%** | +3.3% (2×) | n/a | 0.5062 | 0.4862 | 895.5 | testsuite |
| `brotli` | `clang_o3_thinlto` | **+3.9%** | - | n/a | 0.213 | 0.2046 | 756.6 | custom-bench |
| `xdg-desktop-portal-gtk` | `gcc_o2_lto` | **+3.9%** | - | n/a | 0.3166 | 0.3042 | 108.6 | testsuite |
| `libvorbis` | `clang_o2_fulllto_cspgo_smf` | **+3.8%** | - | n/a | 2.4448 | 2.3521 | 156.9 | testsuite (cspgo_unsplit) |
| `protobuf-c` | `gcc_o3_lto_ipapta` | **+3.7%** | - | n/a | 0.2599 | 0.2502 | 116.4 | testsuite |
| `tar` | `clang_o2_fulllto` | **+3.7%** | +2.1% (3×) | n/a | 63.5416 | 62.6037 | 354.1 | testsuite |
| `libnftnl` | `gcc_o3_lto` | **+3.6%** | +3.6% (2×) | **+2.4%** | 0.2577 | 0.2485 | 128.9 | testsuite |
| `libimobiledevice-glue` | `gcc_o3_lto_ipapta` | **+3.6%** | - | n/a | 0.1512 | 0.1458 | 55.2 | testsuite |
| `xxhash` | `clang_o3_thinlto` | **+3.5%** | - | n/a | 0.0539 | 0.052 | 78.2 | custom-bench |
| `spandsp` | `gcc_o2_lto_ipapta` | **+3.5%** | - | n/a | 0.1949 | 0.1881 | 362.8 | testsuite |
| `x265` | `gcc_o2_lto_ipapta` | **+3.5%** | - | n/a | 0.5365 | 0.518 | 7619.9 | custom-bench |
| `libdeflate` | `clang_o3_fulllto_pgo_smf` | **+3.4%** | - | n/a | 0.306 | 0.2956 | 79.6 | custom-bench (custom_split) |
| `pthreadpool` | `clang_o3_fulllto` | **+3.4%** | +4.2% (2×) | **+8.4%** | 1.7269 | 1.6685 | 48.2 | testsuite |
| `perl` | `gcc_o3_lto` | **+3.4%** | - | n/a | 0.1821 | 0.176 | 13583.3 | custom-bench |
| `device-tree-compiler` | `gcc_o2_lto_ipapta` | **+3.4%** | - | n/a | 2.9234 | 2.8256 | 172.1 | testsuite |
| `speex` | `gcc_o2_lto` | **+3.3%** | +2.1% (2×) | n/a | 0.2708 | 0.2618 | 89.9 | testsuite |
| `libltc` | `gcc_o2_lto_pgo` | **+3.3%** | - | n/a | 0.2098 | 0.2029 | 14.2 | testsuite (check_unsplit) |
| `zbar` | `gcc_o3_lto` | **+3.3%** | +3.1% (2×) | n/a | 12.9705 | 12.5451 | 384.6 | testsuite |
| `cpio` | `gcc_o3_lto_ipapta` | **+3.2%** | - | n/a | 0.4866 | 0.4708 | 157.9 | testsuite |
| `svt-av1` | `clang_o2_thinlto_cspgo_smf` | **+3.2%** | - | n/a | 0.2769 | 0.268 | 2872.9 | custom-bench (cspgo_split) |
| `gzip` | `clang_o2_thinlto_pgo_smf` | **+3.0%** | +3.1% (2×) | **+0.4%** | 0.6789 | 0.6583 | 67.9 | custom-bench (custom_split) |

## 🧱 `stock_a76` Base System (1 packages — 1 measured, 0 build-verified)

| Package | `stock_a76` vs Stock | Stock (s) | `stock_a76` (s) | `.text` (KB) | Method |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `lz4` | **+0.07%** | 0.5335 | 0.5331 | 170.3 | custom-bench |

## 🧹 Dropped → Debian Stock (Equal or < +3%)

| Package | Best Built Variant | vs Stock | Stock (s) | Best Built (s) | Method |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `html2text` | `gcc_o3_lto_ipapta_pgo` | +3.0% | 0.2458 | 0.2385 | testsuite |
| `ngtcp2` | `gcc_o3_lto_ipapta` | +2.9% | 0.6969 | 0.6767 | testsuite |
| `libdrm` | `gcc_o3_lto_ipapta` | +2.9% | 0.7916 | 0.769 | testsuite |
| `nghttp2` | `gcc_o2_lto` | +2.8% | 0.5743 | 0.553 | testsuite |
| `slurp` | `gcc_o2_lto` | +2.8% | 0.3082 | 0.2995 | testsuite |
| `libimagequant` | `gcc_o2_lto` | +2.8% | 0.1624 | 0.1579 | custom-bench |
| `chromaprint` | `gcc_o2_lto` | +2.7% | 0.3175 | 0.3088 | testsuite |
| `rsync` | `clang_o3_fulllto` | +2.7% | 52.0149 | 50.5924 | testsuite |
| `libxslt` | `clang_o2_fulllto` | +2.7% | 16.5815 | 16.1302 | testsuite |
| `opus` | `gcc_o3_lto` | +2.6% | 33.1993 | 32.2597 | testsuite |
| `libexif` | `gcc_o2_lto` | +2.5% | 0.5507 | 0.5368 | testsuite |
| `mpg123` | `clang_o3_fulllto_pgo_smf` | +2.5% | 0.3639 | 0.3548 | testsuite |
| `libva-utils` | `gcc_o2_lto_ipapta_pgo` | +2.5% | 0.2041 | 0.199 | testsuite |
| `python3.13` | `gcc_o2_lto` | +2.5% | 0.0659 | 0.0643 | custom-bench |
| `liburcu` | `gcc_o2_lto` | +2.5% | 0.6981 | 0.6808 | testsuite |
| `libgsf` | `gcc_o3_lto_ipapta_pgo` | +2.5% | 0.4111 | 0.4009 | testsuite |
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
| `7zip` | `gcc_o2_lto` | +1.9% | 0.4423 | 0.4551 | custom-bench |
| `malcontent` | `gcc_o2_lto` | +1.9% | 0.4741 | 0.4651 | testsuite |
| `libjpeg-turbo` | `clang_o2` | +1.9% | 0.18 | 0.1766 | custom-bench |
| `libgdata` | `gcc_o2_lto` | +1.9% | 3.5079 | 3.4419 | testsuite |
| `libbluray` | `gcc_o3_lto_ipapta` | +1.9% | 0.7816 | 0.7669 | testsuite |
| `libchamplain` | `gcc_o3_lto` | +1.9% | 0.3712 | 0.3643 | testsuite |
| `librsvg` | `clang_o2` | +1.9% | 6.6305 | 6.5081 | testsuite |
| `libnvme` | `gcc_o2_lto_ipapta` | +1.9% | 1.0299 | 1.0108 | testsuite |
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
| `gmp` | `gcc_o2_lto` | +1.6% | 5.6814 | 5.5899 | testsuite |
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
| `ghostscript` | `gcc_o2_lto_ipapta` | +1.4% | 0.345 | 0.3403 | testsuite |
| `pocketsphinx` | `gcc_o2_lto` | +1.4% | 20.8588 | 20.5779 | testsuite |
| `ntfs-3g` | `gcc_o3_lto` | +1.3% | 0.1595 | 0.1574 | testsuite |
| `network-manager-applet` | `gcc_o2_lto` | +1.3% | 0.3876 | 0.3825 | testsuite |
| `gst-plugins-ugly1.0` | `gcc_o2_lto_ipapta` | +1.3% | 0.5517 | 0.5444 | testsuite |
| `libmspack` | `gcc_o2_lto` | +1.3% | 0.1778 | 0.1755 | testsuite |
| `findutils` | `clang_o2_fulllto_pgo_smf` | +1.3% | 28.4009 | 28.0409 | testsuite |
| `openh264` | `gcc_o2_lto_ipapta` | +1.3% | 0.2276 | 0.2247 | testsuite |
| `jansson` | `gcc_o2_lto` | +1.3% | 1.0139 | 1.0011 | testsuite |
| `libplist` | `gcc_o3_lto` | +1.2% | 0.7356 | 0.7265 | testsuite |
| `rubberband` | `clang_o3_thinlto_dsp_pgo_smf` | +1.2% | 5.177 | 5.1132 | testsuite |
| `xawtv` | `gcc_o2_lto` | +1.2% | 0.1626 | 0.1607 | testsuite |
| `libcairo-gobject-perl` | `gcc_o3_lto` | +1.2% | 0.1959 | 0.1936 | testsuite |
| `libplacebo` | `gcc_o3_lto` | +1.2% | 0.4674 | 0.462 | testsuite |
| `gobject-introspection` | `clang_o2_fulllto` | +1.1% | 2.6842 | 2.6532 | testsuite |
| `plymouth` | `gcc_o3_lto` | +1.1% | 0.3144 | 0.3109 | testsuite |
| `libgee-0.8` | `gcc_o2_lto` | +1.1% | 3.0971 | 3.063 | testsuite |
| `librda` | `gcc_o2_lto` | +1.1% | 0.2761 | 0.2731 | testsuite |
| `libnetfilter-conntrack` | `gcc_o2_lto` | +1.1% | 0.2651 | 0.2622 | testsuite |
| `celluloid` | `gcc_o2_lto` | +1.1% | 0.5643 | 0.5582 | testsuite |
| `popt` | `gcc_o2_lto` | +1.1% | 0.9434 | 0.9334 | testsuite |
| `libidn` | `gcc_o3_lto_ipapta` | +1.0% | 0.6703 | 0.6634 | testsuite |
| `a52dec` | `gcc_o2_lto` | +1.0% | 0.2068 | 0.2047 | testsuite |
| `inotify-tools` | `gcc_o2_lto` | +1.0% | 1.5019 | 1.4875 | testsuite |
| `libpwquality` | `gcc_o2_lto` | +0.9% | 0.3037 | 0.3009 | testsuite |
| `libx11` | `gcc_o2_lto` | +0.9% | 0.4646 | 0.4613 | testsuite |
| `libao` | `gcc_o3_lto` | +0.9% | 0.1766 | 0.175 | testsuite |
| `evolution-data-server` | `gcc_o2_lto` | +0.9% | 2.4651 | 2.4447 | testsuite |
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
| `libxcb` | `gcc_o2_lto` | +0.8% | 0.5707 | 0.5704 | testsuite |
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
| `kms++` | `gcc_o2_lto` | +0.6% | 0.3286 | 0.3265 | testsuite |
| `libdc1394` | `gcc_o2_lto` | +0.6% | 0.1723 | 0.1712 | testsuite |
| `libwacom` | `gcc_o2_lto` | +0.6% | 0.3147 | 0.3127 | testsuite |
| `cairomm` | `gcc_o2_lto` | +0.6% | 0.2206 | 0.2192 | testsuite |
| `mawk` | `gcc_o2_lto` | +0.6% | 0.1626 | 0.1616 | testsuite |
| `isl` | `gcc_o3_lto` | +0.6% | 7.2498 | 7.2081 | testsuite |
| `cdrdao` | `gcc_o2_lto` | +0.6% | 0.1618 | 0.1609 | testsuite |
| `dpkg` | `gcc_o2_lto` | +0.5% | 13.1305 | 12.9862 | testsuite |
| `slang2` | `gcc_o3_lto_ipapta` | +0.5% | 23.9065 | 23.7771 | testsuite |
| `uchardet` | `gcc_o2_lto` | +0.5% | 0.1654 | 0.1645 | testsuite |
| `mate-desktop` | `gcc_o2_lto` | +0.5% | 0.1703 | 0.1694 | testsuite |
| `gupnp` | `clang_o2_thinlto` | +0.5% | 46.4483 | 46.215 | testsuite |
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
| `zvbi` | `gcc_o2` | +0.3% | 2.0965 | 2.0893 | testsuite |
| `xdg-dbus-proxy` | `gcc_o2_lto` | +0.3% | 0.4231 | 0.4217 | testsuite |
| `libunistring` | `gcc_o3_lto` | +0.3% | 12.2334 | 12.3248 | testsuite |
| `webp-pixbuf-loader` | `gcc_o3_lto` | +0.3% | 0.7141 | 0.7118 | testsuite |
| `nautilus` | `gcc_o2_lto_ipapta` | +0.3% | 0.2288 | 0.2281 | testsuite |
| `xdotool` | `gcc_o2_lto` | +0.3% | 0.3936 | 0.3924 | testsuite |
| `libgpiod` | `gcc_o2_lto` | +0.3% | 0.1709 | 0.1704 | testsuite |
| `dbus-python` | `gcc_o2_lto` | +0.3% | 4.6146 | 4.6013 | testsuite |
| `zix` | `gcc_o2_lto` | +0.3% | 1.4577 | 1.4534 | testsuite |
| `logrotate` | `clang_o3_fulllto` | +0.3% | 11.9392 | 11.9072 | testsuite |
| `nano` | `gcc_o2_lto` | +0.2% | 0.1935 | 0.1967 | testsuite |
| `libunibreak` | `gcc_o2_lto` | +0.2% | 0.1581 | 0.1577 | testsuite |
| `speexdsp` | `gcc_o2_lto` | +0.2% | 0.2532 | 0.2526 | testsuite |
| `diffutils` | `clang_o2_fulllto` | +0.2% | 8.0185 | 8.0011 | testsuite |
| `libdecor-0` | `gcc_o2_lto` | +0.2% | 0.1901 | 0.1897 | testsuite |
| `netplan.io` | `gcc_o2_lto` | +0.2% | 0.3797 | 0.3789 | testsuite |
| `wayland` | `gcc_o2_lto` | +0.2% | 4.8648 | 4.8548 | testsuite |
| `libtasn1-6` | `gcc_o2_lto` | +0.2% | 1.0217 | 1.0197 | testsuite |
| `double-conversion` | `gcc_o2_lto_ipapta` | +0.2% | 0.3718 | 0.3711 | testsuite |
| `libvdpau` | `gcc_o3_lto_ipapta` | +0.2% | 0.3182 | 0.3176 | testsuite |
| `gimp` | `gcc_o2_lto` | +0.2% | 18.4957 | 18.374 | testsuite |
| `pulseaudio` | `gcc_o2_lto` | +0.2% | 0.2202 | 0.2198 | testsuite |
| `lua5.4` | `gcc_o2_lto` | +0.2% | 1.7073 | 1.7018 | testsuite |
| `libcamera` | `clang_o3_thinlto` | +0.2% | 10.0058 | 10.0035 | testsuite |
| `glib-networking` | `gcc_o2_lto_ipapta` | +0.2% | 3.3731 | 3.3678 | testsuite |
| `msgraph` | `gcc_o2_lto` | +0.1% | 0.3369 | 0.3364 | testsuite |
| `wayland-utils` | `gcc_o2_lto` | +0.1% | 0.2999 | 0.2995 | testsuite |
| `poppler` | `clang_o2_thinlto_pgo_smf` | +0.1% | 4.7817 | 4.7766 | custom-bench |
| `shaderc` | `gcc_o2_lto` | +0.1% | 0.1827 | 0.1825 | testsuite |
| `libsdl2` | `gcc_o2_lto_ipapta` | +0.1% | 50.6946 | 50.6444 | testsuite |
| `zenoty` | `gcc_o2_lto_ipapta` | +0.1% | 0.3044 | 0.3041 | testsuite |
| `libtimezonemap` | `gcc_o2_lto` | +0.1% | 0.3942 | 0.3939 | testsuite |
| `libglib-object-introspection-perl` | `gcc_o2_lto_ipapta` | +0.1% | 1.1045 | 1.1036 | testsuite |
| `pavucontrol` | `gcc_o2_lto_ipapta` | +0.1% | 0.329 | 0.3288 | testsuite |
| `appstream` | `gcc_o2_lto` | +0.1% | 25.0232 | 25.0109 | testsuite |
| `mjpegtools` | `gcc_o2_lto_ipapta` | +0.1% | 0.1909 | 0.1908 | testsuite |
| `cairo` | `gcc_o2_lto` | +0.1% | 0.2173 | 0.2172 | custom-bench |
| `zeromq3` | `gcc_o2_lto_ipapta` | +0.0% | 51.353 | 51.3334 | testsuite |
| `libfido2` | `gcc_o2_lto` | +0.0% | 10.1148 | 10.1109 | testsuite |
| `librist` | `gcc_o2_lto` | +0.0% | 37.053 | 37.0389 | testsuite |
| `libnice` | `gcc_o2_lto` | +0.0% | 37.9828 | 37.9733 | testsuite |
| `libsamplerate` | `clang_o3_thinlto_dsp_pgo_smf` | +0.0% | 28.4287 | 28.4229 | testsuite |
| `libgweather4` | `gcc_o2_lto` | +0.0% | 6.0001 | 5.9997 | testsuite |
| `btop` | `gcc_o2_lto` | -0.0% | 0.4164 | 0.4165 | testsuite |
| `lsof` | `gcc_o2_lto` | -0.0% | 13.3631 | 13.3674 | testsuite |
| `fftw3` | `gcc_o3_lto_dsp` | -0.1% | 0.2593 | 0.262 | custom-bench |
| `wlroots` | `gcc_o3_lto` | -0.1% | 0.2056 | 0.2057 | testsuite |
| `libsixel` | `gcc_o2_lto` | -0.1% | 0.1876 | 0.1877 | testsuite |
| `libsoup2.4` | `gcc_o2_lto` | -0.1% | 13.2585 | 13.2664 | testsuite |
| `fstrm` | `gcc_o3_lto_ipapta` | -0.1% | 3.6269 | 3.6291 | testsuite |
| `libmaxminddb` | `gcc_o2_lto` | -0.1% | 0.1708 | 0.1709 | testsuite |
| `flashrom` | `gcc_o2_lto` | -0.1% | 0.9429 | 0.9437 | testsuite |
| `alsa-utils` | `gcc_o2_lto` | -0.1% | 7.4984 | 7.5048 | testsuite |
| `libxmlb` | `gcc_o2_lto_ipapta` | -0.1% | 0.5537 | 0.5542 | testsuite |
| `cairomm1.16` | `gcc_o2_lto` | -0.1% | 0.403 | 0.4034 | testsuite |
| `json-glib` | `gcc_o2_lto` | -0.1% | 1.3075 | 1.309 | testsuite |
| `libarchive` | `gcc_o2_lto` | -0.1% | 0.6008 | 0.6015 | custom-bench |
| `zlib` | `clang_o3_fulllto` | -0.2% | 0.7097 | 0.7111 | custom-bench |
| `libxcvt` | `gcc_o2_lto` | -0.2% | 0.2982 | 0.2988 | testsuite |
| `libmbim` | `gcc_o2_lto` | -0.2% | 15.4535 | 15.4892 | testsuite |
| `glibmm2.4` | `gcc_o2_lto` | -0.2% | 0.5641 | 0.5655 | testsuite |
| `rtkit` | `gcc_o2_lto_ipapta` | -0.2% | 0.3593 | 0.3602 | testsuite |
| `srt` | `gcc_o2_lto_ipapta` | -0.3% | 55.9049 | 55.9858 | testsuite |
| `libsigc++-3.0` | `gcc_o2_lto` | -0.3% | 0.5152 | 0.5167 | testsuite |
| `sratom` | `gcc_o2_lto` | -0.3% | 0.1998 | 0.2004 | testsuite |
| `mesa-demos` | `gcc_o2_lto` | -0.3% | 0.1916 | 0.1922 | testsuite |
| `libteam` | `gcc_o2_lto_ipapta` | -0.3% | 0.1708 | 0.1714 | testsuite |
| `sane-backends` | `gcc_o2_lto` | -0.4% | 0.4971 | 0.4901 | testsuite |
| `gnome-disk-utility` | `gcc_o3_lto_ipapta` | -0.4% | 0.3762 | 0.3776 | testsuite |
| `libmtp` | `gcc_o2_lto` | -0.4% | 0.6963 | 0.699 | testsuite |
| `git` | `gcc_o3_lto_ipapta` | -0.4% | 0.0682 | 0.0685 | custom-bench |
| `gst-plugins-good1.0` | `clang_o2_thinlto_pgo_smf` | -0.5% | 24.5364 | 24.7303 | testsuite |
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
| `libpisp` | `gcc_o2_lto_ipapta` | -0.7% | 0.3094 | 0.3115 | testsuite |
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
| `v4l-utils` | `gcc_o2_lto` | -1.5% | 0.3671 | 0.3726 | testsuite |
| `labwc` | `gcc_o2_lto` | -1.5% | 0.3541 | 0.3595 | testsuite |
| `libtheora` | `gcc_o2_lto` | -1.6% | 0.3236 | 0.3286 | testsuite |
| `gnome-online-accounts` | `gcc_o2_lto_ipapta` | -1.6% | 0.3469 | 0.3523 | testsuite |
| `zenity` | `gcc_o2_lto` | -1.7% | 0.3499 | 0.3559 | testsuite |
| `libgxps` | `gcc_o2_lto` | -1.9% | 0.2992 | 0.3048 | testsuite |
| `libhtml-parser-perl` | `gcc_o2_lto` | -2.6% | 2.3583 | 2.4186 | testsuite |
| `libdisplay-info` | `gcc_o2_lto` | -3.0% | 0.3851 | 0.3968 | testsuite |
| `psmisc` | `gcc_o2_lto` | -6.9% | 1.6906 | 1.8078 | testsuite |
| `lxml` | `gcc_o3_lto_ipapta` | -8.3% | 4.8807 | 5.286 | testsuite |
| `farmhash` | `gcc_o2_lto` | +0.0% | 0.2263 | 0.2263 | testsuite |
| `librest` | `gcc_o2_lto` | +0.0% | 0.2037 | 0.2037 | testsuite |
| `gdisk` | `gcc_o2_lto` | +0.0% | 16.5273 | 16.5267 | testsuite |
| `gssdp` | `gcc_o2_lto` | +0.0% | 20.9991 | 20.9988 | testsuite |
| `libgudev` | `gcc_o2_lto` | +0.0% | 0.1873 | 0.1873 | testsuite |
| `yajl` | `gcc_o2_lto` | +0.0% | 2.1115 | 2.1115 | testsuite |

## 🌿 Mandatory Mint / LMDE ARM64 Packages

| Package | Best Profile | `.text` (KB) | Method |
| :--- | :--- | :---: | :--- |
| `cinnamon` | `gcc_o2_lto` | 421.8 | build+size |
| `cinnamon-control-center` | `gcc_o2_lto` | 293.8 | testsuite |
| `cinnamon-desktop` | `gcc_o2_lto` | 182.9 | testsuite |
| `cinnamon-menus` | `gcc_o3_lto` | 86.1 | testsuite |
| `cinnamon-screensaver` | `gcc_o2_lto_ipapta` | 134.8 | testsuite |
| `cinnamon-session` | `gcc_o2_lto_ipapta` | 134.8 | testsuite |
| `cinnamon-settings-daemon` | `gcc_o2_lto` | 259.0 | testsuite |
| `cjs` | `gcc_o2_lto` | 585.8 | build+size |
| `fcitx` | `gcc_o2_lto` | 684.9 | testsuite |
| `file-roller` | `gcc_o2_lto` | 266.4 | testsuite |
| `fingwit` | `gcc_o2_lto` | 1.1 | testsuite |
| `gnome-calendar` | `gcc_o2_lto` | 294.7 | build+size |
| `gnome-online-accounts-gtk` | `gcc_o2_lto_ipapta` | 3.8 | testsuite |
| `gnome-screenshot` | `gcc_o2_lto` | 17.7 | testsuite |
| `gnome-terminal` | `gcc_o2_lto` | 206.3 | testsuite |
| `libadapta-1` | `gcc_o2_lto` | 650.0 | build+size |
| `libadwaita-1` | `gcc_o2_lto` | 758.9 | testsuite |
| `mint-info` | `gcc_o2_lto` | 0.0 | build+size |
| `muffin` | `gcc_o2_lto` | 1879.8 | build+size |
| `nemo` | `gcc_o2_lto` | 2111.8 | build+size |
| `nemo-filename-repairer` | `gcc_o2_lto` | 10.2 | testsuite |
| `nemo-fileroller` | `gcc_o3_lto_pgo` | 2.4 | testsuite |
| `nemo-image-converter` | `gcc_o2_lto` | 7.5 | testsuite |
| `nemo-preview` | `gcc_o2_lto_ipapta` | 25.3 | testsuite |
| `nemo-python` | `gcc_o3_lto` | 9.0 | testsuite |
| `nemo-seahorse` | `gcc_o2_lto` | 34.2 | testsuite |
| `nemo-share` | `gcc_o2_lto` | 14.2 | testsuite |
| `packagekit` | `gcc_o2_lto` | 693.7 | build+size |
| `pix` | `gcc_o2_lto` | 1492.0 | testsuite |
| `slick-greeter` | `gcc_o2_lto` | 224.2 | testsuite |
| `timeshift` | `gcc_o2_lto` | 597.5 | testsuite |
| `touchegg` | `gcc_o2_lto` | 166.5 | build+size |
| `transmission` | `gcc_o2_lto` | 10016.3 | build+size |
| `warpinator` | `gcc_o2_lto` | 6283.6 | build+size |
| `xapp` | `gcc_o2_lto_ipapta` | 151.3 | testsuite |
| `xdg-desktop-portal-xapp` | `gcc_o2_lto_ipapta` | 68.3 | testsuite |
| `xed` | `gcc_o2_lto` | 328.0 | build+size |
| `xenity` | `gcc_o2_lto` | 33.9 | testsuite |
| `xreader` | `gcc_o2_lto` | 604.6 | build+size |
| `xviewer` | `gcc_o3_lto_ipapta` | 278.6 | testsuite |
| `xviewer-plugins` | `gcc_o2_lto` | 14.3 | testsuite |

## 📦 Debian Stock (No Automated CPU Benchmark Yet)

368 packages have no automated CPU benchmark and stay cleanly on official Debian/Pi OS Stock unless a benchmark is added.

## ❌ Failed Packages

- `imagemagick`: 0_stock: bench-failed(rc=134): Aborted (core dumped)
- `libcaca`: 0_stock: no-custom-bench
- `mozjs128`: 0_stock: split=test runs=[0.232, 0.23, 0.229]
- `vulkan-tools`: 0_stock: no-custom-bench
