# LMDE 7 ARM64 — Linux Mint Debian Edition for Raspberry Pi 5, CM5 & Pi 500 🍓🍃

[![GitHub Release](https://img.shields.io/github/v/release/GamingTux/lmde-arm64?include_prereleases&style=flat-square&color=87cf3e)](https://github.com/GamingTux/lmde-arm64/releases)
[![Build Image](https://img.shields.io/github/actions/workflow/status/GamingTux/lmde-arm64/build-image.yml?style=flat-square&label=Build%20Image)](https://github.com/GamingTux/lmde-arm64/actions/workflows/build-image.yml)
[![Build Repo](https://img.shields.io/github/actions/workflow/status/GamingTux/lmde-arm64/build.yml?style=flat-square&label=Build%20Repo)](https://github.com/GamingTux/lmde-arm64/actions/workflows/build.yml)
[![Architecture](https://img.shields.io/badge/Architecture-ARM64%20%2F%20aarch64%20(Cortex--A76)-blue?style=flat-square)](https://github.com/GamingTux/lmde-arm64)
[![Base](https://img.shields.io/badge/Base-Debian%2013%20Trixie%20%2F%20LMDE%207-green?style=flat-square)](https://www.linuxmint.com/)
[![Display](https://img.shields.io/badge/Display-X11%20%2B%20Optional%20Wayland-5fb336?style=flat-square)](https://www.linuxmint.com/)
[![Kernel](https://img.shields.io/badge/Kernel-6.18.65--lmde--pi5%20(ThinLTO)-8A2BE2?style=flat-square)](https://github.com/GamingTux/lmde-arm64/releases/tag/kernel-pi5-latest)
[![Mesa](https://img.shields.io/badge/Mesa-26.2.8%20BOLT--22%20(V3D%2BV3DV)-00a896?style=flat-square)](https://github.com/GamingTux/lmde-arm64/releases/tag/mesa-pi5-latest)
[![Filesystem](https://img.shields.io/badge/RootFS-Btrfs%20zstd%3A15%20%E2%86%92%20Adaptive-orange?style=flat-square)](https://btrfs.readthedocs.io/)
[![License](https://img.shields.io/github/license/GamingTux/lmde-arm64?style=flat-square)](LICENSE)

> **Experience Linux Mint Debian Edition (LMDE 7 "Gigi") engineered natively for Raspberry Pi 5, Compute Module 5 (CM5) & Raspberry Pi 500.**  
> Built for **noticeably faster Gaming & 3D (`+24.5%` Mesa V3D draw calls)**, **Web Browsing (`+59.2%` CS-PGO Firefox Speedometer 3.1)**, **Storage Read Throughput & Space Savings (`+29.9%` cold desktop reads, `−41.1%` disk usage vs. `ext4`)**, and **Everyday Desktop Snappiness (`+74.8%` Kernel IPC + Cortex-A76 package pool)** — with zero-delay Debian security updates.
>
> 🌐 **Project Website & Interactive APT Catalog:** **[gamingtux.github.io/lmde-arm64](https://gamingtux.github.io/lmde-arm64/)**

<p align="center">
  <img src="assets/screenshot.jpg" alt="LMDE 7 (Linux Mint Debian Edition) Cinnamon Desktop running on Raspberry Pi 5 with Fastfetch and Mint-Y theme" width="900">
</p>
<p align="center">
  <em>LMDE 7 Cinnamon 6.6 running on Raspberry Pi Compute Module 5 (BCM2712 Cortex-A76 @ 2.80 GHz, Kernel 6.18.65-lmde-pi5, Btrfs) with Fastfetch and the official Linux Mint menu.</em>
</p>

---

## 🌟 Overview & Why LMDE 7 ARM64?

**Linux Mint** is world-renowned for its clean aesthetic, polished user interface, rock-solid stability, and intuitive Cinnamon desktop. While the Linux Mint development team does not provide an official ARM64 release for single-board computers, **lmde-arm64** delivers an authentic, standard **LMDE 7 ("Gigi")** workstation environment built specifically for the **Raspberry Pi 5**, **Compute Module 5 (CM5)**, and **Raspberry Pi 500**:

* **🍃 100% Genuine Linux Mint Experience:** Unmodified, authentic Mint experience featuring the official `mint-logo` Plymouth boot splash, `slick-greeter` login screen, `Mint-Y` dark and light themes, icons, `mint-artwork` wallpapers, `debian-system-adjustments`, and the complete Linux Mint XApps suite.
* **🖥️ Rock-Solid X11 Default + Optional Wayland:** Boots straight into the proven, fully compatible **Cinnamon X11** session via `slick-greeter` and the `vc4` modesetting driver (with `touchegg` gesture support), while keeping **Cinnamon Wayland** selectable right from the login screen.
* **⚡ Full-Stack Pi 5 Performance:** Combines a custom **LLVM ThinLTO Cortex-A76 Pi 5 Kernel** (`6.18.65-lmde-pi5`, 16 KB pages, `kpti=off` with KASLR, V3D Superpages, isolated `os_prefix=lmde-pi5/` boot slot), **BOLT-22 Mesa VideoCore VII** (`V3D` + `V3DV`), **3-Pass CS-PGO Firefox** (`162.0+c0pi5` + Pi 5 X11 Canvas2D fix), and a GPG-signed APT repository of benchmark-verified Cortex-A76 system packages — built on official `+rpt` & Debian 13 sources with zero-delay security updates.
* **🏎️ Deep Pi 5 / CM5 System Tuning (`lmde-pi-default-settings`):** Ultra-snappy desktop responsiveness (~5 s boot): 0.5 ms `schedutil` CPU ramp-up, MGLRU working-set protection, ARM64 multi-core IRQ & RPS/RFS balancing, dynamic `zstd` ZRAM (up to 8 GB), `earlyoom` crash protection, TCP BBR, PipeWire native multi-rate audio, and our Pi 5 Firefox X11 Canvas2D fix (`+97%` MotionMark).
* **🔋 Laptop & Power Management Ready:** Pre-installs `rpi-power-profiles` (`power-saver`, `balanced`, `performance` via standard UPower D-Bus API) and `rpi-suspend` (hardware S2RAM & userspace standby, instant `<1 ms` wake, and docked clamshell mode for CM5 laptops such as Argon ONE UP).
* **🎛️ Native Raspberry Pi Settings GUI (`lmde-pi-settings`):** Mint-Y GTK3/XApp control utility integrated directly into **Cinnamon System Settings → Hardware** in 8 languages (`en`, `de`, `fr`, `es`, `it`, `nl`, `pl`, `pt`) — live SoC/RP1/NVMe/fan/PSU telemetry, instant D-Bus power profiles, Pi 5 `tryboot`-protected CPU clock/undervolt & PCIe Gen 3 controls, PWM fan curves, universal standby settings, ZRAM/EEPROM configuration, and a clean Raspberry Pi Beta-Repo toggle.
* **🗄️ Pre-Compressed Btrfs `zstd:15` & Adaptive Storage:** Ships as a compact `1.92 GiB` `.img.xz` with pre-compressed `zstd:15` rootfs extents for fast SD/USB reads, automatically switching at runtime to `zstd:1` + `discard=async` on NVMe or `zstd:3` on SD/USB, paired with RAM `/tmp` and automatic partition expansion on first boot.

---

## 📊 Real-Hardware Performance Highlights (BCM2712)

All flagship measurements were taken bare-metal on a **Compute Module 5 (`2.80 GHz`, `throttled=0x0`)** against official Raspberry Pi OS & Debian 13 Stock:

| Component | Benchmark / Workload | Stock RPi OS / Debian | **LMDE 7 ARM64 Pi 5** | Improvement |
| :--- | :--- | :---: | :---: | :---: |
| **Custom Pi 5 Kernel** (`6.18.65-lmde-pi5`) | Pipe Ping-Pong (Context-Switch / IPC) | `6.91 µs` | **`3.95 µs`** | **`+74.8%` faster** (`−42.8%` latency) |
| **Custom Pi 5 Kernel** (`LLVM ThinLTO`) | Syscall Latency (`getpid`, 5M calls) | `150.8 ns` | **`103.8 ns`** | **`+45.2%` faster** (`−31.1%` latency) |
| **Firefox v3 CS-PGO** (`162.0+c0pi5`) | Speedometer 3.1 (Web Apps / JS / DOM) | `5.92` *(Chromium: `7.37`)* | **`9.43`** *(Peak `9.57`)* | **`+59.2%`** vs. Stock FF (**`+27.9%`** vs. Chromium) |
| **Firefox X11 Fix** (`lmde-pi-default-settings`) | MotionMark 1.3.1 (HW WebRender + WebGL2) | `99.8` | **`196.6`** | **`+97.0%`** (`Canvas Arcs 8×`, `Lines 3.7×`) |
| **Mesa v2 BOLT-22** (`26.2.8+c0pi5`) | 30k Draw-Calls + State Switches (`V3D 7.1`) | `138.8 K/s` | **`172.7 K/s`** *(Peak `175.4 K/s`)* | **`+24.5%` throughput** |
| **Mesa v2 BOLT-22** (`FullLTO + CS-PGO`) | 48 Cold V3D 7.1 Shader Compile + Link | `151.7 ms` | **`128.9 ms`** *(Peak `122.8 ms`)* | **`+17.7%` to `+23.6%` faster** |
| **Mesa v2 BOLT-22** (`V3D + V3DV`) | `glmark2-es2 [ideas]` Complex 3D Scene | `814 FPS` | **`949 FPS`** | **`+16.6%` (`+135 FPS`)** · 100% bit-exact |
| **Btrfs `zstd` Storage** (`zstd:15` / `zstd:1`) | Cold Desktop Read (24,045 real `/usr` files) | `109.0 MB/s` (`ext4`) | **`141.6 MB/s`** *(`139.6` `zstd:1`)* | **`+29.9%` faster** (`+28.1%` runtime `zstd:1`) |
| **Btrfs `zstd` Storage** (`zstd:15` / `zstd:1`) | Physical Disk Usage (751 MiB real files) | `823.6 MiB` (`ext4`) | **`484.7 MiB`** *(`503.2` `zstd:1`)* | **`−41.1%` less space** (`−38.9%` runtime `zstd:1`) |

**Selected Everyday System Package Highlights** *(curated top picks from our empirically tuned Cortex-A76 v6 repository; full catalog on [gamingtux.github.io/lmde-arm64](https://gamingtux.github.io/lmde-arm64/)):*
`icu +31.7%` · `ffmpeg +31.5%` · `gst-plugins-base +29.0%` · `bash +24.8%` · `coreutils +22.4%` · `sqlite3 +19.0%` · `libzstd +15.4%` · `aom (AV1) +13.3%` · `harfbuzz +12.5%` · `apt +11.8%` · `gtk+3.0 +6.5%` · `glib2.0 +5.8%`

<sub>*Transparency note: Purely GPU-fillrate-bound 3D scenes naturally stay limited by the VideoCore VII clock speed, and Pi 5 hardware video decode covers HEVC/H.265 (AV1/VP9/H.264 use NEON CPU decode). For extreme 2D-canvas vector workloads or 1080p60 video under X11 where Firefox trails Chromium architecturally, Chromium can be installed optionally alongside Firefox.*</sub>

---

## 📥 Downloads & Quick Start

Pre-built, ready-to-flash images are automatically built, signed, and published via GitHub Actions.

| Image Asset | Target Architecture | RootFS | Download Link |
| :--- | :---: | :---: | :--- |
| **LMDE 7 ARM64 (Pi 5 / CM5)** | `aarch64` (BCM2712) | Btrfs (`zstd:1`) | [Latest GitHub Release](https://github.com/GamingTux/lmde-arm64/releases/latest) |
| **SHA-256 Checksums** | All Assets | — | [SHA256SUMS.txt](https://github.com/GamingTux/lmde-arm64/releases/latest/download/SHA256SUMS.txt) |
| **APT Package Catalog** | `arm64` & `all` | — | [Browse Online Repository](https://gamingtux.github.io/lmde-arm64/) |

### ⚡ Flashing Instructions

1. **Download the latest image** (`image_*-lmde-arm64-pi5-cinnamon-btrfs.img.xz`) from the [Releases](https://github.com/GamingTux/lmde-arm64/releases) page.
2. **Flash the compressed image** directly to your MicroSD card, USB stick, or NVMe SSD using your preferred tool:
   * **Raspberry Pi Imager:** Choose *Use Custom* and select the `.img.xz` file.
   * **BalenaEtcher:** Select the `.img.xz` archive and choose your target drive.
   * **Command Line (`dd`):**
     ```bash
     xzcat image_*-lmde-arm64-pi5-cinnamon-btrfs.img.xz | sudo dd of=/dev/sdX bs=4M status=progress conv=fsync
     ```
     *(Replace `/dev/sdX` with your target block device — be sure to verify your disk with `lsblk`).*
3. **Insert the media into your Raspberry Pi 5, CM5, or Pi 500 and power on.**
   * On first boot, the system automatically expands the Btrfs partition to fill the full storage capacity and prompts you through a quick 5-step initial setup wizard (keyboard layout, language & timezone, hostname, Wi-Fi, and user account creation).

### 🔄 Convert an Existing Raspberry Pi OS (Trixie 64-bit) Installation
Already running 64-bit Raspberry Pi OS (Debian 13 Trixie) on a Raspberry Pi 5, CM5, or Pi 500? You can install the full LMDE 7 Cinnamon desktop, official Mint tools, and our Cortex-A76 APT repository directly in place using [`setup-pi-lmde.sh`](setup-pi-lmde.sh):

```bash
curl -fsSL https://raw.githubusercontent.com/GamingTux/lmde-arm64/main/setup-pi-lmde.sh -o setup-pi-lmde.sh
chmod +x setup-pi-lmde.sh
sudo ./setup-pi-lmde.sh
```

---

## 🚀 Key Highlights & Architecture

### 🍃 Complete Linux Mint Software & Utilities Suite
All signature Linux Mint applications and administrative tools are pre-installed and ready to use:
* **Software Manager (`mintinstall`):** Graphic software catalog with integrated **Flatpak / Flathub** support.
* **Update Manager (`mintupdate`):** Automatic security patches, package upgrades, and system notification applet.
* **Desktop Essentials:** Nemo file manager, MintSources (software repository manager), MintWelcome, MintStick (USB formatter & image flasher), MintReport (system reports & diagnostic tool), MintBackup, MintLocale (language manager), Warpinator (LAN file transfer), Gufw firewall, Bulky (batch file renamer), Sticky Notes, Folder Color Switcher, and Thingy (document organizer).
* **Multimedia & Internet:** CS-PGO Firefox with 9 pre-installed `firefox-l10n-*` language packs, PipeWire WebRTC, Pi 5 X11 Canvas2D fix (`+97%` MotionMark), and Widevine DRM streaming support; Celluloid media player, Hypnotix IPTV streamer, Pix image viewer, and Drawing.

### 🖥️ Standard Cinnamon X11 + Optional Wayland
* **Default X11 Session:** Uses LightDM with `slick-greeter` and the `vc4` KMS modesetting driver for full compatibility with Cinnamon applets, screen recording, administrative GUI tools (Synaptic, GParted, MintSources), and `touchegg` multi-touch gestures.
* **Optional Wayland Session:** Cinnamon Wayland (`cinnamon-wayland`) remains available directly from the login screen session selector for users who want to test Wayland.
* **Authentic Mint Boot:** Official `mint-logo` Plymouth boot splash transitioning cleanly into `slick-greeter`.

### 🏎️ Pi 5 / CM5 Performance & Power Packages
All hardware-specific optimizations are cleanly packaged as native Debian packages in our APT repository, so improvements arrive automatically via `apt upgrade`:

| Package | Purpose |
| :--- | :--- |
| **`lmde-pi-default-settings`** | Central Pi 5 / CM5 tuning: 0.5 ms `schedutil` governor, MGLRU working-set protection, ARM64 IRQ affinity (USB/V3D/VC4/MMC spread across CPU 1–3), 4-core RPS/RFS network steering, dynamic `zstd` ZRAM up to 8 GB, `earlyoom` Cinnamon crash protection, TCP BBR, PipeWire native multi-rate audio (44.1–96 kHz), Mesa single-file shader cache, NVMe/SD I/O scheduler rules, on-demand ModemManager, and 10–15 s systemd shutdown timeouts. |
| **`rpi-power-profiles`** | Event-driven drop-in replacement for `power-profiles-daemon` on BCM2712 exposing `power-saver`, `balanced`, and `performance` profiles over standard UPower D-Bus APIs. |
| **`rpi-suspend`** | Universal userspace suspend, deep standby, instant `<1 ms` wake, and docked laptop clamshell manager for Raspberry Pi 5 / CM5. |

### ⚡ Cortex-A76 Optimized APT Repository
Our GPG-signed repository ships our **Flagship Pi 5 Stack** (custom LLVM ThinLTO kernel, BOLT-22 Mesa VideoCore VII, CS-PGO Firefox) alongside empirically verified Cortex-A76 desktop, multimedia, and system builds:
* **Empirically Tailored Cortex-A76 Profiles:** Built with `-mcpu=cortex-a76+crypto` (ARMv8.2-A, FP16, DotProd, Crypto), Clang 22 / GCC 14, LTO, Split-PGO / CS-PGO, `DT_RELR`, and LLVM BOLT-22 — aggressive profiles ship only when beating Stock cleanly; all others stay on zero-risk `stock_a76`.
* **16 KB Memory Page Alignment:** Every ELF binary and shared library is verified for 16 KB `PT_LOAD` alignment on the Pi 5 16 KB kernel.
* **Upstream-Faithful & Security-First:** Kernel, Mesa, and Firefox build directly from official `archive.raspberrypi.com` (`+rpt`) sources, while firmware, glibc, PipeWire, and all 38 crypto/TLS/SSH/SUID packages remain untouched official Debian/RPi OS Stock.

### 🗄️ Btrfs Storage Architecture & Adaptive I/O
* **Storage-Adaptive Compression:** Automatically applies `compress=zstd:1` + `discard=async` on fast NVMe SSDs and `compress=zstd:3` on MicroSD/USB flash (with `space_cache=v2`), saving 40–50% storage space and extending flash life.
* **RAM-Backed `/tmp` & Drive Optimization:**
  * **`tmpfs /tmp`:** Keeps temporary files in RAM to avoid unnecessary flash wear.
  * **NVMe SSDs:** Continuous asynchronous TRIM (`discard=async`), `none` I/O scheduler, 512 KB read-ahead, and NVMe APST latency protection (`nvme_core.default_ps_max_latency_us=5500`).
  * **USB / MicroSD Flash:** Uses `mq-deadline` scheduling and targeted udev writeback throttling (`bdi/max_bytes = 40MB` on USB) to prevent kernel buffer bloat and freezes during heavy writes.
* **Dynamic `zstd` ZRAM Swap:** Configured via `systemd-zram-generator` and `/etc/rpi/swap.conf.d/99-lmde-zram.conf` (`min(ram, 8192)`) with `vm.swappiness=100` and `vm.page-cluster=0` — zero disk swap wear on flash storage.

---

## 💻 Hardware Compatibility Matrix

| Hardware | Status | Notes |
| :--- | :---: | :--- |
| **Raspberry Pi 5 (4GB / 8GB / 16GB)** | ✅ Full Support | VideoCore VII OpenGL 3.1 & Vulkan 1.3, dual 4K60 HDMI, PCIe Gen3 NVMe SSD. |
| **Compute Module 5 (CM5)** | ✅ Full Support | Tested on official CM5 IO board and CM5 laptop carrier boards (incl. `rpi-suspend` & `rpi-power-profiles`). |
| **Raspberry Pi 500** | ✅ Full Support | Fully supported across keyboard, display, and peripheral hardware. |
| **Raspberry Pi 4 / 400 / 3 / Zero 2W** | ❌ Unsupported | Cortex-A76 binaries require ARMv8.2-A instructions and will fail with `Illegal instruction` (SIGILL). |

---

## 🎛️ APT Repository & Package Priorities

The operating system combines four package streams using strict APT pinning priorities to ensure optimal performance, stability, and seamless updates:

```text
/etc/apt/preferences.d/99-lmde-stock-revert.pref:

Package: *
Pin: origin "gamingtux.github.io"
Pin-Priority: 700

Package: *
Pin: origin "archive.raspberrypi.com"
Pin-Priority: 700

Package: *
Pin: release o=Debian,n=trixie
Pin-Priority: 700

Package: *
Pin: release o=Debian,n=trixie-security
Pin-Priority: 700

Package: *
Pin: release o=Debian,n=trixie-updates
Pin-Priority: 700

Package: *:amd64
Pin: release o=linuxmint
Pin-Priority: -1

Package: *
Pin: release o=linuxmint
Pin-Priority: 700
```

Because all four streams share **Equal-700** priority (keeping Linux Mint's `upstream` layer at exact priority `700` for `mintUpdate`), APT compares exact package versions (`Stock < +b* < +c0pi5 < +deb13u*`):
1. **`gamingtux.github.io` (Priority 700):** Delivers the Flagship Pi 5 Stack (`linux-image-lmde-pi5`, BOLT-22 `mesa`, CS-PGO `firefox`), native ARM64 Cinnamon/Mint builds, empirically verified Cortex-A76 speedup winners (`+c0pi5`), and our 4 Pi 5 system packages (`lmde-pi-settings`, `lmde-pi-default-settings`, `rpi-power-profiles`, `rpi-suspend`).
2. **`archive.raspberrypi.com` (Priority 700):** Supplies the bootloader, EEPROM, firmware, glibc, PipeWire, Widevine, and official `+rpt*` stock kernel fallback — newer `+rpt` updates always win immediately until our CI rebuilds them.
3. **`o=linuxmint` (`*:amd64` Priority -1, `*` Priority 700):** Safely blocks `amd64` binaries while delivering architecture-independent (`Architecture: all`) Mint tools (`mintupdate`, `mintinstall`, `mintsources`, `mint-themes`, `mint-y-icons`) from any Mint mirror.
4. **`o=Debian` `trixie` / `trixie-security` / `trixie-updates` (Priority 700):** Supplies the complete Debian 13 (Trixie) ARM64 archive with **zero-delay security updates** (`+deb13u*` always beats `+c0pi5`).

---

## ❓ Frequently Asked Questions (FAQ)

<details>
<summary><b>Does LMDE 7 ARM64 use X11 or Wayland?</b></summary>
LMDE 7 ARM64 defaults to the standard <b>Cinnamon X11</b> session with <code>slick-greeter</code> for maximum stability and 100% compatibility with all Linux Mint tools, applets, and X11 apps. <b>Cinnamon Wayland</b> is also pre-installed and can be selected optionally from the login screen.
</details>

<details>
<summary><b>How do I switch power profiles or use suspend on a CM5 laptop?</b></summary>
<code>rpi-power-profiles</code> and <code>rpi-suspend</code> are pre-installed. You can switch profiles anytime via <code>powerprofilesctl set power-saver|balanced|performance</code> (or compatible desktop power applets), and closing the laptop lid or triggering Suspend puts the Pi 5 / CM5 into low-power standby with instant wake.
</details>

<details>
<summary><b>How do I enable PCIe Gen 3 for my NVMe SSD?</b></summary>
The operating system image ships with stock Raspberry Pi firmware configurations. If your NVMe HAT and SSD support PCIe Gen 3, add the following lines to <code>/boot/firmware/config.txt</code>:

```ini
dtparam=nvme
dtparam=pciex1_gen=3
```
</details>

<details>
<summary><b>Can I install software via Flatpak and Flathub?</b></summary>
Yes! Flatpak and Flathub are integrated out of the box. You can search and install Flatpaks graphically through the Linux Mint Software Manager (<code>mintinstall</code>) or via the terminal:

```bash
flatpak install flathub <application-name>
```
</details>

<details>
<summary><b>How do I update the operating system?</b></summary>
You can update your system using the standard Linux Mint Update Manager (<code>mintupdate</code>) in the system tray, or via terminal:

```bash
sudo apt update && sudo apt full-upgrade
```
</details>

<details>
<summary><b>Does hardware video decoding work in web browsers?</b></summary>
Yes. The Broadcom BCM2712 SoC features hardware HEVC/H.265 video decoding, while AV1, VP9, and H.264 streams are accelerated using Cortex-A76 NEON SIMD routines. Firefox ships with Widevine DRM, PipeWire WebRTC camera support, 9 language packs, and our Pi 5 X11 Canvas2D fix.
</details>

---

## 🏷️ Search Keywords & Tags

`raspberry-pi-5` • `raspberry-pi-500` • `linux-mint-raspberry-pi` • `linux-mint-arm64` • `lmde-7` • `lmde-arm64` • `aarch64` • `cinnamon-desktop` • `x11` • `wayland` • `bcm2712` • `cortex-a76` • `compute-module-5` • `cm5` • `argon-one-up` • `rpi5-desktop` • `btrfs` • `zstd` • `zram` • `videocore-vii` • `debian-13-trixie` • `rpi-suspend` • `rpi-power-profiles`

---

## ⚖️ License & Community Disclaimer

* **License:** Code and build workflows in this repository are licensed under the [MIT License](LICENSE). Software included in the distribution is licensed under their respective upstream licenses (GPL, LGPL, BSD, MIT).
* **Community Project Notice:** *lmde-arm64* is an independent, community-driven open source project developed by GamingTux. It is **not** an official release by Linux Mint, Clement Lefebvre, or Raspberry Pi Ltd., nor is it officially endorsed or sponsored by them. "Linux Mint", "LMDE", "Cinnamon", and "Raspberry Pi" are trademarks of their respective owners.

---

<p align="center">
  <b>Engineered with ❤️ for the Raspberry Pi and Linux Mint communities.</b>
</p>
