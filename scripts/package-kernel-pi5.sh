#!/usr/bin/env bash
# ==============================================================================
# LMDE 7 ARM64 (Raspberry Pi 5 / CM5 / Pi 500)
# Co-Existing Kernel Debian Packager (DEP17 UsrMerge + os_prefix + tryboot)
#
# Builds 4 Debian packages with maximum xz compression (-Zxz -z9 -Sextreme):
#   1. linux-image-<kver>     (100% versioned paths ONLY -> zero dpkg conflicts
#                              during parallel A/B kernel upgrades!)
#   2. linux-headers-<kver>   (native arm64 headers + Kbuild scripts + LLVM := -19
#                              + MAKEOVERRIDES guard + DKMS header_postinst hook)
#   3. linux-image-lmde-pi5   (metapackage + unversioned boot-safety hooks,
#                              initramfs post-update hook, lmde-kernel-ctl CLI,
#                              and RAM-adaptive mTHP/WBT/compaction runtime tuning)
#   4. linux-headers-lmde-pi5 (metapackage -> exact linux-headers-<kver>)
#
# Strictly co-exists beside stock linux-image-rpi-2712 (never touches
# /boot/firmware/kernel_2712.img or /boot/firmware/config.txt on install).
# ==============================================================================
set -euo pipefail

SRC_DIR=""
BUILD_DIR=""
OUT_DIR=""
KVER=""
DEB_VER=""
LLVM_MAJOR="19"
PAGE_SIZE_KB="16"
VARIANT=""
SLOT_BASE=""

while [[ $# -gt 0 ]]; do
  [[ $# -ge 2 ]] || { echo "ERROR: Missing value for $1" >&2; exit 2; }
  case "$1" in
    --src-dir) SRC_DIR="$2"; shift 2 ;;
    --build-dir) BUILD_DIR="$2"; shift 2 ;;
    --out-dir) OUT_DIR="$2"; shift 2 ;;
    --kver) KVER="$2"; shift 2 ;;
    --deb-ver) DEB_VER="$2"; shift 2 ;;
    --llvm-major) LLVM_MAJOR="$2"; shift 2 ;;
    --page-size) PAGE_SIZE_KB="$2"; shift 2 ;;
    --variant) VARIANT="$2"; shift 2 ;;
    --slot-base) SLOT_BASE="$2"; shift 2 ;;
    *) echo "Unknown arg: $1" >&2; exit 2 ;;
  esac
done

if [[ "$PAGE_SIZE_KB" != "16" && "$PAGE_SIZE_KB" != "4" ]]; then
  echo "ERROR: --page-size must be 16 or 4 (got '${PAGE_SIZE_KB}')" >&2
  exit 2
fi

for v in SRC_DIR BUILD_DIR OUT_DIR KVER DEB_VER; do
  if [[ -z "${!v}" ]]; then
    echo "ERROR: Missing required argument for ${v}" >&2
    exit 2
  fi
done

LLVM_SUFFIX="-${LLVM_MAJOR}"
THREADS="$(nproc)"
STAGE_ROOT="$(mktemp -d /tmp/lmde-kpkg-XXXXXX)"
trap 'rm -rf "$STAGE_ROOT"' EXIT

if [[ -z "$VARIANT" ]]; then
  if [[ "$PAGE_SIZE_KB" == "4" ]]; then
    VARIANT="lmde-pi5-4k"
  else
    VARIANT="lmde-pi5"
  fi
fi

if [[ -z "$SLOT_BASE" ]]; then
  if [[ "$VARIANT" == "lmde-pi5-4k" ]]; then
    SLOT_BASE="lmde-pi5"
  else
    SLOT_BASE="$VARIANT"
  fi
fi

HOOK_NAME="zz-${VARIANT}-kernel"
if [[ "$VARIANT" == "lmde-pi5" ]]; then
  CTL_NAME="lmde-kernel-ctl"
else
  CTL_NAME="lmde-kernel-${VARIANT#lmde-pi5-}-ctl"
fi
THP_CONF="${VARIANT}-thp.conf"
UDEV_CONF="91-${VARIANT}-kernel.rules"
SYSCTL_CONF="99-${VARIANT}-kernel.conf"

IMG_PKG="linux-image-${KVER}"
HDR_PKG="linux-headers-${KVER}"
IMG_META="linux-image-${VARIANT}"
HDR_META="linux-headers-${VARIANT}"

IMG_DIR="${STAGE_ROOT}/${IMG_PKG}"
HDR_DIR="${STAGE_ROOT}/${HDR_PKG}"
IMG_META_DIR="${STAGE_ROOT}/${IMG_META}"
HDR_META_DIR="${STAGE_ROOT}/${HDR_META}"

mkdir -p \
  "${IMG_DIR}/DEBIAN" \
  "${IMG_DIR}/boot" \
  "${IMG_DIR}/usr/lib/modules/${KVER}" \
  "${HDR_DIR}/DEBIAN" \
  "${HDR_DIR}/usr/src/linux-headers-${KVER}" \
  "${HDR_DIR}/usr/lib/modules/${KVER}" \
  "${IMG_META_DIR}/DEBIAN" \
  "${IMG_META_DIR}/etc/kernel/postinst.d" \
  "${IMG_META_DIR}/etc/kernel/postrm.d" \
  "${IMG_META_DIR}/etc/initramfs/post-update.d" \
  "${IMG_META_DIR}/etc/udev/rules.d" \
  "${IMG_META_DIR}/etc/sysctl.d" \
  "${IMG_META_DIR}/usr/sbin" \
  "${IMG_META_DIR}/usr/lib/tmpfiles.d" \
  "${HDR_META_DIR}/DEBIAN"

# ==============================================================================
# 1. Stage linux-image-<kver> (100% versioned paths ONLY, DEP17 UsrMerge)
# ==============================================================================
cp -f "${BUILD_DIR}/arch/arm64/boot/Image.gz" "${IMG_DIR}/boot/vmlinuz-${KVER}"
cp -f "${BUILD_DIR}/.config"                  "${IMG_DIR}/boot/config-${KVER}"
cp -f "${BUILD_DIR}/System.map"               "${IMG_DIR}/boot/System.map-${KVER}"
chmod 0644 "${IMG_DIR}/boot/"*

# Install stripped, zstd-19 compressed modules directly into /usr/lib/modules/<kver>
make -C "$SRC_DIR" O="$BUILD_DIR" \
  ARCH=arm64 \
  LLVM="${LLVM_SUFFIX}" \
  -j"${THREADS}" \
  INSTALL_MOD_PATH="${IMG_DIR}/usr" \
  INSTALL_MOD_STRIP=1 \
  STRIP="llvm-strip-${LLVM_MAJOR}" \
  ZSTD="zstd -19 -T0" \
  DEPMOD=/bin/true \
  modules_install

# Remove build/source symlinks from image package (owned by linux-headers-<kver>)
rm -f "${IMG_DIR}/usr/lib/modules/${KVER}/build" "${IMG_DIR}/usr/lib/modules/${KVER}/source"

# Install DTBs & Overlays into /usr/lib/modules/<kver>/dtb + compatibility symlink
# /usr/lib/linux-image-<kver> -> modules/<kver>/dtb (matches Debian Trixie RPi OS!)
DTB_DST="${IMG_DIR}/usr/lib/modules/${KVER}/dtb"
mkdir -p "${DTB_DST}/broadcom" "${DTB_DST}/overlays"

make -C "$SRC_DIR" O="$BUILD_DIR" \
  ARCH=arm64 \
  LLVM="${LLVM_SUFFIX}" \
  INSTALL_DTBS_PATH="${DTB_DST}" \
  dtbs_install

# Ensure overlays/README & overlay_map.dtb are present (REQUIRED by Pi 5 firmware!)
if [[ -f "${SRC_DIR}/arch/arm/boot/dts/overlays/README" ]]; then
  cp -f "${SRC_DIR}/arch/arm/boot/dts/overlays/README" "${DTB_DST}/overlays/README"
elif [[ -f "${SRC_DIR}/arch/arm64/boot/dts/overlays/README" ]]; then
  cp -f "${SRC_DIR}/arch/arm64/boot/dts/overlays/README" "${DTB_DST}/overlays/README"
fi
if [[ ! -s "${DTB_DST}/overlays/README" ]]; then
  echo "ERROR: overlays/README missing — Pi 5 firmware refuses os_prefix overlays without it!" >&2
  exit 1
fi
if [[ ! -s "${DTB_DST}/overlays/overlay_map.dtb" ]]; then
  echo "ERROR: overlays/overlay_map.dtb missing — Pi 5 vc4-kms-v3d mapping requires it!" >&2
  exit 1
fi

ln -s "modules/${KVER}/dtb" "${IMG_DIR}/usr/lib/linux-image-${KVER}"

# Maintainer scripts for linux-image-<kver> (postinst, prerm, postrm)
cat << EOF > "${IMG_DIR}/DEBIAN/postinst"
#!/bin/sh
set -e
version="${KVER}"
image_path="/boot/vmlinuz-\${version}"
if [ "\$1" != "configure" ]; then
    exit 0
fi
depmod "\$version"
export INITRD=Yes
if command -v linux-run-hooks >/dev/null 2>&1; then
    linux-run-hooks image postinst "\$version" "\$image_path" -- "\$@"
elif [ -d /etc/kernel/postinst.d ]; then
    DEB_MAINT_PARAMS="\$*" run-parts --report --exit-on-error --arg="\$version" --arg="\$image_path" /etc/kernel/postinst.d
fi
exit 0
EOF
chmod 0755 "${IMG_DIR}/DEBIAN/postinst"

cat << EOF > "${IMG_DIR}/DEBIAN/prerm"
#!/bin/sh
set -e
version="${KVER}"
image_path="/boot/vmlinuz-\${version}"
if [ "\$1" != "remove" ]; then
    exit 0
fi
if command -v linux-run-hooks >/dev/null 2>&1; then
    linux-run-hooks image prerm "\$version" "\$image_path" -- "\$@"
elif [ -d /etc/kernel/prerm.d ]; then
    DEB_MAINT_PARAMS="\$*" run-parts --report --exit-on-error --arg="\$version" --arg="\$image_path" /etc/kernel/prerm.d
fi
exit 0
EOF
chmod 0755 "${IMG_DIR}/DEBIAN/prerm"

cat << EOF > "${IMG_DIR}/DEBIAN/postrm"
#!/bin/sh
set -e
version="${KVER}"
image_path="/boot/vmlinuz-\${version}"
if command -v linux-run-hooks >/dev/null 2>&1; then
    linux-run-hooks image postrm "\$version" "\$image_path" -- "\$@"
elif [ -d /etc/kernel/postrm.d ]; then
    DEB_MAINT_PARAMS="\$*" run-parts --report --exit-on-error --arg="\$version" --arg="\$image_path" /etc/kernel/postrm.d
fi
if [ "\$1" = "purge" ]; then
    rm -f "/boot/initrd.img-\${version}"
    # Remove ONLY depmod-generated index files; never rm -rf /usr/lib/modules/<ver>
    # (which also owns linux-headers-<ver>'s build symlink & DKMS files!)
    for f in modules.dep modules.dep.bin modules.alias modules.alias.bin \
             modules.symbols modules.symbols.bin modules.softdep modules.devname \
             modules.weakdep modules.builtin.bin modules.builtin.alias.bin \
             modules.isapnpmap modules.pcimap modules.usbmap modules.ofmap; do
        rm -f "/usr/lib/modules/\${version}/\${f}"
    done
    rmdir --ignore-fail-on-non-empty "/usr/lib/modules/\${version}" 2>/dev/null || true
fi
exit 0
EOF
chmod 0755 "${IMG_DIR}/DEBIAN/postrm"

IMG_KB="$(du -sk "${IMG_DIR}" | awk '{print $1}')"
cat << EOF > "${IMG_DIR}/DEBIAN/control"
Package: ${IMG_PKG}
Source: linux-${VARIANT}
Version: ${DEB_VER}
Architecture: arm64
Maintainer: LMDE ARM64 Project <noreply@gamingtux.github.io>
Installed-Size: ${IMG_KB}
Pre-Depends: linux-base (>= 4.12~)
Depends: initramfs-tools (>= 0.120+deb8u2) | linux-initramfs-tool, kmod
Recommends: apparmor, ${IMG_META} (= ${DEB_VER})
Section: kernel
Priority: optional
Homepage: https://github.com/GamingTux/lmde-arm64
Description: Universal Max-Performance Linux ${KVER} kernel for Raspberry Pi 5 (BCM2712)
 Co-existing Raspberry Pi 5 / CM5 / Pi 500 kernel built with Clang ${LLVM_MAJOR} + ThinLTO,
 Cortex-A76 scheduling, ${PAGE_SIZE_KB}KB pages + mTHP (2MB contpte) + V3D GPU superpages,
 PREEMPT_LAZY + HZ_1000, BLK_WBT, built-in Btrfs/ZRAM/BBR/FQ/NTSYNC, ZSTD modules,
 and exact Cortex-A76 r4p1 errata. Contains strictly versioned paths for zero-conflict
 parallel installation beside stock linux-image-rpi-2712.
EOF

# ==============================================================================
# 2. Stage linux-headers-<kver> (Native ARM64 + LLVM=-19 MAKEOVERRIDES + DKMS!)
# ==============================================================================
HDR_DST="${HDR_DIR}/usr/src/linux-headers-${KVER}"

# Copy source-tree Kbuild/header files (real top-level Makefile lives here!)
(
  cd "$SRC_DIR"
  find . -maxdepth 1 \( -name 'Makefile*' -o -name 'Kconfig*' -o -name '*.pl' \)
  find arch/arm64 -maxdepth 1 \( -name 'Makefile*' -o -name 'Kconfig*' -o -name 'module.lds' \)
  find include scripts -type f -o -type l
  find arch/arm64/include -type f -o -type l
) | tar -C "$SRC_DIR" -cf - -T - | tar -C "$HDR_DST" -xf -

# Copy generated build-tree headers/scripts — NEVER copy BUILD_DIR/Makefile (O= wrapper)!
(
  cd "$BUILD_DIR"
  find . -maxdepth 1 \( -name '.config' -o -name 'Module.symvers' -o -name 'System.map' \)
  find include arch/arm64/include scripts -type f -o -type l 2>/dev/null || true
) | tar -C "$BUILD_DIR" -cf - -T - | tar -C "$HDR_DST" -xf -

# Prune build-only/bloat dirs & ALL .*.cmd / *.o / *.a files everywhere (upstream install-extmod-build parity)
rm -rf \
  "${HDR_DST}/.thinlto-cache" \
  "${HDR_DST}/scripts/gdb" \
  "${HDR_DST}/scripts/atomic" \
  "${HDR_DST}/scripts/dtc" \
  "${HDR_DST}/scripts/kconfig" \
  "${HDR_DST}/scripts/package"
find "${HDR_DST}" \( -name '*.o' -o -name '.*.cmd' -o -name '*.a' \) -delete

# Hard assertion: required native ARM64 Kbuild artifacts must be present
for req_hdr in \
  "${HDR_DST}/Makefile" \
  "${HDR_DST}/.config" \
  "${HDR_DST}/Module.symvers" \
  "${HDR_DST}/include/config/auto.conf" \
  "${HDR_DST}/scripts/module.lds" \
  "${HDR_DST}/scripts/mod/modpost" \
  "${HDR_DST}/scripts/basic/fixdep"; do
  test -s "$req_hdr" || { echo "ERROR: Missing required header artifact: ${req_hdr}" >&2; exit 1; }
done
test -x "${HDR_DST}/scripts/mod/modpost" || { echo "ERROR: modpost not executable!" >&2; exit 1; }
test -x "${HDR_DST}/scripts/basic/fixdep"  || { echo "ERROR: fixdep not executable!" >&2; exit 1; }

# Inject empirically verified LLVM=-19 + MAKEOVERRIDES guard at top of headers Makefile
python3 - "${HDR_DST}/Makefile" "$LLVM_MAJOR" "$SRC_DIR" << 'PY'
import sys
mk_path, llvm_major, src_dir = sys.argv[1], sys.argv[2], sys.argv[3]
with open(mk_path, "r", encoding="utf-8") as f:
    txt = f.read()

if src_dir in txt or "/work/src/" in txt:
    sys.exit(f"ERROR: {mk_path} contains build-tree wrapper path instead of top-level source Makefile!")

guard = f"""# LMDE Pi 5: Enforce matched Clang-{llvm_major}/LLD-{llvm_major} across top & recursive sub-makes
ifeq ($(origin LLVM), undefined)
  export LLVM := -{llvm_major}
else ifeq ($(LLVM),1)
  override LLVM := -{llvm_major}
  export LLVM
  MAKEOVERRIDES := $(filter-out LLVM=1,$(MAKEOVERRIDES))
endif
ifeq ($(CC),clang)
  override CC := clang-{llvm_major}
  export CC
endif
ifeq ($(LD),ld.lld)
  override LD := ld.lld-{llvm_major}
  export LD
endif
"""

if f"LLVM := -{llvm_major}" not in txt:
    with open(mk_path, "w", encoding="utf-8") as f:
        f.write(guard + "\n" + txt)
PY

ln -s "/usr/src/linux-headers-${KVER}" "${HDR_DIR}/usr/lib/modules/${KVER}/build"

# Trigger /etc/kernel/header_postinst.d/dkms whenever headers are installed!
cat << EOF > "${HDR_DIR}/DEBIAN/postinst"
#!/bin/sh
set -e
version="${KVER}"
if [ "\$1" != "configure" ]; then
    exit 0
fi
if command -v linux-run-hooks >/dev/null 2>&1; then
    linux-run-hooks headers postinst "\$version" -- "\$@"
elif [ -d /etc/kernel/header_postinst.d ]; then
    DEB_MAINT_PARAMS="\$*" run-parts --report --exit-on-error --arg="\$version" /etc/kernel/header_postinst.d
fi
exit 0
EOF
chmod 0755 "${HDR_DIR}/DEBIAN/postinst"

HDR_KB="$(du -sk "${HDR_DIR}" | awk '{print $1}')"
cat << EOF > "${HDR_DIR}/DEBIAN/control"
Package: ${HDR_PKG}
Source: linux-lmde-pi5
Version: ${DEB_VER}
Architecture: arm64
Maintainer: LMDE ARM64 Project <noreply@gamingtux.github.io>
Installed-Size: ${HDR_KB}
Pre-Depends: linux-base (>= 4.12~)
Depends: clang-${LLVM_MAJOR}, lld-${LLVM_MAJOR}, llvm-${LLVM_MAJOR}, libc6-dev, zstd, make, bc, libelf-dev, libssl-dev, flex, bison
Section: kernel
Priority: optional
Homepage: https://github.com/GamingTux/lmde-arm64
Description: Header files for Linux ${KVER} (LMDE Pi 5 Clang-${LLVM_MAJOR} ThinLTO)
 Native arm64 kernel headers and Kbuild scripts with automatic LLVM=-${LLVM_MAJOR}
 + MAKEOVERRIDES binding so DKMS and out-of-tree modules build cleanly out-of-the-box.
EOF

# ==============================================================================
# 3. Stage linux-image-lmde-pi5 (Metapackage + ALL Unversioned Hooks/CLI/Tuning)
#    Keeping unversioned files here guarantees zero dpkg file conflicts when
#    multiple linux-image-<kver> versions co-exist for A/B upgrades!
# ==============================================================================

# 3a. Isolated Boot-Slot Sync Hook (shared by kernel/postinst.d & initramfs/post-update.d)
cat << EOF_HDR > "${IMG_META_DIR}/etc/kernel/postinst.d/${HOOK_NAME}"
#!/bin/sh
# Sync LMDE Pi 5 custom kernel into its isolated os_prefix slot (/boot/firmware/${SLOT_BASE}/
# or /boot/firmware/${SLOT_BASE}-next/ when a different ${VARIANT} kernel is already active).
# NEVER overwrites stock /boot/firmware/kernel_2712.img or /boot/firmware/config.txt.
set -eu
VARIANT="${VARIANT}"
SLOT_BASE="${SLOT_BASE}"
CTL_NAME="${CTL_NAME}"
EOF_HDR
cat << 'EOF' >> "${IMG_META_DIR}/etc/kernel/postinst.d/${HOOK_NAME}"

KVER="${1:-}"
case "$KVER" in
	*-"${VARIANT}") ;;
	*) exit 0 ;;
esac

case "${DEB_MAINT_PARAMS:-configure}" in
	*configure*|"" ) ;;
	* ) exit 0 ;;
esac

FW="/boot/firmware"
[ -d "$FW" ] || exit 0
if ! ischroot 2>/dev/null && [ -x /usr/bin/systemd-detect-virt ] && ! systemd-detect-virt -q; then
	mountpoint -q "$FW" || exit 0
fi

[ -f "/boot/vmlinuz-${KVER}" ] || exit 0

# Determine target slot with version guard (never downgrade an existing newer slot!)
SLOT="${SLOT_BASE}"
ACTIVE_KVER="$(uname -r 2>/dev/null || true)"
PRIMARY_KVER="$(cat "${FW}/${SLOT_BASE}/.kver" 2>/dev/null || true)"
NEXT_KVER="$(cat "${FW}/${SLOT_BASE}-next/.kver" 2>/dev/null || true)"
CFG_USES_CUSTOM=0
if grep -Eq "^[[:space:]]*os_prefix[[:space:]]*=[[:space:]]*${SLOT_BASE}(-next)?/?([[:space:]]*(#.*)?)?$" "${FW}/config.txt" 2>/dev/null; then
	CFG_USES_CUSTOM=1
fi

if [ "${LMDE_FORCE_SLOT:-}" = "${SLOT_BASE}" ] || [ "${LMDE_FORCE_SLOT:-}" = "${SLOT_BASE}-next" ]; then
	SLOT="${LMDE_FORCE_SLOT}"
elif [ "$CFG_USES_CUSTOM" -eq 1 ]; then
	if [ "$KVER" = "$PRIMARY_KVER" ]; then
		SLOT="${SLOT_BASE}"
	elif [ -n "$PRIMARY_KVER" ] && dpkg --compare-versions "$KVER" lt "$PRIMARY_KVER" 2>/dev/null; then
		# Older kernel reconfigured (e.g. initramfs refresh) -> never stage as A/B update
		exit 0
	elif [ -n "$NEXT_KVER" ] && [ "$KVER" != "$NEXT_KVER" ] && dpkg --compare-versions "$KVER" lt "$NEXT_KVER" 2>/dev/null; then
		exit 0
	elif [ -n "$PRIMARY_KVER" ] || [ -f "${FW}/${SLOT_BASE}/kernel_2712.img" ]; then
		SLOT="${SLOT_BASE}-next"
	fi
else
	if [ -n "$PRIMARY_KVER" ] && [ "$KVER" != "$PRIMARY_KVER" ] && dpkg --compare-versions "$KVER" lt "$PRIMARY_KVER" 2>/dev/null; then
		exit 0
	fi
fi

DST="${FW}/${SLOT}"
# Check free space on FAT32 before staging a new slot (need >= 80 MiB headroom)
if [ ! -f "${DST}/kernel_2712.img" ]; then
	AVAIL_KB="$(df -Pk "$FW" | awk 'NR==2 {print $4}')"
	if [ "${AVAIL_KB:-0}" -lt 81920 ]; then
		echo "${VARIANT}-kernel: WARNING insufficient free space on ${FW} (${AVAIL_KB} KiB < 80 MiB), skipping staging." >&2
		exit 0
	fi
fi

mkdir -p "${DST}/overlays"
cleanup_tmps() {
	rm -f "${DST}"/*.tmp "${DST}/overlays"/*.tmp 2>/dev/null || true
}
trap cleanup_tmps EXIT

atomic_copy() {
	src="$1"
	dst="$2"
	[ -f "$src" ] || return 0
	if [ -f "$dst" ] && cmp -s "$src" "$dst"; then
		return 0
	fi
	cp -f "$src" "${dst}.tmp"
	sync -f "${dst}.tmp" 2>/dev/null || sync
	mv -f "${dst}.tmp" "$dst"
}

atomic_copy "/boot/vmlinuz-${KVER}" "${DST}/kernel_2712.img"
if [ -f "/boot/initrd.img-${KVER}" ]; then
	atomic_copy "/boot/initrd.img-${KVER}" "${DST}/initramfs_2712"
fi

DTB_DIR="/usr/lib/linux-image-${KVER}/broadcom"
OVL_DIR="/usr/lib/linux-image-${KVER}/overlays"
if [ -d "$DTB_DIR" ]; then
	for dtb in "${DTB_DIR}"/bcm2712*.dtb; do
		[ -f "$dtb" ] && atomic_copy "$dtb" "${DST}/$(basename "$dtb")"
	done
fi
if [ -d "$OVL_DIR" ]; then
	# Copy *.dtbo AND *.dtb (CRITICAL: overlay_map.dtb & hat_map.dtb!) AND README
	for ovl in "${OVL_DIR}"/*.dtbo "${OVL_DIR}"/*.dtb "${OVL_DIR}/README"; do
		[ -f "$ovl" ] && atomic_copy "$ovl" "${DST}/overlays/$(basename "$ovl")"
	done
fi
# Preserve custom third-party / vendor overlays (e.g. Argon ONE UP display/lid/battery,
# CM5 carrier boards, Waveshare/HAT overlays) installed in /boot/firmware/overlays/!
if [ -d "${FW}/overlays" ]; then
	for custom_ovl in "${FW}/overlays"/*.dtbo; do
		[ -f "$custom_ovl" ] || continue
		ovl_base="$(basename "$custom_ovl")"
		if [ ! -f "${OVL_DIR}/${ovl_base}" ]; then
			atomic_copy "$custom_ovl" "${DST}/overlays/${ovl_base}"
		fi
	done
fi

# Mirror master cmdline.txt into the os_prefix slot (FAT32 has no symlinks).
if [ -f "${FW}/cmdline.txt" ]; then
	MASTER_CMD="$(tr -d '\r\n' < "${FW}/cmdline.txt")"
	KPTI_OFF="1"
	AUDIT_OFF="1"
	if [ -r /etc/lmde-pi5-kernel.conf ]; then
		# shellcheck disable=SC1091
		. /etc/lmde-pi5-kernel.conf
	fi
	SLOT_CMD="$MASTER_CMD"
	if [ "${KPTI_OFF:-1}" = "1" ]; then
		case " $SLOT_CMD " in
			*" kpti="*|*" nokaslr "*) ;;
			*) SLOT_CMD="${SLOT_CMD} kpti=off" ;;
		esac
	fi
	if [ "${AUDIT_OFF:-1}" = "1" ]; then
		case " $SLOT_CMD " in
			*" audit="*) ;;
			*) SLOT_CMD="${SLOT_CMD} audit=0" ;;
		esac
	fi
	# Universal ARM64-16K THP boot policy: preserves numa=fake=8 16K SDRAM interleaving,
	# keeps V3D GPU superpages active, disables 32MB PMD THP (reclaims ~395 MB min_free_kbytes!)
	case " $SLOT_CMD " in
		*" thp_anon="*) ;;
		*) SLOT_CMD="${SLOT_CMD} thp_anon=64K,2M:madvise;32M:never" ;;
	esac
	case " $SLOT_CMD " in
		*" thp_shmem="*) ;;
		*) SLOT_CMD="${SLOT_CMD} thp_shmem=64K,2M:within_size" ;;
	esac
	printf '%s\n' "$SLOT_CMD" > "${DST}/cmdline.txt.tmp"
	sync -f "${DST}/cmdline.txt.tmp" 2>/dev/null || sync
	mv -f "${DST}/cmdline.txt.tmp" "${DST}/cmdline.txt"
fi

printf '%s\n' "$KVER" > "${DST}/.kver.tmp"
sync -f "${DST}/.kver.tmp" 2>/dev/null || sync
mv -f "${DST}/.kver.tmp" "${DST}/.kver"
sync -f "$FW" 2>/dev/null || sync

echo "${VARIANT}-kernel: staged ${KVER} into ${DST}/ (stock /boot/firmware/kernel_2712.img untouched)." >&2
echo "${VARIANT}-kernel: run 'sudo ${CTL_NAME} tryboot' to safely test-boot with auto-rollback." >&2
EOF
chmod 0755 "${IMG_META_DIR}/etc/kernel/postinst.d/${HOOK_NAME}"

# 3b. Initramfs post-update hook (keeps slot initramfs_2712 fresh after update-initramfs -u!)
ln -s "/etc/kernel/postinst.d/${HOOK_NAME}" "${IMG_META_DIR}/etc/initramfs/post-update.d/${HOOK_NAME}"

# 3c. Postrm hook (prevents booting a module-less deleted kernel -> auto-restage or revert to stock!)
cat << EOF_HDR > "${IMG_META_DIR}/etc/kernel/postrm.d/${HOOK_NAME}"
#!/bin/sh
# Clean up /boot/firmware/${SLOT_BASE}* when a ${VARIANT} kernel is removed/purged,
# preventing a module-less boot brick by restaging another installed kernel or reverting.
set -eu
VARIANT="${VARIANT}"
SLOT_BASE="${SLOT_BASE}"
HOOK_NAME="${HOOK_NAME}"
CTL_NAME="${CTL_NAME}"
EOF_HDR
cat << 'EOF' >> "${IMG_META_DIR}/etc/kernel/postrm.d/${HOOK_NAME}"

KVER="${1:-}"
case "$KVER" in
	*-"${VARIANT}") ;;
	*) exit 0 ;;
esac

FW="/boot/firmware"
[ -d "$FW" ] || exit 0
if ! ischroot 2>/dev/null && [ -x /usr/bin/systemd-detect-virt ] && ! systemd-detect-virt -q; then
	mountpoint -q "$FW" || exit 0
fi

# Never tear down a still-installed image (e.g. during upgrade)
[ ! -f "/boot/vmlinuz-${KVER}" ] || exit 0

if [ "$(cat "${FW}/${SLOT_BASE}-next/.kver" 2>/dev/null || true)" = "$KVER" ]; then
	rm -rf "${FW}/${SLOT_BASE}-next"
fi

if [ "$(cat "${FW}/${SLOT_BASE}/.kver" 2>/dev/null || true)" = "$KVER" ]; then
	# Find newest remaining installed *-${VARIANT} kernel
	NEXT_AVAIL="$(ls -1 /boot/vmlinuz-*-"${VARIANT}" 2>/dev/null | sed 's|^/boot/vmlinuz-||' | sort -V | tail -n 1 || true)"
	if [ -n "$NEXT_AVAIL" ] && [ -x "/etc/kernel/postinst.d/${HOOK_NAME}" ]; then
		LMDE_FORCE_SLOT="${SLOT_BASE}" "/etc/kernel/postinst.d/${HOOK_NAME}" "$NEXT_AVAIL" "/boot/vmlinuz-${NEXT_AVAIL}" || true
		if [ "$(cat "${FW}/${SLOT_BASE}-next/.kver" 2>/dev/null || true)" = "$NEXT_AVAIL" ]; then
			rm -rf "${FW}/${SLOT_BASE}-next"
		fi
	else
		if [ -x "/usr/sbin/${CTL_NAME}" ]; then
			"/usr/sbin/${CTL_NAME}" revert || true
		fi
		rm -rf "${FW}/${SLOT_BASE}" "${FW}/${SLOT_BASE}-next"
	fi
fi
sync -f "$FW" 2>/dev/null || sync
EOF
chmod 0755 "${IMG_META_DIR}/etc/kernel/postrm.d/${HOOK_NAME}"

# 3d. Safe Zero-Brick CLI: /usr/sbin/${CTL_NAME}
cat << EOF_HDR > "${IMG_META_DIR}/usr/sbin/${CTL_NAME}"
#!/usr/bin/env bash
# Zero-Brick Pi 5 Custom Kernel Manager (os_prefix=${SLOT_BASE}/ + EEPROM tryboot)
set -euo pipefail
SLOT_BASE="${SLOT_BASE}"
CTL_NAME="${CTL_NAME}"
EOF_HDR
cat << 'EOF' >> "${IMG_META_DIR}/usr/sbin/${CTL_NAME}"

FW="/boot/firmware"
CFG="${FW}/config.txt"
TRYBOOT="${FW}/tryboot.txt"
CONF="/etc/lmde-pi5-kernel.conf"
TRYBOOT_HANDLED="/run/lmde-pi-tryboot-handled"
BLOCK_BEGIN="# --- BEGIN LMDE-PI5-KERNEL (managed) ---"
BLOCK_END="# --- END LMDE-PI5-KERNEL ---"

die() { echo "ERROR: $*" >&2; exit 1; }
need_root() { [[ "$(id -u)" -eq 0 ]] || die "Must run as root (use sudo)."; }

active_slot() {
  if grep -Eq "^[[:space:]]*os_prefix[[:space:]]*=[[:space:]]*${SLOT_BASE}-next/?([[:space:]]*(#.*)?)?$" "$CFG" 2>/dev/null; then
    echo "${SLOT_BASE}-next"
  elif grep -Eq "^[[:space:]]*os_prefix[[:space:]]*=[[:space:]]*${SLOT_BASE}/?([[:space:]]*(#.*)?)?$" "$CFG" 2>/dev/null; then
    echo "${SLOT_BASE}"
  else
    local cur
    cur="$(sed -nE 's/^[[:space:]]*os_prefix[[:space:]]*=[[:space:]]*([^/#[:space:]]+).*/\1/p' "$CFG" 2>/dev/null | tail -n 1 || true)"
    echo "${cur:-stock}"
  fi
}

pending_slot() {
  if [[ -f "${FW}/${SLOT_BASE}-next/kernel_2712.img" ]]; then
    echo "${SLOT_BASE}-next"
  elif [[ -f "${FW}/${SLOT_BASE}/kernel_2712.img" ]]; then
    echo "${SLOT_BASE}"
  else
    echo ""
  fi
}

validate_slot() {
  local slot="$1"
  if [[ "$slot" != "${SLOT_BASE}" && "$slot" != "${SLOT_BASE}-next" ]]; then
    die "Invalid slot '${slot}' (allowed: ${SLOT_BASE}, ${SLOT_BASE}-next)"
  fi
  local d="${FW}/${slot}"
  [[ -s "${d}/kernel_2712.img" ]]        || die "Missing ${d}/kernel_2712.img"
  [[ -s "${d}/initramfs_2712" ]]         || die "Missing ${d}/initramfs_2712"
  [[ -s "${d}/cmdline.txt" ]]            || die "Missing ${d}/cmdline.txt"
  [[ -s "${d}/overlays/README" ]]        || die "Missing ${d}/overlays/README (required by Pi 5 firmware)"
  [[ -s "${d}/overlays/overlay_map.dtb" ]] || die "Missing ${d}/overlays/overlay_map.dtb (required for Pi 5 vc4-kms-v3d)"
  ls "${d}"/bcm2712*.dtb >/dev/null 2>&1 || die "Missing bcm2712*.dtb in ${d}"
}

sync_slot_cmdline() {
  local slot="$1"
  local kpti_mode="${2:-default}"
  local add_panic="${3:-0}"
  local d="${FW}/${slot}"
  [[ -f "${FW}/cmdline.txt" ]] || die "Master ${FW}/cmdline.txt missing"

  local KPTI_OFF="1"
  local AUDIT_OFF="1"
  # shellcheck disable=SC1090
  [[ -r "$CONF" ]] && . "$CONF"
  case "$kpti_mode" in
    off) KPTI_OFF="1" ;;
    on)  KPTI_OFF="0" ;;
  esac

  python3 - "${FW}/cmdline.txt" "${d}/cmdline.txt" "$KPTI_OFF" "$AUDIT_OFF" "$add_panic" "$kpti_mode" << 'PY'
import os, sys
src, dst, kpti_off, audit_off, add_panic, kpti_mode = sys.argv[1:7]
tokens = open(src, "r", encoding="utf-8").read().split()
# Strip transient panic=10; only strip kpti=* if explicitly overridden on CLI
out = []
has_kpti = False
has_nokaslr = False
has_audit = False
has_thp_anon = False
has_thp_shmem = False
for t in tokens:
    if t == "panic=10":
        continue
    if t.startswith("kpti="):
        if kpti_mode in ("on", "off"):
            continue
        has_kpti = True
    if t == "nokaslr":
        has_nokaslr = True
    if t.startswith("audit="):
        has_audit = True
    if t.startswith("thp_anon="):
        has_thp_anon = True
    if t.startswith("thp_shmem="):
        has_thp_shmem = True
    out.append(t)

if kpti_off == "1" and not has_kpti and not has_nokaslr:
    out.append("kpti=off")
if audit_off == "1" and not has_audit:
    out.append("audit=0")
if not has_thp_anon:
    out.append("thp_anon=64K,2M:madvise;32M:never")
if not has_thp_shmem:
    out.append("thp_shmem=64K,2M:within_size")
if add_panic == "1":
    out.append("panic=10")

tmp = dst + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    f.write(" ".join(out) + "\n")
    f.flush()
    os.fsync(f.fileno())
os.replace(tmp, dst)
dfd = os.open(os.path.dirname(dst), os.O_RDONLY)
try:
    os.fsync(dfd)
finally:
    os.close(dfd)
PY
}

write_config_with_prefix() {
  local src="$1"
  local dst="$2"
  local prefix="$3" # empty string cleanly removes managed kernel block & os_prefix
  python3 - "$src" "$dst" "$prefix" "$BLOCK_BEGIN" "$BLOCK_END" << 'PY'
import os, re, sys
src, dst, prefix, b_begin, b_end = sys.argv[1:6]
text = open(src, "r", encoding="utf-8").read() if os.path.isfile(src) else ""

cleaned = []
in_block = False
for ln in text.splitlines():
    s = ln.strip()
    if s == b_begin:
        in_block = True
        continue
    if s == b_end:
        in_block = False
        continue
    if in_block:
        continue
    if re.match(r"^\s*os_prefix\s*=", ln):
        continue
    cleaned.append(ln)

while cleaned and cleaned[-1].strip() == "":
    cleaned.pop()

if prefix:
    cleaned.extend([
        "",
        b_begin,
        "[pi5]",
        f"os_prefix={prefix}/",
        "[all]",
        b_end,
    ])

tmp = dst + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    f.write("\n".join(cleaned) + "\n")
    f.flush()
    os.fsync(f.fileno())
os.replace(tmp, dst)
dfd = os.open(os.path.dirname(dst), os.O_RDONLY)
try:
    os.fsync(dfd)
finally:
    os.close(dfd)
PY
}

cmd_status() {
  local running tryboot_val
  running="$(uname -r)"
  if [[ -r /proc/device-tree/chosen/bootloader/tryboot ]]; then
    tryboot_val="$(od --endian=big -An -tu4 /proc/device-tree/chosen/bootloader/tryboot 2>/dev/null | tr -d '[:space:]' || echo 0)"
  else
    tryboot_val="0"
  fi
  echo "Running kernel : ${running} (pagesize=$(getconf PAGESIZE))"
  echo "Tryboot active : ${tryboot_val}"
  echo "Default slot   : $(active_slot)"
  echo "cmdline kpti   : $(grep -oE 'kpti=(on|off)|nokaslr' /proc/cmdline 2>/dev/null || echo 'default (KASLR->KPTI ON)')"
  echo "THP enabled    : $(cat /sys/kernel/mm/transparent_hugepage/enabled 2>/dev/null || echo 'disabled')"
  echo "mTHP 2048kB    : $(cat /sys/kernel/mm/transparent_hugepage/hugepages-2048kB/enabled 2>/dev/null || echo 'n/a')"
  for s in "${SLOT_BASE}" "${SLOT_BASE}-next"; do
    if [[ -f "${FW}/${s}/.kver" ]]; then
      echo "Staged ${s} : $(cat "${FW}/${s}/.kver")"
    fi
  done
}

cmd_tryboot() {
  need_root
  local slot="" kpti_mode="default" no_reboot=0
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --slot)
        [[ $# -ge 2 ]] || die "--slot requires a value (${SLOT_BASE} or ${SLOT_BASE}-next)"
        slot="$2"; shift 2 ;;
      --kpti-off) kpti_mode="off"; shift ;;
      --kpti-on)  kpti_mode="on"; shift ;;
      --no-reboot) no_reboot=1; shift ;;
      *) die "Unknown tryboot flag: $1" ;;
    esac
  done
  [[ -n "$slot" ]] || slot="$(pending_slot)"
  [[ -n "$slot" ]] || die "No staged ${SLOT_BASE} kernel found in ${FW}/${SLOT_BASE}*!"
  validate_slot "$slot"
  # Sync any newly installed third-party overlays (e.g. Argon ONE UP, HATs) into the slot
  if [[ -d "${FW}/overlays" && -d "${FW}/${slot}/overlays" ]]; then
    local kver_slot ovl_src ovl_base
    kver_slot="$(cat "${FW}/${slot}/.kver" 2>/dev/null || true)"
    for ovl_src in "${FW}/overlays"/*.dtbo; do
      [[ -f "$ovl_src" ]] || continue
      ovl_base="$(basename "$ovl_src")"
      if [[ -z "$kver_slot" || ! -f "/usr/lib/linux-image-${kver_slot}/overlays/${ovl_base}" ]]; then
        if [[ ! -f "${FW}/${slot}/overlays/${ovl_base}" ]] || ! cmp -s "$ovl_src" "${FW}/${slot}/overlays/${ovl_base}"; then
          cp -f "$ovl_src" "${FW}/${slot}/overlays/${ovl_base}.tmp"
          mv -f "${FW}/${slot}/overlays/${ovl_base}.tmp" "${FW}/${slot}/overlays/${ovl_base}"
        fi
      fi
    done
  fi
  sync_slot_cmdline "$slot" "$kpti_mode" 1
  write_config_with_prefix "$CFG" "$TRYBOOT" "$slot"
  sync -f "$FW" 2>/dev/null || sync
  echo "Prepared ${TRYBOOT} with os_prefix=${slot}/ (panic=10 rollback enabled)."
  echo "Stock ${CFG} remains untouched as rescue fallback."
  if [[ "$no_reboot" -eq 0 ]]; then
    echo "Rebooting into Pi 5 EEPROM tryboot mode..."
    /usr/sbin/reboot "0 tryboot"
  else
    echo "Dry-run (--no-reboot): run 'sudo /usr/sbin/reboot \"0 tryboot\"' whenever ready."
  fi
}

cmd_commit() {
  need_root
  local kpti_mode="default" force=0 from_tryboot=0
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --kpti-off) kpti_mode="off"; shift ;;
      --kpti-on)  kpti_mode="on"; shift ;;
      --force)    force=1; shift ;;
      --from-tryboot) from_tryboot=1; shift ;;
      *) die "Unknown commit flag: $1" ;;
    esac
  done

  # Persist explicit KPTI choice (or preserve existing /etc/lmde-pi5-kernel.conf)
  if [[ "$kpti_mode" == "off" || "$kpti_mode" == "on" ]]; then
    local AUDIT_OFF="1"
    # shellcheck disable=SC1090
    [[ -r "$CONF" ]] && . "$CONF"
    local new_kpti="1"
    [[ "$kpti_mode" == "on" ]] && new_kpti="0"
    printf 'KPTI_OFF=%s\nAUDIT_OFF=%s\n' "$new_kpti" "${AUDIT_OFF:-1}" > "$CONF"
  fi

  # Promote A/B update slot ONLY if running kernel matches it (or --force).
  # If committing a hardware/settings tryboot (--from-tryboot) whose tryboot.txt stayed on lmde-pi5/,
  # preserve any unbooted lmde-pi5-next kernel update untouched instead of failing!
  local tryboot_targets_next=0
  if [[ "$from_tryboot" -eq 1 && -f "$TRYBOOT" ]] && \
     grep -Eq "^[[:space:]]*os_prefix[[:space:]]*=[[:space:]]*${SLOT_BASE}-next/?([[:space:]]*(#.*)?)?$" "$TRYBOOT" 2>/dev/null; then
    tryboot_targets_next=1
  fi
  if [[ -f "${FW}/${SLOT_BASE}-next/kernel_2712.img" ]]; then
    local next_kver running_kver
    next_kver="$(cat "${FW}/${SLOT_BASE}-next/.kver" 2>/dev/null || true)"
    running_kver="$(uname -r)"
    if [[ "$force" -eq 1 || ( -n "$next_kver" && "$running_kver" == "$next_kver" ) ]]; then
      validate_slot "${SLOT_BASE}-next"
      rm -rf "${FW}/${SLOT_BASE}.old"
      if [[ -d "${FW}/${SLOT_BASE}" ]]; then
        mv "${FW}/${SLOT_BASE}" "${FW}/${SLOT_BASE}.old"
        sync -f "$FW" 2>/dev/null || sync
      fi
      if ! mv "${FW}/${SLOT_BASE}-next" "${FW}/${SLOT_BASE}"; then
        [[ -d "${FW}/${SLOT_BASE}.old" ]] && mv "${FW}/${SLOT_BASE}.old" "${FW}/${SLOT_BASE}" || true
        die "Failed to promote ${SLOT_BASE}-next -> ${SLOT_BASE} (rolled back!)"
      fi
      # Preserve co-existing 4K kernel (kernel8.img + initramfs8 + .kver-4k) across 16K A/B upgrades
      for f4k in kernel8.img initramfs8 .kver-4k; do
        if [[ -f "${FW}/${SLOT_BASE}.old/${f4k}" && ! -f "${FW}/${SLOT_BASE}/${f4k}" ]]; then
          cp -f "${FW}/${SLOT_BASE}.old/${f4k}" "${FW}/${SLOT_BASE}/${f4k}" || true
        fi
      done
      rm -rf "${FW}/${SLOT_BASE}.old"
      sync -f "$FW" 2>/dev/null || sync
    elif [[ "$from_tryboot" -eq 1 && "$tryboot_targets_next" -eq 0 ]]; then
      echo "${SLOT_BASE}-kernel: committing hardware tryboot on ${SLOT_BASE}/; keeping staged ${SLOT_BASE}-next (${next_kver}) pending." >&2
    elif [[ "$kpti_mode" == "default" ]]; then
      die "Staged update ${SLOT_BASE}-next (${next_kver}) is NOT running (running=${running_kver}). Boot it via 'sudo ${CTL_NAME} tryboot' first, or pass --force."
    fi
  fi

  validate_slot "${SLOT_BASE}"
  # Sync any third-party overlays (e.g. Argon ONE UP, HATs) into the committed slot
  if [[ -d "${FW}/overlays" && -d "${FW}/${SLOT_BASE}/overlays" ]]; then
    local kver_slot ovl_src ovl_base
    kver_slot="$(cat "${FW}/${SLOT_BASE}/.kver" 2>/dev/null || true)"
    for ovl_src in "${FW}/overlays"/*.dtbo; do
      [[ -f "$ovl_src" ]] || continue
      ovl_base="$(basename "$ovl_src")"
      if [[ -z "$kver_slot" || ! -f "/usr/lib/linux-image-${kver_slot}/overlays/${ovl_base}" ]]; then
        if [[ ! -f "${FW}/${SLOT_BASE}/overlays/${ovl_base}" ]] || ! cmp -s "$ovl_src" "${FW}/${SLOT_BASE}/overlays/${ovl_base}"; then
          cp -f "$ovl_src" "${FW}/${SLOT_BASE}/overlays/${ovl_base}.tmp"
          mv -f "${FW}/${SLOT_BASE}/overlays/${ovl_base}.tmp" "${FW}/${SLOT_BASE}/overlays/${ovl_base}"
        fi
      fi
    done
  fi
  sync_slot_cmdline "${SLOT_BASE}" "$kpti_mode" 0

  # Save stock backup ONCE (never overwrite stock backup with an already-modified config.txt!)
  if [[ ! -f "${CFG}.bak-lmde-kernel" ]] && [[ "$(active_slot)" == "stock" ]]; then
    cp -f "$CFG" "${CFG}.bak-lmde-kernel"
  fi

  local src_cfg="$CFG"
  if [[ "$from_tryboot" -eq 1 && -f "$TRYBOOT" ]]; then
    src_cfg="$TRYBOOT"
  fi
  write_config_with_prefix "$src_cfg" "$CFG" "${SLOT_BASE}"
  rm -f "$TRYBOOT"
  printf 'committed\n' > "$TRYBOOT_HANDLED" 2>/dev/null || true
  sync -f "$FW" 2>/dev/null || sync
  echo "Committed os_prefix=${SLOT_BASE}/ permanently in ${CFG}."
}

cmd_revert() {
  need_root
  local fallback=""
  if [[ "${SLOT_BASE}" != "lmde-pi5" && -s "${FW}/lmde-pi5/kernel_2712.img" ]]; then
    fallback="lmde-pi5"
  fi
  write_config_with_prefix "$CFG" "$CFG" "$fallback"
  rm -f "$TRYBOOT"
  printf 'reverted\n' > "$TRYBOOT_HANDLED" 2>/dev/null || true
  sync -f "$FW" 2>/dev/null || sync
  if [[ -n "$fallback" ]]; then
    echo "Reverted ${CFG} to stable LMDE Pi 5 kernel (os_prefix=${fallback}/)."
  else
    echo "Reverted ${CFG} to stock Raspberry Pi OS kernel (/boot/firmware/kernel_2712.img)."
  fi
}

case "${1:-status}" in
  status)  shift; cmd_status "$@" ;;
  tryboot) shift; cmd_tryboot "$@" ;;
  commit)  shift; cmd_commit "$@" ;;
  revert)  shift; cmd_revert "$@" ;;
  *)
    cat << 'USAGE'
Usage: lmde-kernel-ctl <status|tryboot|commit|revert> [options]
  status                           Show running kernel, THP/mTHP, KPTI & staged slots
  tryboot [--slot lmde-pi5|lmde-pi5-next] [--kpti-off|--kpti-on] [--no-reboot]
                                   Safe one-shot Pi 5 EEPROM test-boot (auto-reverts on failure)
  commit  [--kpti-off|--kpti-on] [--force]
                                   Make os_prefix=lmde-pi5/ permanent after verified tryboot
  revert                           Switch /boot/firmware/config.txt back to stock RPi OS kernel
USAGE
    exit 2
    ;;
esac
EOF
chmod 0755 "${IMG_META_DIR}/usr/sbin/${CTL_NAME}"

if [[ "$PAGE_SIZE_KB" == "4" ]]; then
  # Override hooks & CLI for 4K variant: stages directly into /boot/firmware/lmde-pi5/
  # as kernel8.img + initramfs8 (matching Raspberry Pi OS naming!), so a single
  # `kernel=kernel8.img` line in /boot/firmware/config.txt boots our 4K Cortex-A76 kernel.
  cat << 'EOF_4K_POST' > "${IMG_META_DIR}/etc/kernel/postinst.d/${HOOK_NAME}"
#!/bin/sh
# Stage LMDE Pi 5 4K kernel into /boot/firmware/lmde-pi5/kernel8.img + initramfs8
# alongside the 16K kernel_2712.img + initramfs_2712 (standard Raspberry Pi OS naming).
set -eu

KVER="${1:-}"
case "$KVER" in
	*-lmde-pi5-4k) ;;
	*) exit 0 ;;
esac

case "${DEB_MAINT_PARAMS:-configure}" in
	*configure*|"" ) ;;
	* ) exit 0 ;;
esac

FW="/boot/firmware"
[ -d "$FW" ] || exit 0
if ! ischroot 2>/dev/null && [ -x /usr/bin/systemd-detect-virt ] && ! systemd-detect-virt -q; then
	mountpoint -q "$FW" || exit 0
fi

[ -f "/boot/vmlinuz-${KVER}" ] || exit 0

DST="${FW}/lmde-pi5"
mkdir -p "${DST}/overlays"
cleanup_tmps() {
	rm -f "${DST}"/*.tmp "${DST}/overlays"/*.tmp 2>/dev/null || true
}
trap cleanup_tmps EXIT

atomic_copy() {
	src="$1"
	dst="$2"
	[ -f "$src" ] || return 0
	if [ -f "$dst" ] && cmp -s "$src" "$dst"; then
		return 0
	fi
	cp -f "$src" "${dst}.tmp"
	sync -f "${dst}.tmp" 2>/dev/null || sync
	mv -f "${dst}.tmp" "$dst"
}

atomic_copy "/boot/vmlinuz-${KVER}" "${DST}/kernel8.img"
if [ -f "/boot/initrd.img-${KVER}" ]; then
	atomic_copy "/boot/initrd.img-${KVER}" "${DST}/initramfs8"
fi

# Populate DTBs/overlays/cmdline in /boot/firmware/lmde-pi5/ if 16K kernel hasn't staged them yet
DTB_DIR="/usr/lib/linux-image-${KVER}/broadcom"
OVL_DIR="/usr/lib/linux-image-${KVER}/overlays"
if [ -d "$DTB_DIR" ] && ! ls "${DST}"/bcm2712*.dtb >/dev/null 2>&1; then
	for dtb in "${DTB_DIR}"/bcm2712*.dtb; do
		[ -f "$dtb" ] && atomic_copy "$dtb" "${DST}/$(basename "$dtb")"
	done
fi
if [ -d "$OVL_DIR" ] && [ ! -f "${DST}/overlays/overlay_map.dtb" ]; then
	for ovl in "${OVL_DIR}"/*.dtbo "${OVL_DIR}"/*.dtb "${OVL_DIR}/README"; do
		[ -f "$ovl" ] && atomic_copy "$ovl" "${DST}/overlays/$(basename "$ovl")"
	done
	if [ -d "${FW}/overlays" ]; then
		for custom_ovl in "${FW}/overlays"/*.dtbo; do
			[ -f "$custom_ovl" ] || continue
			ovl_base="$(basename "$custom_ovl")"
			[ -f "${OVL_DIR}/${ovl_base}" ] || atomic_copy "$custom_ovl" "${DST}/overlays/${ovl_base}"
		done
	fi
fi
if [ ! -f "${DST}/cmdline.txt" ] && [ -f "${FW}/cmdline.txt" ]; then
	SLOT_CMD="$(tr -d '\r\n' < "${FW}/cmdline.txt")"
	case " $SLOT_CMD " in *" kpti="*|*" nokaslr "*) ;; *) SLOT_CMD="${SLOT_CMD} kpti=off" ;; esac
	case " $SLOT_CMD " in *" audit="*) ;; *) SLOT_CMD="${SLOT_CMD} audit=0" ;; esac
	case " $SLOT_CMD " in *" thp_anon="*) ;; *) SLOT_CMD="${SLOT_CMD} thp_anon=64K,2M:madvise" ;; esac
	case " $SLOT_CMD " in *" thp_shmem="*) ;; *) SLOT_CMD="${SLOT_CMD} thp_shmem=64K,2M:within_size" ;; esac
	printf '%s\n' "$SLOT_CMD" > "${DST}/cmdline.txt.tmp"
	sync -f "${DST}/cmdline.txt.tmp" 2>/dev/null || sync
	mv -f "${DST}/cmdline.txt.tmp" "${DST}/cmdline.txt"
fi

printf '%s\n' "$KVER" > "${DST}/.kver-4k.tmp"
sync -f "${DST}/.kver-4k.tmp" 2>/dev/null || sync
mv -f "${DST}/.kver-4k.tmp" "${DST}/.kver-4k"
sync -f "$FW" 2>/dev/null || sync

echo "lmde-pi5-4k-kernel: staged ${KVER} into ${DST}/kernel8.img (+ initramfs8)." >&2
echo "lmde-pi5-4k-kernel: add 'kernel=kernel8.img' in ${FW}/config.txt or run 'sudo lmde-kernel-4k-ctl tryboot'." >&2
EOF_4K_POST
  chmod 0755 "${IMG_META_DIR}/etc/kernel/postinst.d/${HOOK_NAME}"

  cat << 'EOF_4K_POSTRM' > "${IMG_META_DIR}/etc/kernel/postrm.d/${HOOK_NAME}"
#!/bin/sh
# Clean up /boot/firmware/lmde-pi5/kernel8.img when the 4K kernel is removed/purged.
set -eu

KVER="${1:-}"
case "$KVER" in
	*-lmde-pi5-4k) ;;
	*) exit 0 ;;
esac

FW="/boot/firmware"
[ -d "$FW" ] || exit 0
if ! ischroot 2>/dev/null && [ -x /usr/bin/systemd-detect-virt ] && ! systemd-detect-virt -q; then
	mountpoint -q "$FW" || exit 0
fi

[ ! -f "/boot/vmlinuz-${KVER}" ] || exit 0

if [ "$(cat "${FW}/lmde-pi5/.kver-4k" 2>/dev/null || true)" = "$KVER" ]; then
	NEXT_AVAIL="$(ls -1 /boot/vmlinuz-*-lmde-pi5-4k 2>/dev/null | sed 's|^/boot/vmlinuz-||' | sort -V | tail -n 1 || true)"
	if [ -n "$NEXT_AVAIL" ] && [ -x /etc/kernel/postinst.d/zz-lmde-pi5-4k-kernel ]; then
		/etc/kernel/postinst.d/zz-lmde-pi5-4k-kernel "$NEXT_AVAIL" "/boot/vmlinuz-${NEXT_AVAIL}" || true
	else
		if [ -x /usr/sbin/lmde-kernel-4k-ctl ]; then
			/usr/sbin/lmde-kernel-4k-ctl revert || true
		fi
		rm -f "${FW}/lmde-pi5/kernel8.img" "${FW}/lmde-pi5/initramfs8" "${FW}/lmde-pi5/.kver-4k"
	fi
fi
sync -f "$FW" 2>/dev/null || sync
EOF_4K_POSTRM
  chmod 0755 "${IMG_META_DIR}/etc/kernel/postrm.d/${HOOK_NAME}"

  cat << 'EOF_4K_CTL' > "${IMG_META_DIR}/usr/sbin/${CTL_NAME}"
#!/usr/bin/env bash
# Zero-Brick Pi 5 4K Kernel Manager (kernel=kernel8.img inside os_prefix=lmde-pi5/)
set -euo pipefail

FW="/boot/firmware"
CFG="${FW}/config.txt"
TRYBOOT="${FW}/tryboot.txt"
DST="${FW}/lmde-pi5"
BLOCK_BEGIN="# --- BEGIN LMDE-PI5-4K (managed) ---"
BLOCK_END="# --- END LMDE-PI5-4K ---"

die() { echo "ERROR: $*" >&2; exit 1; }
need_root() { [[ "$(id -u)" -eq 0 ]] || die "Must run as root (use sudo)."; }

validate_4k() {
  [[ -s "${DST}/kernel8.img" ]]            || die "Missing ${DST}/kernel8.img"
  [[ -s "${DST}/initramfs8" ]]             || die "Missing ${DST}/initramfs8"
  [[ -s "${DST}/cmdline.txt" ]]            || die "Missing ${DST}/cmdline.txt"
  [[ -s "${DST}/overlays/README" ]]        || die "Missing ${DST}/overlays/README"
  [[ -s "${DST}/overlays/overlay_map.dtb" ]] || die "Missing ${DST}/overlays/overlay_map.dtb"
  ls "${DST}"/bcm2712*.dtb >/dev/null 2>&1 || die "Missing bcm2712*.dtb in ${DST}"
}

write_4k_config() {
  local src="$1" dst="$2" enable="$3"
  python3 - "$src" "$dst" "$enable" "$BLOCK_BEGIN" "$BLOCK_END" << 'PY'
import os, re, sys
src, dst, enable, b_begin, b_end = sys.argv[1:6]
text = open(src, "r", encoding="utf-8").read() if os.path.isfile(src) else ""

cleaned = []
in_block = False
has_prefix = False
for ln in text.splitlines():
    s = ln.strip()
    if s == b_begin:
        in_block = True
        continue
    if s == b_end:
        in_block = False
        continue
    if in_block:
        continue
    if re.match(r"^\s*os_prefix\s*=\s*lmde-pi5/?", ln):
        has_prefix = True
    cleaned.append(ln)

while cleaned and cleaned[-1].strip() == "":
    cleaned.pop()

if enable == "1":
    block = ["", b_begin, "[pi5]"]
    if not has_prefix:
        block.append("os_prefix=lmde-pi5/")
    block.extend(["kernel=kernel8.img", "[all]", b_end])
    cleaned.extend(block)

tmp = dst + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    f.write("\n".join(cleaned) + "\n")
    f.flush()
    os.fsync(f.fileno())
os.replace(tmp, dst)
PY
}

cmd_status() {
  echo "Running kernel : $(uname -r) (pagesize=$(getconf PAGESIZE))"
  echo "Staged 4K      : $(cat "${DST}/.kver-4k" 2>/dev/null || echo 'none')"
  echo "kernel8.img    : $([[ -s "${DST}/kernel8.img" ]] && echo "${DST}/kernel8.img" || echo 'missing')"
  if grep -Eq '^[[:space:]]*kernel[[:space:]]*=[[:space:]]*kernel8\.img' "$CFG" 2>/dev/null; then
    echo "Default mode   : 4K (kernel=kernel8.img)"
  else
    echo "Default mode   : 16K (kernel_2712.img)"
  fi
}

cmd_tryboot() {
  need_root
  local no_reboot=0
  [[ "${1:-}" == "--no-reboot" ]] && no_reboot=1
  validate_4k
  write_4k_config "$CFG" "$TRYBOOT" "1"
  sync -f "$FW" 2>/dev/null || sync
  echo "Prepared ${TRYBOOT} with kernel=kernel8.img (os_prefix=lmde-pi5/)."
  if [[ "$no_reboot" -eq 0 ]]; then
    echo "Rebooting into Pi 5 EEPROM tryboot mode..."
    /usr/sbin/reboot "0 tryboot"
  else
    echo "Dry-run (--no-reboot): run 'sudo /usr/sbin/reboot \"0 tryboot\"' whenever ready."
  fi
}

cmd_commit() {
  need_root
  validate_4k
  write_4k_config "$CFG" "$CFG" "1"
  rm -f "$TRYBOOT"
  sync -f "$FW" 2>/dev/null || sync
  echo "Enabled 4K kernel (kernel=kernel8.img in ${CFG})."
}

cmd_revert() {
  need_root
  write_4k_config "$CFG" "$CFG" "0"
  rm -f "$TRYBOOT"
  sync -f "$FW" 2>/dev/null || sync
  echo "Reverted ${CFG} to default 16K kernel (kernel_2712.img)."
}

case "${1:-status}" in
  status)  shift; cmd_status "$@" ;;
  tryboot) shift; cmd_tryboot "$@" ;;
  commit)  shift; cmd_commit "$@" ;;
  revert)  shift; cmd_revert "$@" ;;
  *)
    echo "Usage: lmde-kernel-4k-ctl <status|tryboot [--no-reboot]|commit|revert>"
    exit 2
    ;;
esac
EOF_4K_CTL
  chmod 0755 "${IMG_META_DIR}/usr/sbin/${CTL_NAME}"
fi

# 3e. Declarative systemd-tmpfiles drop-in for THP defrag & khugepaged tuning
#     (Per-size mTHP & 32M:never are set natively at boot via slot cmdline thp_anon=/thp_shmem=;
#     'w-' is a clean no-op on stock kernels where /sys/kernel/mm/transparent_hugepage does not exist.)
cat << 'EOF' > "${IMG_META_DIR}/usr/lib/tmpfiles.d/${THP_CONF}"
# LMDE Pi 5 Kernel THP defrag & zero-bloat khugepaged tuning (no-op on stock non-THP kernels)
w- /sys/kernel/mm/transparent_hugepage/defrag - - - - defer+madvise
w- /sys/kernel/mm/transparent_hugepage/khugepaged/max_ptes_none - - - - 0
w- /sys/kernel/mm/transparent_hugepage/khugepaged/scan_sleep_millisecs - - - - 10000
EOF
if [[ "$PAGE_SIZE_KB" == "4" ]]; then
  echo "w- /sys/kernel/mm/transparent_hugepage/hugepages-64kB/enabled - - - - madvise" >> "${IMG_META_DIR}/usr/lib/tmpfiles.d/${THP_CONF}"
fi
chmod 0644 "${IMG_META_DIR}/usr/lib/tmpfiles.d/${THP_CONF}"

# 3f. Writeback-Throttling udev drop-in (91 > 90 -> runs strictly AFTER scheduler choice!
#     Zero effect & zero warnings on stock kernels via TEST=="queue/wbt_lat_usec".)
cat << 'EOF' > "${IMG_META_DIR}/etc/udev/rules.d/${UDEV_CONF}"
# LMDE Pi 5 Kernel BLK_WBT latency targets (runs after 90-lmde-runtime.rules scheduler setup)
# Leave rotational HDDs (bfq) untouched because BFQ disables WBT intentionally.
ACTION=="add|change", SUBSYSTEM=="block", ENV{DEVTYPE}=="disk", KERNEL=="nvme[0-9]*n[0-9]*", TEST=="queue/wbt_lat_usec", ATTR{queue/wbt_lat_usec}="2000"
ACTION=="add|change", SUBSYSTEM=="block", ENV{DEVTYPE}=="disk", KERNEL=="mmcblk[0-9]*", TEST=="queue/wbt_lat_usec", ATTR{queue/wbt_lat_usec}="15000"
ACTION=="add|change", SUBSYSTEM=="block", ENV{DEVTYPE}=="disk", KERNEL=="sd[a-z]*", ATTR{queue/rotational}=="0", TEST=="queue/wbt_lat_usec", ATTR{queue/wbt_lat_usec}="5000"
EOF
chmod 0644 "${IMG_META_DIR}/etc/udev/rules.d/${UDEV_CONF}"

# 3g. Gentle compaction proactiveness for numa=fake=8 + mTHP
cat << 'EOF' > "${IMG_META_DIR}/etc/sysctl.d/${SYSCTL_CONF}"
# Lower background compaction CPU churn on numa=fake=8 with 2048kB contpte mTHP
vm.compaction_proactiveness = 10
EOF
chmod 0644 "${IMG_META_DIR}/etc/sysctl.d/${SYSCTL_CONF}"

# Metapackage postinst: cleans up legacy mthp service if upgrading, applies tmpfiles drop-in,
# and ensures the pinned kernel is staged even if linux-image-<kver> was configured first!
cat << EOF > "${IMG_META_DIR}/DEBIAN/postinst"
#!/bin/sh
set -e
if [ "\$1" != "configure" ]; then
    exit 0
fi
if ! ischroot 2>/dev/null; then
    rm -f /etc/systemd/system/multi-user.target.wants/lmde-pi5-mthp.service 2>/dev/null || true
    if command -v systemctl >/dev/null 2>&1; then
        systemctl daemon-reload 2>/dev/null || true
    fi
    if command -v systemd-tmpfiles >/dev/null 2>&1; then
        systemd-tmpfiles --create /usr/lib/tmpfiles.d/${THP_CONF} 2>/dev/null || true
    fi
fi
if [ -f "/boot/vmlinuz-${KVER}" ] && [ -x /etc/kernel/postinst.d/${HOOK_NAME} ]; then
    /etc/kernel/postinst.d/${HOOK_NAME} "${KVER}" "/boot/vmlinuz-${KVER}" || true
fi
exit 0
EOF
chmod 0755 "${IMG_META_DIR}/DEBIAN/postinst"

cat << EOF > "${IMG_META_DIR}/DEBIAN/control"
Package: ${IMG_META}
Source: linux-${VARIANT}
Version: ${DEB_VER}
Architecture: arm64
Maintainer: LMDE ARM64 Project <noreply@gamingtux.github.io>
Depends: ${IMG_PKG} (= ${DEB_VER}), python3
Section: kernel
Priority: optional
Homepage: https://github.com/GamingTux/lmde-arm64
Description: Universal Max-Performance Linux kernel for Raspberry Pi 5 (metapackage & boot tools)
 Tracks the latest co-existing LMDE Pi 5 optimized kernel image (${IMG_PKG}) and
 ships the isolated os_prefix=${SLOT_BASE}/ staging hooks, zero-brick ${CTL_NAME}
 tryboot CLI, and native boot-time THP/WBT tuning.
EOF

cat << EOF > "${HDR_META_DIR}/DEBIAN/control"
Package: ${HDR_META}
Source: linux-${VARIANT}
Version: ${DEB_VER}
Architecture: arm64
Maintainer: LMDE ARM64 Project <noreply@gamingtux.github.io>
Depends: ${HDR_PKG} (= ${DEB_VER})
Section: kernel
Priority: optional
Homepage: https://github.com/GamingTux/lmde-arm64
Description: Header files for Universal Max-Performance Raspberry Pi 5 kernel (metapackage)
 Tracks the latest LMDE Pi 5 optimized kernel headers (${HDR_PKG}).
EOF

# ==============================================================================
# 4. Build all 4 .debs with maximum XZ compression & generate SHA256SUMS.txt
# ==============================================================================
mkdir -p "$OUT_DIR"
DPKG_OPTS=(-Zxz -z9 -Sextreme --uniform-compression --threads-max="${THREADS}" --root-owner-group)

for pkg_pair in \
  "${IMG_DIR}:${IMG_PKG}_${DEB_VER}_arm64.deb" \
  "${HDR_DIR}:${HDR_PKG}_${DEB_VER}_arm64.deb" \
  "${IMG_META_DIR}:${IMG_META}_${DEB_VER}_arm64.deb" \
  "${HDR_META_DIR}:${HDR_META}_${DEB_VER}_arm64.deb"; do
  src_stage="${pkg_pair%%:*}"
  out_name="${pkg_pair#*:}"
  echo "Building ${out_name} (xz -9e, threads=${THREADS})..."
  dpkg-deb "${DPKG_OPTS[@]}" --build "$src_stage" "${OUT_DIR}/${out_name}"
done

(
  cd "$OUT_DIR"
  sha256sum ./*.deb > SHA256SUMS.txt
)
