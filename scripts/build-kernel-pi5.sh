#!/usr/bin/env bash
# ==============================================================================
# LMDE 7 ARM64 (Raspberry Pi 5 / CM5 / Pi 500 — BCM2712 Cortex-A76, 16KB pages)
# Universal Max-Performance Kernel Builder (runs inside debian:trixie)
#
# Hybrid Zero-Drift Strategy:
#   1. Pulls the exact Raspberry Pi OS Trixie Linux source package (`apt-get source linux`)
#      plus the matching stock `linux-image-*-rpi-2712` .deb to extract its verbatim
#      `/boot/config-*` and full DTB/Overlay/Module manifest.
#   2. Patches `arch/arm64/Makefile` so `-mcpu=cortex-a76` sits strictly BEFORE
#      `$(CC_FLAGS_NO_FPU)` (`-mgeneral-regs-only`), giving full A76 scheduling &
#      ARMv8.2-A integer ISA (and vDSO inheritance) while preserving FP/NEON isolation.
#   3. Applies `scripts/kernel-pi5.fragment` with Debian Trixie native `LLVM=-19`
#      (`clang-19` + `lld-19` + `llvm-19`) and `CONFIG_LTO_CLANG_THIN=y` — guaranteeing
#      zero-friction DKMS compatibility on every LMDE 7 Pi 5 without third-party repos.
#   4. Runs a strict pre-build Kconfig invariant check BEFORE spending 40 min compiling.
#   5. Packages 4 co-existing .deb packages via `scripts/package-kernel-pi5.sh` and
#      runs a live DKMS & OOT module smoke test against the freshly built packages.
# ==============================================================================
set -euo pipefail

export DEBIAN_FRONTEND=noninteractive
export LC_ALL=C.UTF-8
export LANG=C.UTF-8
export TZ=UTC

WORK_DIR="/work"
SRC_PARENT="${WORK_DIR}/src"
BUILD_DIR="${WORK_DIR}/build"
OUT_DIR="${WORK_DIR}/out"
STOCK_DIR="${WORK_DIR}/stock"
REPO_DIR="/repo"

LLVM_MAJOR="${LLVM_MAJOR:-19}"
LLVM_SUFFIX="-${LLVM_MAJOR}"
JOBS="${KERNEL_BUILD_JOBS:-$(nproc)}"
PINNED_SRC_VER="${PINNED_SRC_VER:-}"
PKG_REV_SUFFIX="${PKG_REV_SUFFIX:-+lmde1}"
PAGE_SIZE_KB="${PAGE_SIZE_KB:-16}"
GIT_BRANCH="${GIT_BRANCH:-}"
GIT_REPO="${GIT_REPO:-https://github.com/raspberrypi/linux.git}"
RUN_DKMS_SMOKE="${RUN_DKMS_SMOKE:-1}"

if [[ "$PAGE_SIZE_KB" != "16" && "$PAGE_SIZE_KB" != "4" ]]; then
  echo "ERROR: PAGE_SIZE_KB must be 16 or 4 (got '${PAGE_SIZE_KB}')" >&2
  exit 2
fi

if [[ -n "$GIT_BRANCH" ]]; then
  VARIANT="lmde-pi5-exp"
  [[ "$PAGE_SIZE_KB" == "4" ]] && VARIANT="lmde-pi5-exp-4k"
  SLOT_BASE="lmde-pi5-exp"
elif [[ "$PAGE_SIZE_KB" == "4" ]]; then
  VARIANT="lmde-pi5-4k"
  SLOT_BASE="lmde-pi5"
else
  VARIANT="lmde-pi5"
  SLOT_BASE="lmde-pi5"
fi

mkdir -p "$SRC_PARENT" "$BUILD_DIR" "$OUT_DIR" "$STOCK_DIR"

log() {
  echo "[$(date -u +%H:%M:%S)] [kernel-pi5] $*"
}

log "=== 1. Configuring Debian Trixie + Raspberry Pi OS APT sources ==="
rm -f /etc/apt/sources.list.d/debian.sources /etc/apt/sources.list
cat << 'EOF' > /etc/apt/sources.list.d/lmde-kernel.list
deb [trusted=yes] http://archive.raspberrypi.com/debian trixie main
deb-src [trusted=yes] http://archive.raspberrypi.com/debian trixie main
deb http://deb.debian.org/debian trixie main contrib non-free non-free-firmware
deb http://deb.debian.org/debian-security trixie-security main contrib non-free non-free-firmware
deb http://deb.debian.org/debian trixie-updates main contrib non-free non-free-firmware
EOF

cat << 'EOF' > /etc/apt/preferences.d/rpi-kernel.pref
Package: linux linux-*
Pin: origin "archive.raspberrypi.com"
Pin-Priority: 990
EOF

apt-get update
apt-get install -y --no-install-recommends \
  "clang-${LLVM_MAJOR}" "lld-${LLVM_MAJOR}" "llvm-${LLVM_MAJOR}" \
  build-essential dpkg-dev devscripts fakeroot \
  bc bison flex libssl-dev libelf-dev kmod cpio rsync \
  zstd xz-utils lz4 gzip tar python3 binutils ca-certificates curl git

log "Toolchain: $(clang-${LLVM_MAJOR} --version | head -n 1) | $(ld.lld-${LLVM_MAJOR} --version | head -n 1)"

log "=== 2. Resolving exact Raspberry Pi OS linux source & stock rpi-2712 package ==="
# Clean stale artifacts if /work is reused across kernel updates
rm -rf "${STOCK_DIR:?}"/* "${SRC_PARENT:?}"/*

if [[ -n "$PINNED_SRC_VER" ]]; then
  # Match optional epoch cleanly against apt-cache showsrc linux
  TARGET_SRC_VER="$(apt-cache showsrc linux | awk -v want="$PINNED_SRC_VER" '
    /^Version:/ {
      v=$2; stripped=v; sub(/^[0-9]+:/, "", stripped)
      if (v == want || stripped == want) { print v; exit }
    }')"
  if [[ -z "$TARGET_SRC_VER" ]]; then
    echo "ERROR: Pinned linux source version '${PINNED_SRC_VER}' not found in archive.raspberrypi.com!" >&2
    exit 1
  fi
  CLEAN_PIN="${TARGET_SRC_VER#*:}"
  UPSTREAM_BASE="${CLEAN_PIN%%-*}"
  STOCK_META_DEP="linux-image-${UPSTREAM_BASE}+rpt-rpi-2712"
else
  STOCK_META_DEP="$(apt-cache depends linux-image-rpi-2712 | awk '/Depends: linux-image-[0-9]/{print $2; exit}')"
  if [[ -z "$STOCK_META_DEP" ]]; then
    echo "ERROR: Could not resolve linux-image-rpi-2712 target package!" >&2
    exit 1
  fi
  TARGET_SRC_VER="$(apt-cache policy "$STOCK_META_DEP" | awk '/Candidate:/{print $2; exit}')"
fi

if [[ -z "$TARGET_SRC_VER" || "$TARGET_SRC_VER" == "(none)" ]]; then
  echo "ERROR: Could not resolve target linux source version for ${STOCK_META_DEP}!" >&2
  exit 1
fi
log "Resolved stock image=${STOCK_META_DEP} | target source version=${TARGET_SRC_VER}"

# Download EXACT matching stock .deb (no silent version-mismatch fallback!)
(
  cd "$STOCK_DIR"
  apt-get download "${STOCK_META_DEP}=${TARGET_SRC_VER}"
  STOCK_DEB="$(ls -1 "${STOCK_META_DEP}"_*.deb | head -n 1)"
  dpkg-deb -x "$STOCK_DEB" "$STOCK_DIR/root"
)

STOCK_CFG="$(ls -1 "${STOCK_DIR}/root/boot/config-"* | head -n 1)"
if [[ ! -f "$STOCK_CFG" ]]; then
  echo "ERROR: Stock /boot/config-* missing from ${STOCK_META_DEP}=${TARGET_SRC_VER}!" >&2
  exit 1
fi
cp -f "$STOCK_CFG" "${OUT_DIR}/stock.config"
log "Captured stock config: $(basename "$STOCK_CFG") ($(wc -l < "$STOCK_CFG") lines)"

# Export stock DTB/Overlay (including overlay_map.dtb & hat_map.dtb!) & Module manifest
python3 - "$STOCK_DIR/root" "${OUT_DIR}/stock-manifest.json" << 'PY'
import json, os, sys
root, out_path = sys.argv[1], sys.argv[2]
dtbs, overlays, modules = set(), set(), set()
for dirpath, _, files in os.walk(root):
    for fn in files:
        if dirpath.endswith("/broadcom") and fn.startswith("bcm2712") and fn.endswith(".dtb"):
            dtbs.add(fn)
        elif dirpath.endswith("/overlays") and (fn.endswith(".dtbo") or fn.endswith(".dtb") or fn == "README"):
            overlays.add(fn)
        elif ".ko" in fn:
            modules.add(fn.split(".ko")[0])
with open(out_path, "w", encoding="utf-8") as f:
    json.dump({
        "bcm2712_dtbs": sorted(dtbs),
        "overlays": sorted(overlays),
        "module_count": len(modules),
    }, f, indent=2)
print(f"Stock manifest: {len(dtbs)} bcm2712 DTBs, {len(overlays)} overlays/maps/README, {len(modules)} modules")
PY

if [[ -n "$GIT_BRANCH" ]]; then
  log "=== 3. Cloning Raspberry Pi Linux git branch '${GIT_BRANCH}' from ${GIT_REPO} ==="
  SRC_DIR="${SRC_PARENT}/linux-git"
  git clone --depth 1 --branch "$GIT_BRANCH" "$GIT_REPO" "$SRC_DIR"
  K_MAJ="$(awk -F= '/^VERSION[[:space:]]*=/{gsub(/[[:space:]]/, "", $2); print $2; exit}' "${SRC_DIR}/Makefile")"
  K_MIN="$(awk -F= '/^PATCHLEVEL[[:space:]]*=/{gsub(/[[:space:]]/, "", $2); print $2; exit}' "${SRC_DIR}/Makefile")"
  K_SUB="$(awk -F= '/^SUBLEVEL[[:space:]]*=/{gsub(/[[:space:]]/, "", $2); print $2; exit}' "${SRC_DIR}/Makefile")"
  GIT_SHA="$(git -C "$SRC_DIR" rev-parse --short=7 HEAD)"
  rm -rf "${SRC_DIR}/.git"
  : > "${SRC_DIR}/.scmversion"
  TARGET_SRC_VER="${GIT_BRANCH}@${GIT_SHA}"
  CLEAN_UPSTREAM_VER="${K_MAJ}.${K_MIN}.${K_SUB}-1+git${GIT_SHA}"
  log "Git kernel source ready: ${SRC_DIR} (${K_MAJ}.${K_MIN}.${K_SUB}, sha=${GIT_SHA})"
else
  log "=== 3. Fetching Raspberry Pi OS linux source (${TARGET_SRC_VER}) ==="
  (
    cd "$SRC_PARENT"
    apt-get source "linux=${TARGET_SRC_VER}"
  )
  CLEAN_UPSTREAM_VER="${TARGET_SRC_VER#*:}"
  UPSTREAM_MAJ_MIN="${CLEAN_UPSTREAM_VER%%-*}"
  SRC_DIR="${SRC_PARENT}/linux-${UPSTREAM_MAJ_MIN}"
  if [[ ! -f "${SRC_DIR}/Makefile" ]]; then
    SRC_DIR="$(find "$SRC_PARENT" -maxdepth 1 -mindepth 1 -type d -name 'linux-*' | head -n 1)"
  fi
  if [[ -z "$SRC_DIR" || ! -f "${SRC_DIR}/Makefile" ]]; then
    echo "ERROR: Unpacked kernel source directory not found in ${SRC_PARENT}!" >&2
    exit 1
  fi
  K_MAJ="$(awk -F= '/^VERSION[[:space:]]*=/{gsub(/[[:space:]]/, "", $2); print $2; exit}' "${SRC_DIR}/Makefile")"
  log "Kernel source ready: ${SRC_DIR}"
fi

log "=== 4. Patching arch/arm64/Makefile for Cortex-A76 scheduling ==="
# Place -mcpu=cortex-a76 strictly BEFORE $(CC_FLAGS_NO_FPU) (-mgeneral-regs-only).
# - Normal kernel TUs get Cortex-A76 scheduling + ARMv8.2-A integer ISA (LSE/CRC/RCPC)
#   while -mgeneral-regs-only reliably blocks FP/SIMD registers.
# - Crypto/RAID6 TUs strip $(CC_FLAGS_NO_FPU) and automatically inherit A76 + CE/NEON.
# - arch/arm64/kernel/vdso/Makefile automatically inherits KBUILD_CFLAGS (no duplicate patch needed).
python3 - "$SRC_DIR" << 'PY'
import os, re, sys

arm64_mk = os.path.join(sys.argv[1], "arch/arm64/Makefile")
with open(arm64_mk, "r", encoding="utf-8") as f:
    txt = f.read()

if "-mcpu=cortex-a76" not in txt:
    m = re.search(r"^(KBUILD_CFLAGS\s*\+=\s*(?:-mgeneral-regs-only|\$\(CC_FLAGS_NO_FPU\)).*)$", txt, re.M)
    if not m:
        m = re.search(r"^(.*-mgeneral-regs-only.*)$", txt, re.M)
    if not m:
        sys.exit("ERROR: Could not locate -mgeneral-regs-only anchor in arch/arm64/Makefile!")
    anchor = m.group(1)
    inject = "# LMDE Pi 5: Cortex-A76 scheduling & ARMv8.2-A integer ISA strictly BEFORE -mgeneral-regs-only\nKBUILD_CFLAGS\t+= -mcpu=cortex-a76\n"
    txt = txt[:m.start()] + inject + txt[m.start():]
    with open(arm64_mk, "w", encoding="utf-8") as f:
        f.write(txt)
    print(f"Patched {arm64_mk} before: {anchor.strip()}")
else:
    print(f"{arm64_mk} already patched")
PY

log "=== 5. Merging universal Pi 5 Kconfig fragment & running olddefconfig ==="
cp -f "$STOCK_CFG" "${BUILD_DIR}/.config"

# Clear any local signing key paths if present so custom build never fails
sed -i -E \
  -e 's|^CONFIG_SYSTEM_TRUSTED_KEYS=.*|CONFIG_SYSTEM_TRUSTED_KEYS=""|' \
  -e 's|^CONFIG_SYSTEM_REVOCATION_KEYS=.*|CONFIG_SYSTEM_REVOCATION_KEYS=""|' \
  -e 's|^CONFIG_MODULE_SIG_KEY=.*|CONFIG_MODULE_SIG_KEY=""|' \
  "${BUILD_DIR}/.config"

(
  cd "$SRC_DIR"
  FRAGMENTS=("${REPO_DIR}/scripts/kernel-pi5.fragment")
  if [[ "$PAGE_SIZE_KB" == "4" ]]; then
    FRAGMENTS+=("${REPO_DIR}/scripts/kernel-pi5-4k.fragment")
  fi
  ARCH=arm64 LLVM="${LLVM_SUFFIX}" \
    ./scripts/kconfig/merge_config.sh -m -O "$BUILD_DIR" \
    "${BUILD_DIR}/.config" "${FRAGMENTS[@]}"
  if [[ -n "$GIT_BRANCH" ]]; then
    ./scripts/config --file "${BUILD_DIR}/.config" --set-str LOCALVERSION "-${VARIANT}"
  fi
  make -C "$SRC_DIR" O="$BUILD_DIR" ARCH=arm64 LLVM="${LLVM_SUFFIX}" olddefconfig
)

log "=== 6. Pre-Build Kconfig Invariant Gate (fail fast before 40-min compile!) ==="
python3 - "${BUILD_DIR}/.config" "$PAGE_SIZE_KB" "$VARIANT" "${K_MAJ:-6}" << 'PY'
import sys

cfg_path = sys.argv[1]
page_size_kb = sys.argv[2]
variant = sys.argv[3]
k_maj = int(sys.argv[4]) if sys.argv[4].isdigit() else 6
cfg = {}
with open(cfg_path, "r", encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if line.startswith("CONFIG_") and "=" in line:
            k, v = line.split("=", 1)
            cfg[k] = v
        elif line.startswith("# CONFIG_") and line.endswith(" is not set"):
            cfg[line[2:-len(" is not set")]] = "n"

must_eq = {
    "CONFIG_LOCALVERSION": f'"-{variant}"',
    "CONFIG_CC_IS_CLANG": "y",
    "CONFIG_LD_IS_LLD": "y",
    "CONFIG_LTO_CLANG_THIN": "y",
    "CONFIG_ARM64_4K_PAGES" if page_size_kb == "4" else "CONFIG_ARM64_16K_PAGES": "y",
    "CONFIG_ARM64_VA_BITS_48" if page_size_kb == "4" else "CONFIG_ARM64_VA_BITS_47": "y",
    "CONFIG_TRANSPARENT_HUGEPAGE": "y",
    "CONFIG_TRANSPARENT_HUGEPAGE_MADVISE": "y",
    "CONFIG_READ_ONLY_THP_FOR_FS": "y",
    "CONFIG_HUGETLBFS": "y",
    "CONFIG_SHMEM": "y",
    "CONFIG_LRU_GEN": "y",
    "CONFIG_LRU_GEN_ENABLED": "y",
    "CONFIG_PREEMPT_LAZY": "y",
    "CONFIG_PREEMPT_DYNAMIC": "y",
    "CONFIG_HZ_1000": "y",
    "CONFIG_NO_HZ_IDLE": "y",
    "CONFIG_BLK_WBT": "y",
    "CONFIG_BLK_WBT_MQ": "y",
    "CONFIG_BTRFS_FS": "y",
    "CONFIG_ZRAM": "y",
    "CONFIG_ZRAM_BACKEND_ZSTD": "y",
    "CONFIG_ZRAM_DEF_COMP_ZSTD": "y",
    "CONFIG_MODULE_COMPRESS_ZSTD": "y",
    "CONFIG_MODULE_DECOMPRESS": "y",
    "CONFIG_CPU_FREQ_DEFAULT_GOV_SCHEDUTIL": "y",
    "CONFIG_TCP_CONG_BBR": "y",
    "CONFIG_DEFAULT_BBR": "y",
    "CONFIG_DEFAULT_TCP_CONG": '"bbr"',
    "CONFIG_NET_SCH_FQ": "y",
    "CONFIG_DEFAULT_FQ": "y",
    "CONFIG_DEFAULT_NET_SCH": '"fq"',
    "CONFIG_NTSYNC": "y",
    "CONFIG_BPF_JIT_ALWAYS_ON": "y",
    "CONFIG_BPF_SYSCALL": "y",
    "CONFIG_TRACEPOINTS": "y",
    "CONFIG_EVENT_TRACING": "y",
    "CONFIG_KPROBES": "y",
    "CONFIG_BPF_EVENTS": "y",
    "CONFIG_SECURITY_APPARMOR": "y",
    "CONFIG_INIT_STACK_ALL_ZERO": "y",
    "CONFIG_STACKPROTECTOR": "y",
    "CONFIG_STACKPROTECTOR_PER_TASK": "y",
    "CONFIG_UNMAP_KERNEL_AT_EL0": "y",
    "CONFIG_RANDOMIZE_BASE": "y",
    "CONFIG_MITIGATE_SPECTRE_BRANCH_HISTORY": "y",
    "CONFIG_ARM64_LSE_ATOMICS": "y",
    "CONFIG_ARM64_PAN": "y",
    "CONFIG_ARM64_ERRATUM_3194386": "y",
    "CONFIG_ARM64_ERRATUM_4118414": "y",
    "CONFIG_DRM_V3D": "m",
    "CONFIG_DRM_VC4": "m",
    "CONFIG_KVM": "y",
}
if k_maj >= 7:
    # Unconditional/removed Kconfig toggles in Linux 7.x (LSE is still verified on vmlinux via objdump)
    for k_drop in ("CONFIG_ARM64_LSE_ATOMICS", "CONFIG_ARM64_PAN", "CONFIG_READ_ONLY_THP_FOR_FS"):
        must_eq.pop(k_drop, None)

must_not = [
    "CONFIG_LTO_NONE",
    "CONFIG_LTO_CLANG_FULL",
    "CONFIG_TRANSPARENT_HUGEPAGE_ALWAYS",
    "CONFIG_PREEMPT_RT",
    "CONFIG_NO_HZ_FULL",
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
    "CONFIG_ARM64_SVE",
    "CONFIG_ARM64_SME",
    "CONFIG_ARM64_ERRATUM_843419",
    "CONFIG_DEBUG_INFO_BTF",
    "CONFIG_SCHED_CLASS_EXT",
]
if page_size_kb == "4":
    must_not.append("CONFIG_ARM64_16K_PAGES")
else:
    must_not.append("CONFIG_ARM64_4K_PAGES")

errs = []
for k, want in must_eq.items():
    got = cfg.get(k, "<unset>")
    if got != want:
        errs.append(f"{k}: expected {want}, got {got}")
for k in must_not:
    got = cfg.get(k, "n")
    if got not in ("n", "<unset>"):
        errs.append(f"{k}: must be disabled, got {got}")

if errs:
    print("PRE-BUILD KCONFIG CHECK FAILED:\n- " + "\n- ".join(errs), file=sys.stderr)
    sys.exit(1)
print(f"Pre-build Kconfig check PASSED ({len(must_eq)} required, {len(must_not)} forbidden verified).")
PY

KVER="$(make -s -C "$SRC_DIR" O="$BUILD_DIR" ARCH=arm64 LLVM="${LLVM_SUFFIX}" kernelrelease)"
if [[ "$KVER" != *"-${VARIANT}" ]]; then
  echo "ERROR: Unexpected kernelrelease '${KVER}' (expected suffix '-${VARIANT}', no dirty '+')!" >&2
  exit 1
fi
log "=== 7. Compiling Linux ${KVER} with LLVM=${LLVM_SUFFIX} + ThinLTO (-j${JOBS}) ==="

# Reproducible build metadata anchored to debian/changelog timestamp when available
export KBUILD_BUILD_USER="lmde"
export KBUILD_BUILD_HOST="pi5-builder"
export KBUILD_BUILD_VERSION="1"
if [[ -f "${SRC_DIR}/debian/changelog" ]]; then
  export KBUILD_BUILD_TIMESTAMP="$(dpkg-parsechangelog -l "${SRC_DIR}/debian/changelog" -S Date)"
else
  export KBUILD_BUILD_TIMESTAMP="$(date -u -R)"
fi

MAKE_EXTRA=()
if [[ "$JOBS" -lt "$(nproc)" ]]; then
  MAKE_EXTRA+=(KBUILD_LDFLAGS="--thinlto-jobs=${JOBS}")
fi

START_TS="$(date +%s)"
make -C "$SRC_DIR" O="$BUILD_DIR" \
  ARCH=arm64 \
  LLVM="${LLVM_SUFFIX}" \
  "${MAKE_EXTRA[@]}" \
  -j"${JOBS}" \
  Image.gz modules dtbs
END_TS="$(date +%s)"
log "Kernel compile complete in $(( (END_TS - START_TS) / 60 ))m $(( (END_TS - START_TS) % 60 ))s"

test -s "${BUILD_DIR}/vmlinux"
test -s "${BUILD_DIR}/arch/arm64/boot/Image.gz"
ls -lh "${BUILD_DIR}/vmlinux" "${BUILD_DIR}/arch/arm64/boot/Image.gz"

DEB_VER="${CLEAN_UPSTREAM_VER}${PKG_REV_SUFFIX}"
printf '%s\n' "$TARGET_SRC_VER" > "${OUT_DIR}/src_ver.txt"
printf '%s\n' "$KVER" > "${OUT_DIR}/kver.txt"
printf '%s\n' "$DEB_VER" > "${OUT_DIR}/deb_ver.txt"

log "=== 8. Packaging 4 co-existing .deb packages (${KVER}, debver=${DEB_VER}) ==="
bash "${REPO_DIR}/scripts/package-kernel-pi5.sh" \
  --src-dir "$SRC_DIR" \
  --build-dir "$BUILD_DIR" \
  --out-dir "$OUT_DIR" \
  --kver "$KVER" \
  --deb-ver "$DEB_VER" \
  --llvm-major "$LLVM_MAJOR" \
  --page-size "$PAGE_SIZE_KB" \
  --variant "$VARIANT" \
  --slot-base "$SLOT_BASE"

# Relative symlink valid both inside container and on CI host
ln -sf "build/vmlinux" "${WORK_DIR}/vmlinux"
chmod -R a+rX "${OUT_DIR}"
chmod a+r "${BUILD_DIR}/vmlinux"

if [[ "$RUN_DKMS_SMOKE" == "1" ]]; then
  log "=== 9. Live DKMS & OOT Module Smoke Test against linux-headers-${KVER} ==="
  HEADERS_DEB="${OUT_DIR}/linux-headers-${KVER}_${DEB_VER}_arm64.deb"
  test -s "$HEADERS_DEB"
  apt-get install -y --no-install-recommends dkms "$HEADERS_DEB"

  # Test A: Pure OOT module build WITHOUT manually passing LLVM= or CC=
  OOT_DIR="${WORK_DIR}/oot-smoke"
  rm -rf "$OOT_DIR"
  mkdir -p "$OOT_DIR"
  cat << 'EOF' > "${OOT_DIR}/lmde_smoke.c"
#include <linux/init.h>
#include <linux/kernel.h>
#include <linux/module.h>
static int __init lmde_smoke_init(void) { pr_info("lmde_smoke loaded\n"); return 0; }
static void __exit lmde_smoke_exit(void) { pr_info("lmde_smoke unloaded\n"); }
module_init(lmde_smoke_init);
module_exit(lmde_smoke_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("LMDE Pi 5 Clang+ThinLTO OOT smoke module");
EOF
  cat << 'EOF' > "${OOT_DIR}/Makefile"
obj-m += lmde_smoke.o
EOF
  make -C "/usr/lib/modules/${KVER}/build" M="$OOT_DIR" modules
  test -s "${OOT_DIR}/lmde_smoke.ko"
  SMOKE_VERMAGIC="$(modinfo -F vermagic "${OOT_DIR}/lmde_smoke.ko")"
  log "Test A (raw OOT without LLVM=): PASS (vermagic=${SMOKE_VERMAGIC})"
  [[ "$SMOKE_VERMAGIC" == "${KVER} "* ]] || { echo "ERROR: OOT vermagic mismatch: ${SMOKE_VERMAGIC}" >&2; exit 1; }

  # Test B: Real DKMS framework invocation (passes LLVM=1 on CLI -> tests MAKEOVERRIDES override!)
  DKMS_SRC="/usr/src/lmde-dkms-smoke-1.0"
  rm -rf "$DKMS_SRC"
  mkdir -p "$DKMS_SRC"
  cp -f "${OOT_DIR}/lmde_smoke.c" "${OOT_DIR}/Makefile" "$DKMS_SRC/"
  cat << 'EOF' > "${DKMS_SRC}/dkms.conf"
PACKAGE_NAME="lmde-dkms-smoke"
PACKAGE_VERSION="1.0"
BUILT_MODULE_NAME[0]="lmde_smoke"
DEST_MODULE_LOCATION[0]="/updates/dkms"
AUTOINSTALL="no"
EOF
  dkms add -m lmde-dkms-smoke -v 1.0
  dkms build -m lmde-dkms-smoke -v 1.0 -k "$KVER"
  DKMS_KO="$(find /var/lib/dkms/lmde-dkms-smoke/1.0 -name 'lmde_smoke.ko*' | head -n 1)"
  test -s "$DKMS_KO"
  DKMS_VM="$(modinfo -F vermagic "$DKMS_KO")"
  log "Test B (dkms LLVM=1 override): PASS (${DKMS_KO}, vermagic=${DKMS_VM})"
  [[ "$DKMS_VM" == "${KVER} "* ]] || { echo "ERROR: DKMS vermagic mismatch: ${DKMS_VM}" >&2; exit 1; }
  dkms remove -m lmde-dkms-smoke -v 1.0 --all || true
  rm -rf "$DKMS_SRC" "$OOT_DIR"

  # Test C: Real Trixie/RPi DKMS driver (v4l2loopback-dkms >= 0.15.1 for Linux 6.16+ timer API)
  V4L_CAND="$(apt-cache policy v4l2loopback-dkms | awk '/Candidate:/{print $2; exit}')"
  if [[ -n "$V4L_CAND" && "$V4L_CAND" != "(none)" ]] && dpkg --compare-versions "$V4L_CAND" ge "0.15.1"; then
    apt-get install -y --no-install-recommends v4l2loopback-dkms
    V4L_CONF="$(ls -1 /usr/src/v4l2loopback-*/dkms.conf | head -n 1)"
    V4L_VER="$(awk -F= '/^PACKAGE_VERSION=/{gsub(/"/, "", $2); print $2; exit}' "$V4L_CONF")"
    if dkms build -m v4l2loopback -v "$V4L_VER" -k "$KVER"; then
      V4L_KO="$(find "/var/lib/dkms/v4l2loopback/${V4L_VER}" -name 'v4l2loopback.ko*' | head -n 1)"
      test -s "$V4L_KO"
      V4L_VM="$(modinfo -F vermagic "$V4L_KO")"
      log "Test C (real v4l2loopback-dkms ${V4L_VER}): PASS (vermagic=${V4L_VM})"
      [[ "$V4L_VM" == "${KVER} "* ]] || { echo "ERROR: v4l2loopback vermagic mismatch: ${V4L_VM}" >&2; exit 1; }
    elif [[ -n "$GIT_BRANCH" ]]; then
      log "Test C WARNING: Trixie v4l2loopback-dkms ${V4L_VER} failed against experimental ${KVER} (non-fatal for git branch build)"
    else
      echo "ERROR: v4l2loopback-dkms ${V4L_VER} failed to build for ${KVER}!" >&2
      exit 1
    fi
  else
    log "Test C skipped: v4l2loopback-dkms candidate (${V4L_CAND:-none}) < 0.15.1 (pre-6.16 timer API)"
  fi
fi

log "=== Build & Packaging Complete ==="
ls -lh "${OUT_DIR}/"*.deb
