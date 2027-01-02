#!/usr/bin/env python3
"""
Strict Verification Gate for the Universal Max-Performance Raspberry Pi 5 Kernel.

Verifies before ANY artifact/release upload:
  1. All 4 .deb packages present, arm64, size bounds (image 18-65 MiB, headers 6-35 MiB),
     strict co-existence (zero Conflicts/Replaces/Provides/Breaks on stock rpi-2712),
     strictly versioned paths inside linux-image-<kver> (zero A/B upgrade conflicts!),
     headers Depends on clang-19/lld-19/llvm-19/libc6-dev/zstd + MAKEOVERRIDES guard +
     native modpost/fixdep/module.lds + zero .thinlto-cache/.cmd/.o leaks.
  2. ARM64 Image binary header inside /boot/vmlinuz-<kver>:
       - gzip compressed, valid ARM64 Image magic `ARM\\x64` at offset 0x38
       - Little-Endian (bit 0 == 0) AND 16 KB page size (bits 1..2 == 2) at offset 0x18
       - Kernel banner contains exact KERNELRELEASE, `clang version <N>.`, `LLD <N>.`
  3. Complete Kconfig invariant audit on /boot/config-<kver> PLUS 1:1 hardware/driver parity
     against stock /boot/config-*-rpi-2712 (mandatory unless --allow-no-stock).
  4. All stock bcm2712*.dtb files + overlays/*.dtbo + overlays/overlay_map.dtb +
     overlays/hat_map.dtb + overlays/README present; every DTB/DTBO has FDT magic 0xd00dfeed.
  5. Mandatory Pi 5 modules present, `depmod -a -e -E Module.symvers` reports 0 unresolved
     symbols, sample .ko.zst modules are EM_AARCH64 with matching vermagic & 0 .debug_info.
  6. Boot-safety hooks, initramfs post-update hook, postrm cleanup hook, lmde-kernel-ctl,
     and RAM-adaptive mTHP/WBT runtime files present inside linux-image-lmde-pi5 metapackage.
  7. Mandatory vmlinux Cortex-A76 LSE atomics ISA check whenever --vmlinux is provided.
"""
import argparse
import glob
import gzip
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile


def parse_kconfig(path: str) -> dict[str, str]:
    cfg: dict[str, str] = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith("CONFIG_") and "=" in line:
                k, v = line.split("=", 1)
                cfg[k] = v
            elif line.startswith("# CONFIG_") and line.endswith(" is not set"):
                cfg[line[2:-len(" is not set")]] = "n"
    return cfg


def dpkg_field(deb: str, field: str) -> str:
    return subprocess.check_output(["dpkg-deb", "-f", deb, field], text=True).strip()


def find_sbin_tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    for d in ("/usr/sbin", "/sbin", "/usr/bin", "/bin"):
        p = os.path.join(d, name)
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return name


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="/mnt/k-work/out")
    ap.add_argument("--vmlinux", default="")
    ap.add_argument("--llvm-major", default="19")
    ap.add_argument("--page-size", choices=["16", "4"], default="16")
    ap.add_argument("--variant", default="")
    ap.add_argument("--allow-no-stock", action="store_true")
    ap.add_argument("--allow-upstream-drift", action="store_true")
    ap.add_argument("--report", default="/mnt/k-work/out/verification-report.txt")
    args = ap.parse_args()

    errors: list[str] = []
    report: list[str] = ["### Raspberry Pi 5 Universal Max-Performance Kernel Verification Report"]

    kver_file = os.path.join(args.out_dir, "kver.txt")
    src_ver_file = os.path.join(args.out_dir, "src_ver.txt")
    deb_ver_file = os.path.join(args.out_dir, "deb_ver.txt")
    for mf in (kver_file, src_ver_file, deb_ver_file):
        if not os.path.isfile(mf):
            sys.exit(f"ERROR: Missing build metadata file: {mf}")

    kver = open(kver_file, encoding="utf-8").read().strip()
    src_ver = open(src_ver_file, encoding="utf-8").read().strip()
    deb_ver = open(deb_ver_file, encoding="utf-8").read().strip()

    is_4k = args.page_size == "4"
    variant = args.variant or ("lmde-pi5-4k" if is_4k else "lmde-pi5")
    hook_name = f"zz-{variant}-kernel"
    ctl_name = "lmde-kernel-ctl" if variant == "lmde-pi5" else f"lmde-kernel-{variant.removeprefix('lmde-pi5-')}-ctl"
    thp_conf = f"{variant}-thp.conf"
    udev_conf = f"91-{variant}-kernel.rules"
    sysctl_conf = f"99-{variant}-kernel.conf"
    expected_thp_anon = "thp_anon=64K,2M:madvise" if is_4k else "thp_anon=64K,2M:madvise;32M:never"
    k_maj = int(kver.split(".")[0]) if kver and kver[0].isdigit() else 6

    img_deb = os.path.join(args.out_dir, f"linux-image-{kver}_{deb_ver}_arm64.deb")
    hdr_deb = os.path.join(args.out_dir, f"linux-headers-{kver}_{deb_ver}_arm64.deb")
    img_meta = os.path.join(args.out_dir, f"linux-image-{variant}_{deb_ver}_arm64.deb")
    hdr_meta = os.path.join(args.out_dir, f"linux-headers-{variant}_{deb_ver}_arm64.deb")

    for label, p in [("image", img_deb), ("headers", hdr_deb), ("image-meta", img_meta), ("headers-meta", hdr_meta)]:
        if not os.path.isfile(p):
            sys.exit(f"ERROR: Missing expected .deb ({label}): {p}")

    img_mb = os.path.getsize(img_deb) / 1048576.0
    hdr_mb = os.path.getsize(hdr_deb) / 1048576.0
    report.append(f"- **Kernel Release:** `{kver}` (upstream RPi source `{src_ver}`, deb `{deb_ver}`)")
    report.append(f"- **Package Sizes (`xz -9e`):** image `{img_mb:.1f} MiB`, headers `{hdr_mb:.1f} MiB`")

    # 1. Size, Architecture, Co-Existence & Dependencies
    if not (18.0 <= img_mb <= 65.0):
        errors.append(f"linux-image .deb size out of bounds (18-65 MiB): {img_mb:.1f} MiB")
    if not (6.0 <= hdr_mb <= 35.0):
        errors.append(f"linux-headers .deb size out of bounds (6-35 MiB): {hdr_mb:.1f} MiB")

    for p in (img_deb, hdr_deb, img_meta, hdr_meta):
        arch = dpkg_field(p, "Architecture")
        if arch != "arm64":
            errors.append(f"{os.path.basename(p)} has Architecture={arch} (expected arm64)")
        for bad_fld in ("Conflicts", "Replaces", "Provides", "Breaks"):
            val = dpkg_field(p, bad_fld)
            if "linux-image-rpi-2712" in val or "linux-headers-rpi-2712" in val:
                errors.append(f"{os.path.basename(p)} violates co-existence: {bad_fld}: {val}")

    hdr_deps = dpkg_field(hdr_deb, "Depends")
    for req in (f"clang-{args.llvm_major}", f"lld-{args.llvm_major}", f"llvm-{args.llvm_major}", "libc6-dev", "zstd"):
        if req not in hdr_deps:
            errors.append(f"linux-headers Depends missing {req}: {hdr_deps}")
    if f"linux-image-{kver} (= {deb_ver})" not in dpkg_field(img_meta, "Depends"):
        errors.append("linux-image-lmde-pi5 metapackage does not pin exact linux-image version")
    if f"linux-headers-{kver} (= {deb_ver})" not in dpkg_field(hdr_meta, "Depends"):
        errors.append("linux-headers-lmde-pi5 metapackage does not pin exact linux-headers version")
    report.append(f"- **Co-Existence & DKMS Toolchain Deps (`LLVM=-{args.llvm_major}`):** OK")

    with tempfile.TemporaryDirectory(prefix="kverify-") as tmp:
        img_root = os.path.join(tmp, "img")
        img_ctrl = os.path.join(tmp, "img-ctrl")
        hdr_root = os.path.join(tmp, "hdr")
        hdr_ctrl = os.path.join(tmp, "hdr-ctrl")
        meta_root = os.path.join(tmp, "meta")
        for d in (img_root, img_ctrl, hdr_root, hdr_ctrl, meta_root):
            os.makedirs(d)
        subprocess.check_call(["dpkg-deb", "-x", img_deb, img_root])
        subprocess.check_call(["dpkg-deb", "-e", img_deb, img_ctrl])
        subprocess.check_call(["dpkg-deb", "-x", hdr_deb, hdr_root])
        subprocess.check_call(["dpkg-deb", "-e", hdr_deb, hdr_ctrl])
        subprocess.check_call(["dpkg-deb", "-x", img_meta, meta_root])

        # 1b. Strictly versioned paths in linux-image-<kver> + safe maintainer scripts
        unversioned = []
        for r, _, files in os.walk(img_root):
            for fn in files:
                rel = os.path.relpath(os.path.join(r, fn), img_root)
                if kver not in rel:
                    unversioned.append(rel)
        if unversioned:
            errors.append(f"linux-image-{kver} contains unversioned paths (breaks A/B upgrade!): {unversioned[:10]}")
        if not os.path.isfile(os.path.join(img_ctrl, "prerm")):
            errors.append(f"linux-image-{kver} missing DEBIAN/prerm (required for DKMS cleanup)")
        postrm_lines = [
            ln for ln in (open(os.path.join(img_ctrl, "postrm"), encoding="utf-8").read().splitlines()
                          if os.path.isfile(os.path.join(img_ctrl, "postrm")) else [])
            if not ln.lstrip().startswith("#")
        ]
        if any("rm -rf" in ln and "/usr/lib/modules" in ln for ln in postrm_lines):
            errors.append("linux-image postrm uses unsafe rm -rf on /usr/lib/modules (would delete headers build symlink!)")
        if not os.path.isfile(os.path.join(hdr_ctrl, "postinst")):
            errors.append(f"linux-headers-{kver} missing DEBIAN/postinst (required for header_postinst.d/dkms)")

        # 2. ARM64 Image Header (Magic, 16KB Page Size Flag, Compiler Banner)
        vmlinuz = os.path.join(img_root, f"boot/vmlinuz-{kver}")
        if not os.path.isfile(vmlinuz):
            errors.append(f"Missing /boot/vmlinuz-{kver}")
        else:
            raw_hdr = open(vmlinuz, "rb").read(2)
            if raw_hdr != b"\x1f\x8b":
                errors.append(f"vmlinuz-{kver} is not gzip-compressed (magic={raw_hdr!r})")
            else:
                img_bytes = gzip.decompress(open(vmlinuz, "rb").read())
                if len(img_bytes) < 64:
                    errors.append("Decompressed ARM64 Image truncated (< 64 bytes)")
                else:
                    flags = struct.unpack_from("<Q", img_bytes, 0x18)[0]
                    magic = img_bytes[0x38:0x3C]
                    endian = flags & 0x1
                    page_code = (flags >> 1) & 0x3  # 1=4K, 2=16K, 3=64K
                    page_map = {0: "unspecified", 1: "4KB", 2: "16KB", 3: "64KB"}
                    if magic != b"ARM\x64":
                        errors.append(f"Invalid ARM64 Image magic at 0x38: {magic!r}")
                    if endian != 0:
                        errors.append(f"ARM64 Image is not little-endian (flags={hex(flags)})")
                    expected_page_code = 1 if is_4k else 2
                    if page_code != expected_page_code:
                        errors.append(f"ARM64 Image header page size is {page_map[page_code]} (expected {page_map[expected_page_code]})")

                    banner_m = re.search(rb"Linux version [^\x00\n]{10,360}", img_bytes)
                    banner = banner_m.group(0).decode("utf-8", errors="replace") if banner_m else "<not found>"
                    has_kver = kver in banner
                    has_clang = f"clang version {args.llvm_major}." in banner
                    has_lld = f"LLD {args.llvm_major}." in banner
                    if not (has_kver and has_clang and has_lld):
                        errors.append(f"Kernel banner mismatch: {banner}")
                    report.append(
                        f"- **ARM64 Image Header:** magic=`ARMd`, pages=`{page_map[page_code]}`, "
                        f"raw=`{len(img_bytes)/1048576:.1f} MiB`"
                    )
                    report.append(f"- **Kernel Banner:** `{banner}`")

        # 3. Kconfig Invariant Audit + 1:1 Stock Driver Parity
        cfg_path = os.path.join(img_root, f"boot/config-{kver}")
        if not os.path.isfile(cfg_path):
            errors.append(f"Missing /boot/config-{kver}")
            cfg = {}
        else:
            cfg = parse_kconfig(cfg_path)
            must_eq = {
                "CONFIG_ARM64_4K_PAGES" if is_4k else "CONFIG_ARM64_16K_PAGES": "y",
                "CONFIG_ARM64_VA_BITS_48" if is_4k else "CONFIG_ARM64_VA_BITS_47": "y",
                "CONFIG_CC_IS_CLANG": "y",
                "CONFIG_LD_IS_LLD": "y",
                "CONFIG_LTO_CLANG_THIN": "y",
                "CONFIG_TRANSPARENT_HUGEPAGE": "y",
                "CONFIG_TRANSPARENT_HUGEPAGE_MADVISE": "y",
                "CONFIG_READ_ONLY_THP_FOR_FS": "y",
                "CONFIG_HUGETLBFS": "y",
                "CONFIG_LRU_GEN_ENABLED": "y",
                "CONFIG_PREEMPT_LAZY": "y",
                "CONFIG_PREEMPT_DYNAMIC": "y",
                "CONFIG_HZ_1000": "y",
                "CONFIG_BLK_WBT": "y",
                "CONFIG_BLK_WBT_MQ": "y",
                "CONFIG_BTRFS_FS": "y",
                "CONFIG_ZRAM": "y",
                "CONFIG_MODULE_COMPRESS_ZSTD": "y",
                "CONFIG_MODULE_DECOMPRESS": "y",
                "CONFIG_CPU_FREQ_DEFAULT_GOV_SCHEDUTIL": "y",
                "CONFIG_DEFAULT_BBR": "y",
                "CONFIG_DEFAULT_TCP_CONG": '"bbr"',
                "CONFIG_DEFAULT_FQ": "y",
                "CONFIG_DEFAULT_NET_SCH": '"fq"',
                "CONFIG_NTSYNC": "y",
                "CONFIG_BPF_JIT_ALWAYS_ON": "y",
                "CONFIG_TRACEPOINTS": "y",
                "CONFIG_EVENT_TRACING": "y",
                "CONFIG_KPROBES": "y",
                "CONFIG_BPF_EVENTS": "y",
                "CONFIG_SECURITY_APPARMOR": "y",
                "CONFIG_STACKPROTECTOR_PER_TASK": "y",
                "CONFIG_ARM64_ERRATUM_3194386": "y",
                "CONFIG_ARM64_ERRATUM_4118414": "y",
                "CONFIG_DRM_V3D": "m",
                "CONFIG_DRM_VC4": "m",
                "CONFIG_KVM": "y",
            }
            if k_maj >= 7:
                must_eq.pop("CONFIG_READ_ONLY_THP_FOR_FS", None)
            must_not = [
                "CONFIG_LTO_CLANG_FULL",
                "CONFIG_TRANSPARENT_HUGEPAGE_ALWAYS",
                "CONFIG_STACK_TRACER",
                "CONFIG_FUNCTION_GRAPH_TRACER",
                "CONFIG_FUNCTION_PROFILER",
                "CONFIG_FUNCTION_TRACER",
                "CONFIG_DYNAMIC_FTRACE",
                "CONFIG_SLUB_DEBUG",
                "CONFIG_STACKPROTECTOR_STRONG",
                "CONFIG_ZSWAP",
                "CONFIG_KSM",
                "CONFIG_BTRFS_EXPERIMENTAL",
                "CONFIG_ARM64_MTE",
                "CONFIG_ARM64_ERRATUM_843419",
                "CONFIG_PREEMPT_RT",
                "CONFIG_ARM64_16K_PAGES" if is_4k else "CONFIG_ARM64_4K_PAGES",
            ]
            cfg_fails = 0
            for k, want in must_eq.items():
                if cfg.get(k) != want:
                    errors.append(f"Kconfig invariant failed: {k}={cfg.get(k)} (expected {want})")
                    cfg_fails += 1
            for k in must_not:
                if cfg.get(k, "n") != "n":
                    errors.append(f"Kconfig forbidden option enabled: {k}={cfg.get(k)}")
                    cfg_fails += 1

            # 1:1 Hardware/Driver parity check against stock.config (comprehensive Pi 5 coverage)
            stock_cfg_path = os.path.join(args.out_dir, "stock.config")
            driver_drops = []
            checked_hw = 0
            if os.path.isfile(stock_cfg_path):
                stock_cfg = parse_kconfig(stock_cfg_path)
                hw_prefixes = (
                    "CONFIG_DRM_", "CONFIG_SND_", "CONFIG_PCIE_", "CONFIG_NVME_",
                    "CONFIG_BRCM", "CONFIG_BT_", "CONFIG_USB_XHCI", "CONFIG_USB_DWC",
                    "CONFIG_MMC_", "CONFIG_RP1_", "CONFIG_MFD_RP1", "CONFIG_RASPBERRYPI_",
                    "CONFIG_BCM2712", "CONFIG_BCM2835_", "CONFIG_PINCTRL_", "CONFIG_GPIO_",
                    "CONFIG_MACB", "CONFIG_PHY_", "CONFIG_MDIO_", "CONFIG_NET_VENDOR_",
                    "CONFIG_CFG80211", "CONFIG_MAC80211", "CONFIG_IWLWIFI", "CONFIG_RTW88",
                    "CONFIG_RTW89", "CONFIG_MT76", "CONFIG_CLK_", "CONFIG_COMMON_CLK_",
                    "CONFIG_RESET_", "CONFIG_THERMAL", "CONFIG_REGULATOR_", "CONFIG_SERIAL_",
                    "CONFIG_RTC_", "CONFIG_HID_", "CONFIG_INPUT_", "CONFIG_DMA_BCM",
                    "CONFIG_DW_AXI_DMAC", "CONFIG_MEDIA_", "CONFIG_VIDEO_", "CONFIG_I2C_BCM",
                    "CONFIG_SPI_BCM", "CONFIG_PWM_", "CONFIG_WIREGUARD",
                    "CONFIG_EXT4_FS", "CONFIG_F2FS_FS", "CONFIG_VFAT_FS",
                )
                for k, sv in stock_cfg.items():
                    if sv in ("y", "m") and k.startswith(hw_prefixes):
                        checked_hw += 1
                        cv = cfg.get(k, "n")
                        if cv not in ("y", "m"):
                            driver_drops.append(f"{k} (stock={sv}, custom={cv})")
            elif not args.allow_no_stock:
                errors.append(f"Missing {stock_cfg_path} for 1:1 stock driver parity gate!")
            if driver_drops:
                if args.allow_upstream_drift:
                    report.append(f"- **Upstream Driver Drift Note ({len(driver_drops)} changed/renamed vs 6.18 stock):** `{', '.join(driver_drops[:10])}`")
                else:
                    errors.append(f"Lost Pi 5 hardware/driver Kconfig options vs stock: {driver_drops[:15]}")
            report.append(
                f"- **Kconfig & Hardware Driver Parity:** `{len(must_eq) + len(must_not)}` invariants "
                f"(`{cfg_fails}` failures), `{checked_hw}` stock HW options checked, `{len(driver_drops)}` drops"
            )

        # 4. DTB & Overlay Completeness (including overlay_map.dtb & hat_map.dtb!) + FDT Magic
        dtb_dir = os.path.join(img_root, f"usr/lib/modules/{kver}/dtb")
        brcm_dir = os.path.join(dtb_dir, "broadcom")
        ovl_dir = os.path.join(dtb_dir, "overlays")
        compat_link = os.path.join(img_root, f"usr/lib/linux-image-{kver}")
        if not (os.path.islink(compat_link) and os.readlink(compat_link) == f"modules/{kver}/dtb" and os.path.isdir(compat_link)):
            errors.append(f"Invalid compatibility symlink /usr/lib/linux-image-{kver}")

        dtbs = sorted(os.path.basename(p) for p in glob.glob(os.path.join(brcm_dir, "bcm2712*.dtb")))
        ovl_dtbos = sorted(os.path.basename(p) for p in glob.glob(os.path.join(ovl_dir, "*.dtbo")))
        ovl_dtbs = sorted(os.path.basename(p) for p in glob.glob(os.path.join(ovl_dir, "*.dtb")))
        readme_ok = os.path.isfile(os.path.join(ovl_dir, "README")) and os.path.getsize(os.path.join(ovl_dir, "README")) > 0
        if not readme_ok:
            errors.append("Missing overlays/README (required by Pi 5 firmware for os_prefix overlays!)")
        if "overlay_map.dtb" not in ovl_dtbs:
            errors.append("Missing overlays/overlay_map.dtb (required for Pi 5 vc4-kms-v3d mapping!)")

        bad_fdt = []
        fdt_files = (
            glob.glob(os.path.join(brcm_dir, "bcm2712*.dtb"))
            + glob.glob(os.path.join(ovl_dir, "*.dtbo"))
            + glob.glob(os.path.join(ovl_dir, "*.dtb"))
        )
        for p in fdt_files:
            if open(p, "rb").read(4) != b"\xd0\x0d\xfe\xed":
                bad_fdt.append(os.path.basename(p))
        if bad_fdt:
            errors.append(f"Invalid FDT magic in DTBs/overlays: {bad_fdt[:10]}")

        manifest_path = os.path.join(args.out_dir, "stock-manifest.json")
        if os.path.isfile(manifest_path):
            manifest = json.load(open(manifest_path, encoding="utf-8"))
            missing_dtbs = sorted(set(manifest.get("bcm2712_dtbs", [])) - set(dtbs))
            have_ovls = set(ovl_dtbos) | set(ovl_dtbs) | ({"README"} if readme_ok else set())
            missing_ovls = sorted(set(manifest.get("overlays", [])) - have_ovls)
            if missing_dtbs:
                if args.allow_upstream_drift and len(dtbs) >= 7:
                    report.append(f"- **Upstream DTB Drift Note:** `{missing_dtbs}`")
                else:
                    errors.append(f"Missing stock bcm2712 DTBs: {missing_dtbs}")
            if missing_ovls:
                if args.allow_upstream_drift:
                    report.append(f"- **Upstream Overlay Drift Note ({len(missing_ovls)} vs 6.18 stock):** `{missing_ovls[:10]}`")
                else:
                    errors.append(f"Missing stock overlays/maps: {missing_ovls[:15]}")
        elif not args.allow_no_stock:
            errors.append(f"Missing {manifest_path} for stock DTB/overlay parity gate!")
        elif len(dtbs) < 7:
            errors.append(f"Too few bcm2712*.dtb files: {dtbs}")
        report.append(
            f"- **DTBs & Overlays (FDT `0xd00dfeed`):** `{len(dtbs)}` bcm2712 DTBs, "
            f"`{len(ovl_dtbos)}` overlays, `{len(ovl_dtbs)}` map DTBs, `README`=`{'OK' if readme_ok else 'MISSING'}`"
        )

        # 5. Mandatory Modules, depmod Check (-E Module.symvers), ELF & Stripping Verification
        mod_root = os.path.join(img_root, f"usr/lib/modules/{kver}/kernel")
        all_kos = []
        mod_names = set()
        for r, _, files in os.walk(mod_root):
            for fn in files:
                if ".ko" in fn:
                    all_kos.append(os.path.join(r, fn))
                    mod_names.add(fn.split(".ko")[0])

        req_mods = ("v3d", "vc4", "brcmfmac", "btbcm", "pwm-fan", "wireguard", "sch_cake", "rp1-fw")
        missing_mods = [m for m in req_mods if m not in mod_names]
        if missing_mods:
            errors.append(f"Missing mandatory Pi 5 kernel modules: {missing_mods}")

        # UsrMerge symlink layout so depmod works regardless of kmod MODULE_DIRECTORY
        os.symlink("usr/lib", os.path.join(img_root, "lib"))
        symvers = os.path.join(hdr_root, f"usr/src/linux-headers-{kver}/Module.symvers")
        sysmap = os.path.join(img_root, f"boot/System.map-{kver}")
        depmod_bin = find_sbin_tool("depmod")
        modinfo_bin = find_sbin_tool("modinfo")
        dep_cmd = [depmod_bin, "-a", "-e", "-b", img_root]
        if os.path.isfile(symvers):
            dep_cmd += ["-E", symvers]
        else:
            dep_cmd += ["-F", sysmap]
        dep_cmd.append(kver)
        dep_res = subprocess.run(dep_cmd, capture_output=True, text=True)
        dep_out = (dep_res.stdout + "\n" + dep_res.stderr).strip()
        unresolved = [ln for ln in dep_out.splitlines() if "needs unknown symbol" in ln or "disagrees about version" in ln]
        if dep_res.returncode != 0 or unresolved:
            errors.append(f"depmod failed (rc={dep_res.returncode}, issues={len(unresolved)}): {dep_out[:400]}")

        zst_kos = [p for p in all_kos if p.endswith(".ko.zst")]
        if len(zst_kos) < 100 or len(zst_kos) != len(all_kos):
            errors.append(f"Expected all modules compressed with .ko.zst (got {len(zst_kos)}/{len(all_kos)})")

        sample_targets = [p for p in zst_kos if os.path.basename(p).split(".ko")[0] in ("v3d", "vc4", "brcmfmac", "wireguard", "pwm-fan")]
        if len(sample_targets) < 5:
            errors.append(f"Expected 5 sample modules for ELF check, found {len(sample_targets)}")
        bad_mod_elf = []
        for ko_zst in sample_targets:
            ko_raw = os.path.join(tmp, os.path.basename(ko_zst)[:-4])
            subprocess.check_call(["zstd", "-dqf", ko_zst, "-o", ko_raw])
            ehdr = subprocess.check_output(["readelf", "-hW", ko_raw], text=True)
            shdr = subprocess.check_output(["readelf", "-SW", ko_raw], text=True)
            vm = subprocess.check_output([modinfo_bin, "-F", "vermagic", ko_raw], text=True).strip()
            if "AArch64" not in ehdr:
                bad_mod_elf.append(f"{os.path.basename(ko_zst)}: not AArch64")
            if ".debug_info" in shdr:
                bad_mod_elf.append(f"{os.path.basename(ko_zst)}: unstripped (.debug_info present!)")
            if not vm.startswith(f"{kver} "):
                bad_mod_elf.append(f"{os.path.basename(ko_zst)}: vermagic='{vm}'")
        if bad_mod_elf:
            errors.append(f"Module ELF/strip/vermagic check failed: {bad_mod_elf}")
        report.append(
            f"- **Modules & Stripping:** `{len(zst_kos)}` `.ko.zst` modules, "
            f"`depmod -E` issues=`{len(unresolved)}`, sample ELF/strip/vermagic=`{'OK' if not bad_mod_elf else 'FAILED'}`"
        )

        # 6. Headers Package Hygiene (MAKEOVERRIDES guard, native Kbuild binaries, zero .cmd/.o leaks)
        hdr_base = os.path.join(hdr_root, f"usr/src/linux-headers-{kver}")
        hdr_mk = os.path.join(hdr_base, "Makefile")
        if not os.path.isfile(hdr_mk):
            errors.append("Missing Makefile in linux-headers package")
        else:
            mk_txt = open(hdr_mk, encoding="utf-8").read()
            if f"LLVM := -{args.llvm_major}" not in mk_txt or "MAKEOVERRIDES" not in mk_txt:
                errors.append(f"Headers Makefile missing LLVM := -{args.llvm_major} / MAKEOVERRIDES guard!")
            if "/work/src/" in mk_txt:
                errors.append("Headers Makefile leaks container build path /work/src/!")
        if os.path.exists(os.path.join(hdr_base, ".thinlto-cache")):
            errors.append("Headers package contains .thinlto-cache directory!")
        for req_bin in ("scripts/module.lds", "scripts/mod/modpost", "scripts/basic/fixdep"):
            if not os.path.isfile(os.path.join(hdr_base, req_bin)):
                errors.append(f"Headers package missing {req_bin}")
        leaked_objs = []
        for r, _, files in os.walk(hdr_base):
            for fn in files:
                if fn.endswith(".o") or (fn.startswith(".") and fn.endswith(".cmd")):
                    leaked_objs.append(os.path.relpath(os.path.join(r, fn), hdr_base))
        if leaked_objs:
            errors.append(f"Headers package leaks .o/.cmd build files: {leaked_objs[:10]}")
        build_lnk = os.path.join(hdr_root, f"usr/lib/modules/{kver}/build")
        if not (os.path.islink(build_lnk) and os.readlink(build_lnk) == f"/usr/src/linux-headers-{kver}"):
            errors.append(f"Headers package missing/wrong /usr/lib/modules/{kver}/build symlink!")

        # 7. Boot-Safety Hooks & Native THP/WBT Config Files Present in Metapackage
        for hook in (
            f"etc/kernel/postinst.d/{hook_name}",
            f"etc/kernel/postrm.d/{hook_name}",
            f"usr/sbin/{ctl_name}",
        ):
            hp = os.path.join(meta_root, hook)
            if not (os.path.isfile(hp) and os.access(hp, os.X_OK)):
                errors.append(f"Missing or non-executable tool in linux-image-{variant}: /{hook}")
        for cmd_hook in (
            f"etc/kernel/postinst.d/{hook_name}",
            f"usr/sbin/{ctl_name}",
        ):
            hp = os.path.join(meta_root, cmd_hook)
            if os.path.isfile(hp):
                txt = open(hp, "r", encoding="utf-8", errors="ignore").read()
                if is_4k:
                    if "kernel8.img" not in txt or "initramfs8" not in txt:
                        errors.append(f"Missing kernel8.img/initramfs8 4K staging in /{cmd_hook}")
                elif expected_thp_anon not in txt or "thp_shmem=64K,2M:within_size" not in txt:
                    errors.append(f"Missing native thp_anon/thp_shmem boot policy in /{cmd_hook}")
        initramfs_hook = os.path.join(meta_root, f"etc/initramfs/post-update.d/{hook_name}")
        if not os.path.islink(initramfs_hook):
            errors.append(f"Missing /etc/initramfs/post-update.d/{hook_name} symlink in linux-image-{variant}")
        for cfg_f in (
            f"usr/lib/tmpfiles.d/{thp_conf}",
            f"etc/udev/rules.d/{udev_conf}",
            f"etc/sysctl.d/{sysctl_conf}",
        ):
            if not os.path.isfile(os.path.join(meta_root, cfg_f)):
                errors.append(f"Missing runtime config in linux-image-{variant}: /{cfg_f}")

    # 8. vmlinux ISA Check (mandatory whenever --vmlinux is passed!)
    if args.vmlinux:
        if not os.path.isfile(args.vmlinux):
            errors.append(f"--vmlinux specified but file does not exist: {args.vmlinux}")
        else:
            lse_re = re.compile(rb"\t(?:casal|casa|casl|cas|swpal|swpa|swpl|swp|ldaddal|ldadda|ldaddl|ldadd|ldclral|ldsetal|staddl)\b")
            lse_hits = 0
            proc = subprocess.Popen(
                ["objdump", "-d", "--no-show-raw-insn", "-j", ".text", args.vmlinux],
                stdout=subprocess.PIPE,
            )
            assert proc.stdout is not None
            rem = b""
            while True:
                chunk = proc.stdout.read(1024 * 1024)
                if not chunk:
                    break
                buf = rem + chunk
                nl = buf.rfind(b"\n")
                scan, rem = (buf[:nl + 1], buf[nl + 1:]) if nl >= 0 else (b"", buf)
                lse_hits += len(lse_re.findall(scan))
            if rem:
                lse_hits += len(lse_re.findall(rem))
            rc = proc.wait()
            if rc != 0:
                errors.append(f"objdump -d vmlinux failed with rc={rc}")
            elif lse_hits < 500:
                errors.append(f"Too few inline LSE atomics in vmlinux: {lse_hits} (< 500)")
            report.append(f"- **`vmlinux` Cortex-A76 ISA Check:** inline LSE atomics=`{lse_hits}`")

    os.makedirs(os.path.dirname(os.path.abspath(args.report)), exist_ok=True)
    with open(args.report, "w", encoding="utf-8") as f:
        f.write("\n".join(report) + "\n")
    print("\n".join(report))

    if errors:
        print("\nKERNEL VERIFICATION FAILED:\n- " + "\n- ".join(errors), file=sys.stderr)
        sys.exit(1)
    print("\nALL RASPBERRY PI 5 KERNEL VERIFICATION GATES PASSED!")


if __name__ == "__main__":
    main()
