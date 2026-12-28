#!/usr/bin/env bash
# ==============================================================================
# LMDE 7 ARM64 (Raspberry Pi 5 / BCM2712 Cortex-A76, 16KB pages)
# Mesa Pi 5 — Stage 2 & 3 Builder (Pass 1 V3D/V3DV drm-shim PGO + Pass 2 Final)
#
# Modes:
#   build-mesa-pi5.sh pgo-train   (Pass 1: Clang-22 instrumented Mesa + V3D 7.1
#                                  GLES3/GBM & V3DV 7.1 Vulkan 1.3 drm-shim PGO)
#   build-mesa-pi5.sh build-deb   (Pass 2: Final Cortex-A76 + ThinLTO + PGO +
#                                  SMF + Ext-TSP + DT_RELR + 16KB + V3D cache .debs)
# ==============================================================================
set -euo pipefail

MODE="${1:-}"
if [[ "$MODE" != "pgo-train" && "$MODE" != "build-deb" ]]; then
  echo "Usage: $0 <pgo-train|build-deb>" >&2
  exit 2
fi

export DEBIAN_FRONTEND=noninteractive
export LC_ALL=C.UTF-8
export LANG=C.UTF-8
export TZ=UTC

WORK_DIR="${WORK_DIR:-/work}"
OUT_DIR="${WORK_DIR}/out"
PGO_IN_DIR="${WORK_DIR}/pgo-in"
PGO_READY_DIR="${WORK_DIR}/pgo-ready"
SRC_PARENT="${WORK_DIR}/src"
REPO_DIR="${REPO_DIR:-/repo}"

MESA_JOBS="${MESA_JOBS:-$(nproc)}"
ENABLE_PGO="${ENABLE_PGO:-1}"
ENABLE_THINLTO="${ENABLE_THINLTO:-1}"
ENABLE_V3D_TRANSFER_CACHE="${ENABLE_V3D_TRANSFER_CACHE:-1}"
STRICT_V3D_PATCH="${STRICT_V3D_PATCH:-0}"
PKG_VER_SUFFIX="${PKG_VER_SUFFIX:-+c0pi5}"
PINNED_SRC_VER="${PINNED_SRC_VER:-}"

export MESA_JOBS ENABLE_V3D_TRANSFER_CACHE STRICT_V3D_PATCH ENABLE_THINLTO PKG_VER_SUFFIX PINNED_SRC_VER
export WORK_DIR SRC_PARENT REPO_DIR
export DPKG_DEB_THREADS_MAX="${MESA_JOBS}"
export DEB_BUILD_OPTIONS="nocheck noddebs parallel=${MESA_JOBS}"

mkdir -p "$OUT_DIR" "$PGO_READY_DIR" "$SRC_PARENT"

# Reuse Stage 1 functions (RPi APT sources, strict +rpt source fetch, V3D cache patch & rules patcher)
# shellcheck source=scripts/prepare-mesa-pi5-src.sh
source "${REPO_DIR}/scripts/prepare-mesa-pi5-src.sh"

log() {
  echo "[$(date -u +%H:%M:%S)] [mesa-pi5:${MODE}] $*"
}

configure_rpi_apt_sources

log "=== 2. Installing Mesa build-deps + Clang-22/LLD-22 toolchain & GL/Vulkan loader runtime ==="
apt-get install -y --no-install-recommends \
  build-essential devscripts dpkg-dev debhelper fakeroot quilt \
  ca-certificates curl gnupg zstd tar xz-utils python3 binutils sed pkgconf clang-19 \
  libegl1 libgles2 libgbm1 libvulkan1 libegl-dev libgles-dev libgbm-dev libvulkan-dev libdrm-dev glslang-tools

apt-get build-dep -y mesa

install_clang_major() {
  local N="$1"
  local PKGS=("clang-${N}" "lld-${N}" "llvm-${N}" "libclang-rt-${N}-dev")
  if apt-cache show "clang-${N}" >/dev/null 2>&1; then
    apt-get install -y --no-install-recommends "${PKGS[@]}" && return 0
  fi
  if apt-cache -t trixie-backports show "clang-${N}" >/dev/null 2>&1; then
    apt-get install -y --no-install-recommends -t trixie-backports "${PKGS[@]}" && return 0
  fi
  if curl -fsSL https://apt.llvm.org/llvm-snapshot.gpg.key | gpg --dearmor -o /usr/share/keyrings/apt-llvm-org.gpg; then
    echo "deb [signed-by=/usr/share/keyrings/apt-llvm-org.gpg] https://apt.llvm.org/trixie/ llvm-toolchain-trixie-${N} main" \
      > "/etc/apt/sources.list.d/llvm-${N}.list"
    apt-get update
    apt-get install -y --no-install-recommends "${PKGS[@]}" && return 0
  fi
  return 1
}

LLVM_MAJOR=22
if ! install_clang_major 22; then
  log "WARNING: clang-22 unavailable, falling back to clang-19"
  LLVM_MAJOR=19
  apt-get install -y --no-install-recommends clang-19 lld-19 llvm-19 libclang-rt-19-dev
fi

# Honor Pass-1 LLVM major in Pass 2 so merged.profdata format matches 100%!
if [[ "$MODE" == "build-deb" && "$ENABLE_PGO" == "1" && -f "${PGO_IN_DIR}/llvm_major.txt" ]]; then
  PGO_LLVM="$(tr -d '[:space:]' < "${PGO_IN_DIR}/llvm_major.txt")"
  if [[ -n "$PGO_LLVM" && "$PGO_LLVM" != "$LLVM_MAJOR" ]]; then
    log "Aligning Pass 2 LLVM major (${LLVM_MAJOR} -> ${PGO_LLVM}) to match Pass 1 profdata!"
    install_clang_major "$PGO_LLVM"
    LLVM_MAJOR="$PGO_LLVM"
  fi
fi

CC_BIN="/usr/bin/clang-${LLVM_MAJOR}"
CXX_BIN="/usr/bin/clang++-${LLVM_MAJOR}"
LLD_BIN="/usr/bin/ld.lld-${LLVM_MAJOR}"
PROFDATA_BIN="/usr/bin/llvm-profdata-${LLVM_MAJOR}"

# Symlink linker/bitcode tools ONLY (keep /usr/lib/llvm-19/bin/llvm-config untouched for Mesa's libllvm19 link!)
for tool in ld.lld llvm-profdata llvm-ar llvm-nm llvm-ranlib; do
  if [[ -x "/usr/bin/${tool}-${LLVM_MAJOR}" ]]; then
    ln -sf "/usr/bin/${tool}-${LLVM_MAJOR}" "/usr/local/bin/${tool}"
  fi
done

log "Toolchain ready: $("$CC_BIN" --version | head -n 1) | $("$LLD_BIN" --version | head -n 1)"

if [[ "$MODE" == "build-deb" && "$ENABLE_PGO" == "1" ]]; then
  if [[ -f "${PGO_IN_DIR}/merged.profdata.zst" ]]; then
    zstd -d -f "${PGO_IN_DIR}/merged.profdata.zst" -o "${PGO_READY_DIR}/merged.profdata"
    test -s "${PGO_READY_DIR}/merged.profdata" || { echo "ERROR: Empty decompressed merged.profdata!" >&2; exit 1; }
    export PGO_PROFILE_PATH="${PGO_READY_DIR}/merged.profdata"
    log "Decompressed V3D+V3DV PGO profile: $(ls -lh "${PGO_PROFILE_PATH}")"
  else
    log "WARNING: merged.profdata.zst not found in ${PGO_IN_DIR} -> falling back to pure ThinLTO (opt)"
    ENABLE_PGO=0
  fi
fi

# Fetch & patch official Raspberry Pi OS Mesa source (Stage 1)
fetch_rpi_mesa_source

if [[ "$MODE" == "pgo-train" ]]; then
  verify_and_patch_mesa_tree "$SRC_DIR" "pgo-gen"
elif [[ "$ENABLE_PGO" == "1" ]]; then
  verify_and_patch_mesa_tree "$SRC_DIR" "pgo-use"
else
  verify_and_patch_mesa_tree "$SRC_DIR" "opt"
fi

V3D_CACHE_STATUS="$(cat "${SRC_DIR}/.lmde_v3d_cache_status" 2>/dev/null || echo UNKNOWN)"

export CC="$CC_BIN"
export CXX="$CXX_BIN"
export AR="/usr/bin/llvm-ar-${LLVM_MAJOR}"
export RANLIB="/usr/bin/llvm-ranlib-${LLVM_MAJOR}"
export NM="/usr/bin/llvm-nm-${LLVM_MAJOR}"
export CARGO_BUILD_JOBS="${MESA_JOBS}"

# Pin Debian Trixie bindgen (0.71 / rust-clang-sys 1.8) strictly to libclang-19!
# Installing clang-22 pulls libclang1-22, which clang-sys auto-selects in descending
# version order; LLVM 21/22 AST changes cause bindgen 0.71 to emit 1-byte opaque
# `{ pub _address: u8 }` structs and fail compiling src/compiler/rust/libcompiler.rlib.
if [[ -d "/usr/lib/llvm-19/lib" ]]; then
  export LIBCLANG_PATH="/usr/lib/llvm-19/lib"
fi
if [[ -x "/usr/lib/llvm-19/bin/clang" ]]; then
  export CLANG_PATH="/usr/lib/llvm-19/bin/clang"
fi

# 0.2s pre-flight guard: verify bindgen emits real _IO_FILE fields (NOT opaque _address: u8)
if command -v bindgen >/dev/null 2>&1; then
  printf '#include <stdio.h>\n' > /tmp/bindgen_probe.h
  BINDGEN_PROBE="$(bindgen /tmp/bindgen_probe.h --allowlist-type _IO_FILE -- -std=c11 2>&1 || true)"
  rm -f /tmp/bindgen_probe.h
  if ! grep -q "pub _flags:" <<< "$BINDGEN_PROBE" || grep -q "pub _address: u8" <<< "$BINDGEN_PROBE"; then
    echo "ERROR: bindgen pre-flight failed (LIBCLANG_PATH=${LIBCLANG_PATH:-<unset>}, CLANG_PATH=${CLANG_PATH:-<unset>}):" >&2
    printf '%s\n' "$BINDGEN_PROBE" | head -n 40 >&2
    exit 1
  fi
  log "Verified bindgen uses libclang-19 cleanly (LIBCLANG_PATH=${LIBCLANG_PATH:-<unset>})."
fi

cd "$SRC_DIR"

if [[ "$MODE" == "pgo-train" ]]; then
  log "=== 5. Building PGO-instrumented Mesa (configure + build + stage into debian/tmp) ==="
  # Send any build-time helper .profraw to /tmp (discarded) so training profile stays 100% pure V3D/V3DV!
  export LLVM_PROFILE_FILE="/tmp/mesa-build-ignore_%p.profraw"
  debian/rules build-arch
  dh_auto_install --builddirectory=build/ --buildsystem=meson
  rm -f /tmp/mesa-build-ignore_*.profraw

  log "=== 6. Running Headless V3D 7.1 (GLES3/GBM) + V3DV 7.1 (Vulkan 1.3) drm-shim PGO training ==="
  unset LLVM_PROFILE_FILE
  PGO_OUT="${WORK_DIR}/pgo-train-out"
  rm -rf "$PGO_OUT"
  python3 "${REPO_DIR}/scripts/run-mesa-pgo-train.py" \
    --mesa-root "${SRC_DIR}/debian/tmp" \
    --output-dir "$PGO_OUT" \
    --llvm-profdata "$PROFDATA_BIN" \
    --cc gcc

  log "=== 7. Compressing merged.profdata into ${OUT_DIR} ==="
  zstd -T0 -15 -f "${PGO_OUT}/merged.profdata" -o "${OUT_DIR}/merged.profdata.zst"
  printf '%s\n' "$SRC_VER" > "${OUT_DIR}/src_ver.txt"
  printf '%s\n' "$LLVM_MAJOR" > "${OUT_DIR}/llvm_major.txt"
  printf '%s\n' "$V3D_CACHE_STATUS" > "${OUT_DIR}/v3d_cache_status.txt"
  (cd "$OUT_DIR" && sha256sum merged.profdata.zst src_ver.txt llvm_major.txt v3d_cache_status.txt > SHA256SUMS.txt)
  ls -lh "${OUT_DIR}/"
  log "PASS 1 (pgo-train) COMPLETED SUCCESSFULLY!"
else
  log "=== 5. Building final Cortex-A76 Mesa .debs (dpkg-buildpackage -B -d -uc -us, PGO=${ENABLE_PGO}, LTO=${ENABLE_THINLTO}, V3D_CACHE=${V3D_CACHE_STATUS}) ==="
  dpkg-buildpackage -B -d -uc -us

  log "=== 6. Collecting verified runtime/dev .debs (dropping dbgsym, enforcing <95 MiB gh-pages guard) ==="
  rm -f "${SRC_PARENT}"/*-dbgsym_*.deb "${SRC_PARENT}"/*.ddeb
  shopt -s nullglob
  DEBS=("${SRC_PARENT}"/*.deb)
  shopt -u nullglob
  if [[ "${#DEBS[@]}" -eq 0 ]]; then
    echo "ERROR: No .deb packages produced under ${SRC_PARENT}!" >&2
    ls -la "$SRC_PARENT"
    exit 1
  fi

  for d in "${DEBS[@]}"; do
    sz="$(stat -c%s "$d")"
    if [[ "$sz" -ge $((95 * 1024 * 1024)) ]]; then
      echo "ERROR: $(basename "$d") exceeds 95 MiB GitHub Pages limit (${sz} bytes)!" >&2
      exit 1
    fi
    cp -v "$d" "${OUT_DIR}/"
  done

  printf '%s\n' "$SRC_VER" > "${OUT_DIR}/src_ver.txt"
  printf '%s\n' "${SRC_VER}${PKG_VER_SUFFIX}" > "${OUT_DIR}/deb_ver.txt"
  printf '%s\n' "$V3D_CACHE_STATUS" > "${OUT_DIR}/v3d_cache_status.txt"
  printf '%s\n' "$LLVM_MAJOR" > "${OUT_DIR}/llvm_major.txt"
  (cd "$OUT_DIR" && sha256sum ./*.deb > SHA256SUMS.txt)
  ls -lh "${OUT_DIR}/"
  log "PASS 2 (build-deb) COMPLETED SUCCESSFULLY: ${#DEBS[@]} .deb packages (${SRC_VER}${PKG_VER_SUFFIX})!"
fi
