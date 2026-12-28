#!/usr/bin/env bash
# ==============================================================================
# LMDE 7 ARM64 (Raspberry Pi 5 / BCM2712 Cortex-A76, 16KB pages)
# Mesa Pi 5 — v2 Builder:
#   Pass 1 (`pgo-train`)   : Clang-22 IR-PGO instrumented Mesa + headless V3D 7.1
#                            (GLES3.1 + Desktop GL 3.1 + GBM + ReadPixels + Padded)
#                            & V3DV 7.1 (Vulkan 1.3) drm-shim PGO training
#   Pass 2 (`cspgo-train`) : Clang-22 + LLD-22 LTO (FullLTO/ThinLTO) + CS-PGO
#                            post-inlining instrumentation & profile merge
#   Pass 3 (`build-deb`)   : Final Cortex-A76 + FullLTO/ThinLTO + CS-PGO +
#                            Post-Link LLVM BOLT-22 (libgallium + libvulkan_broadcom)
#                            + 16KB pages + V3D transfer staging-buffer cache .debs
# ==============================================================================
set -euo pipefail

MODE="${1:-}"
if [[ "$MODE" != "pgo-train" && "$MODE" != "cspgo-train" && "$MODE" != "build-deb" ]]; then
  echo "Usage: $0 <pgo-train|cspgo-train|build-deb>" >&2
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
LTO_MODE="${LTO_MODE:-}" # full | thin | none (empty = derive from ENABLE_THINLTO)
if [[ -z "$LTO_MODE" ]]; then
  LTO_MODE="$([[ "$ENABLE_THINLTO" == "1" ]] && echo thin || echo none)"
fi
ENABLE_BOLT="${ENABLE_BOLT:-1}"
ENABLE_V3D_TRANSFER_CACHE="${ENABLE_V3D_TRANSFER_CACHE:-1}"
STRICT_V3D_PATCH="${STRICT_V3D_PATCH:-0}"
PKG_VER_SUFFIX="${PKG_VER_SUFFIX:-+c0pi5}"
PINNED_SRC_VER="${PINNED_SRC_VER:-}"

export MESA_JOBS ENABLE_V3D_TRANSFER_CACHE STRICT_V3D_PATCH ENABLE_THINLTO LTO_MODE PKG_VER_SUFFIX PINNED_SRC_VER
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

log "=== 2. Installing Mesa build-deps + Clang-22/LLD-22/BOLT-22 toolchain & GL/Vulkan loader runtime ==="
apt-get install -y --no-install-recommends \
  build-essential devscripts dpkg-dev debhelper fakeroot quilt \
  ca-certificates curl gnupg zstd tar xz-utils python3 binutils sed pkgconf clang-19 \
  libegl1 libgles2 libgl1 libgbm1 libvulkan1 libegl-dev libgles-dev libgl-dev libgbm-dev libvulkan-dev libdrm-dev glslang-tools

apt-get build-dep -y mesa

install_clang_major() {
  local N="$1"
  local PKGS=("clang-${N}" "lld-${N}" "llvm-${N}" "libclang-rt-${N}-dev")
  local BOLT_PKGS=("bolt-${N}" "libbolt-${N}-dev")
  if apt-cache show "clang-${N}" >/dev/null 2>&1; then
    apt-get install -y --no-install-recommends "${PKGS[@]}" && {
      apt-get install -y --no-install-recommends "${BOLT_PKGS[@]}" || true
      return 0
    }
  fi
  if apt-cache -t trixie-backports show "clang-${N}" >/dev/null 2>&1; then
    apt-get install -y --no-install-recommends -t trixie-backports "${PKGS[@]}" && {
      apt-get install -y --no-install-recommends -t trixie-backports "${BOLT_PKGS[@]}" || true
      return 0
    }
  fi
  if curl -fsSL https://apt.llvm.org/llvm-snapshot.gpg.key | gpg --dearmor -o /usr/share/keyrings/apt-llvm-org.gpg; then
    echo "deb [signed-by=/usr/share/keyrings/apt-llvm-org.gpg] https://apt.llvm.org/trixie/ llvm-toolchain-trixie-${N} main" \
      > "/etc/apt/sources.list.d/llvm-${N}.list"
    apt-get update
    apt-get install -y --no-install-recommends "${PKGS[@]}" && {
      apt-get install -y --no-install-recommends "${BOLT_PKGS[@]}" || true
      return 0
    }
  fi
  return 1
}

LLVM_MAJOR=22
if ! install_clang_major 22; then
  log "WARNING: clang-22 unavailable, falling back to clang-19"
  LLVM_MAJOR=19
  apt-get install -y --no-install-recommends clang-19 lld-19 llvm-19 libclang-rt-19-dev
fi

# Honor prior pass LLVM major so merged.profdata format matches 100%!
if [[ "$MODE" != "pgo-train" && "$ENABLE_PGO" == "1" && -f "${PGO_IN_DIR}/llvm_major.txt" ]]; then
  PGO_LLVM="$(tr -d '[:space:]' < "${PGO_IN_DIR}/llvm_major.txt")"
  if [[ -n "$PGO_LLVM" && "$PGO_LLVM" != "$LLVM_MAJOR" ]]; then
    log "Aligning ${MODE} LLVM major (${LLVM_MAJOR} -> ${PGO_LLVM}) to match prior profdata!"
    install_clang_major "$PGO_LLVM"
    LLVM_MAJOR="$PGO_LLVM"
  fi
fi

CC_BIN="/usr/bin/clang-${LLVM_MAJOR}"
CXX_BIN="/usr/bin/clang++-${LLVM_MAJOR}"
LLD_BIN="/usr/bin/ld.lld-${LLVM_MAJOR}"
PROFDATA_BIN="/usr/bin/llvm-profdata-${LLVM_MAJOR}"
BOLT_BIN="/usr/bin/llvm-bolt-${LLVM_MAJOR}"
MERGE_FDATA_BIN="/usr/bin/merge-fdata-${LLVM_MAJOR}"

# Symlink linker/bitcode tools ONLY (keep /usr/lib/llvm-19/bin/llvm-config untouched for Mesa's libllvm19 link!)
for tool in ld.lld llvm-profdata llvm-ar llvm-nm llvm-ranlib llvm-bolt merge-fdata; do
  if [[ -x "/usr/bin/${tool}-${LLVM_MAJOR}" ]]; then
    ln -sf "/usr/bin/${tool}-${LLVM_MAJOR}" "/usr/local/bin/${tool}"
  fi
done

log "Toolchain ready: $("$CC_BIN" --version | head -n 1) | $("$LLD_BIN" --version | head -n 1) | BOLT=$([[ -x "$BOLT_BIN" ]] && echo YES || echo NO)"

HAS_CSPGO=0
PROFILE_TYPE="none"
if [[ "$MODE" == "cspgo-train" ]]; then
  test -s "${PGO_IN_DIR}/merged.profdata.zst" || { echo "ERROR: Pass-1 merged.profdata.zst required for cspgo-train!" >&2; exit 1; }
  zstd -d -f "${PGO_IN_DIR}/merged.profdata.zst" -o "${PGO_READY_DIR}/base.profdata"
  test -s "${PGO_READY_DIR}/base.profdata" || { echo "ERROR: Empty decompressed Pass-1 base.profdata!" >&2; exit 1; }
  export PGO_PROFILE_PATH="${PGO_READY_DIR}/base.profdata"
  log "Decompressed Pass-1 IR-PGO base profile for CS-PGO Pass 2: $(ls -lh "${PGO_PROFILE_PATH}")"
elif [[ "$MODE" == "build-deb" && "$ENABLE_PGO" == "1" ]]; then
  if [[ -f "${PGO_IN_DIR}/merged.profdata.zst" ]]; then
    zstd -d -f "${PGO_IN_DIR}/merged.profdata.zst" -o "${PGO_READY_DIR}/merged.profdata"
    test -s "${PGO_READY_DIR}/merged.profdata" || { echo "ERROR: Empty decompressed merged.profdata!" >&2; exit 1; }
    export PGO_PROFILE_PATH="${PGO_READY_DIR}/merged.profdata"
    if [[ -f "${PGO_IN_DIR}/profile_type.txt" ]] && [[ "$(tr -d '[:space:]' < "${PGO_IN_DIR}/profile_type.txt")" == "cspgo" ]]; then
      HAS_CSPGO=1
      PROFILE_TYPE="cspgo"
    else
      PROFILE_TYPE="ir"
    fi
    log "Decompressed V3D+V3DV PGO profile (${PROFILE_TYPE}): $(ls -lh "${PGO_PROFILE_PATH}")"
  else
    log "WARNING: merged.profdata.zst not found in ${PGO_IN_DIR} -> falling back to pure LTO (opt)"
    ENABLE_PGO=0
  fi
fi

# Live 2-second ARM64 BOLT-22 shared-library sanity probe (only in final build-deb mode)
BOLT_READY=0
if [[ "$MODE" == "build-deb" && "$ENABLE_BOLT" == "1" && -x "$BOLT_BIN" && -x "$MERGE_FDATA_BIN" ]]; then
  PROBE_DIR="$(mktemp -d)"
  cat << 'EOF' > "${PROBE_DIR}/libt.c"
#include <stdint.h>
__attribute__((noinline)) uint64_t hot_work(uint64_t n) {
  uint64_t s = 0;
  for (uint64_t i = 0; i < n; i++) s += (i * 2654435761ULL) ^ (s >> 7);
  return s;
}
EOF
  cat << 'EOF' > "${PROBE_DIR}/drv.c"
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
int main(int argc, char **argv) {
  void *h = dlopen(argv[1], RTLD_NOW);
  if (!h) { fprintf(stderr, "dlopen: %s\n", dlerror()); return 1; }
  uint64_t (*fn)(uint64_t) = dlsym(h, "hot_work");
  if (!fn) return 2;
  volatile uint64_t r = fn(200000);
  dlclose(h);
  return r == 0 ? 3 : 0;
}
EOF
  mkdir -p "${PROBE_DIR}/prof"
  LTO_PROBE_FLAG=""
  if [[ "$LTO_MODE" == "full" || "$LTO_MODE" == "thin" ]]; then
    LTO_PROBE_FLAG="-flto=${LTO_MODE}"
  fi
  if "$CC_BIN" -shared -fPIC -O3 -mcpu=cortex-a76+crypto $LTO_PROBE_FLAG -fuse-ld=lld \
       -Wl,--emit-relocs -Wl,--no-relax -Wl,-z,now -Wl,-z,max-page-size=16384 -Wl,-z,common-page-size=16384 \
       "${PROBE_DIR}/libt.c" -o "${PROBE_DIR}/libt.so" 2>"${PROBE_DIR}/probe.log" \
     && "$CC_BIN" -O2 "${PROBE_DIR}/drv.c" -ldl -o "${PROBE_DIR}/drv" 2>>"${PROBE_DIR}/probe.log" \
     && "$BOLT_BIN" "${PROBE_DIR}/libt.so" --instrument \
          --instrumentation-file="${PROBE_DIR}/prof/p.fdata" --instrumentation-file-append-pid \
          --align-text=0x4000 --no-huge-pages --thread-count=1 \
          -o "${PROBE_DIR}/libt.instr.so" >>"${PROBE_DIR}/probe.log" 2>&1 \
     && "${PROBE_DIR}/drv" "${PROBE_DIR}/libt.instr.so" >>"${PROBE_DIR}/probe.log" 2>&1; then
    shopt -s nullglob
    PF=("${PROBE_DIR}"/prof/*.fdata*)
    shopt -u nullglob
    if [[ "${#PF[@]}" -ge 1 && -s "${PF[0]}" ]] \
       && "$MERGE_FDATA_BIN" "${PF[@]}" -o "${PROBE_DIR}/m.fdata" >>"${PROBE_DIR}/probe.log" 2>&1 \
       && "$BOLT_BIN" "${PROBE_DIR}/libt.so" -o "${PROBE_DIR}/libt.bolt.so" -data="${PROBE_DIR}/m.fdata" \
            --lite=1 --reorder-blocks=ext-tsp --reorder-functions=cdsort \
            --split-functions --split-all-cold --split-eh --icf=safe --plt=hot --dyno-stats \
            --align-text=0x4000 --no-huge-pages --thread-count=1 >>"${PROBE_DIR}/probe.log" 2>&1 \
       && "${PROBE_DIR}/drv" "${PROBE_DIR}/libt.bolt.so" >>"${PROBE_DIR}/probe.log" 2>&1 \
       && readelf -SW "${PROBE_DIR}/libt.bolt.so" | grep -q '\.bolt\.org\.text'; then
      BOLT_READY=1
    fi
  fi
  if [[ "$BOLT_READY" -ne 1 ]]; then
    log "WARNING: Live BOLT-22 .so probe failed -> falling back cleanly to SMF + Ext-TSP + DT_RELR!"
    tail -n 30 "${PROBE_DIR}/probe.log" || true
  fi
  rm -rf "$PROBE_DIR"
fi

# Verify LLD-22 accepts --lto-cs-profile-file if CS-PGO profile is active
if [[ "$HAS_CSPGO" -eq 1 && -n "${PGO_PROFILE_PATH:-}" ]]; then
  if ! "$CC_BIN" -x c - -shared -fPIC -fuse-ld=lld -Wl,--lto-cs-profile-file="${PGO_PROFILE_PATH}" -o /dev/null <<< 'int f(void){return 0;}' 2>/dev/null; then
    log "WARNING: ld.lld-${LLVM_MAJOR} rejected --lto-cs-profile-file -> disabling explicit LLD CS-PGO flag"
    HAS_CSPGO=0
  fi
fi

export HAS_CSPGO BOLT_READY LTO_MODE
log "Build config: MODE=${MODE} LTO_MODE=${LTO_MODE} PGO=${ENABLE_PGO} (${PROFILE_TYPE}, HAS_CSPGO=${HAS_CSPGO}) BOLT_READY=${BOLT_READY}"

# Fetch & patch official Raspberry Pi OS Mesa source (Stage 1)
fetch_rpi_mesa_source

if [[ "$MODE" == "pgo-train" ]]; then
  verify_and_patch_mesa_tree "$SRC_DIR" "pgo-gen"
elif [[ "$MODE" == "cspgo-train" ]]; then
  verify_and_patch_mesa_tree "$SRC_DIR" "cspgo-gen"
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

validate_bolt_elf() {
  local elf="$1"
  python3 - "$elf" << 'PYGATE'
import subprocess, sys
elf = sys.argv[1]
phdr = subprocess.check_output(["readelf", "-lW", elf], text=True)
loads = 0
has_rw_stack = False
for line in phdr.splitlines():
    cols = line.split()
    if not cols:
        continue
    if cols[0] == "LOAD":
        loads += 1
        off = int(cols[1], 16)
        vaddr = int(cols[2], 16)
        align = int(cols[-1], 16)
        if align < 0x4000:
            sys.exit(f"GATE FAIL ({elf}): PT_LOAD align {hex(align)} < 0x4000")
        if (vaddr - off) % 0x4000 != 0:
            sys.exit(f"GATE FAIL ({elf}): PT_LOAD (vaddr-off)%0x4000 != 0 ({hex(vaddr)}, {hex(off)})")
    elif cols[0] == "GNU_STACK":
        flags = cols[-2] if len(cols) >= 3 else ""
        if "E" in flags:
            sys.exit(f"GATE FAIL ({elf}): PT_GNU_STACK is executable ({flags}) -> breaks glibc 2.41!")
        has_rw_stack = ("R" in flags and "W" in flags)
if loads == 0 or not has_rw_stack:
    sys.exit(f"GATE FAIL ({elf}): loads={loads}, has_rw_stack={has_rw_stack}")
shdr = subprocess.check_output(["readelf", "-SW", elf], text=True)
if ".bolt.org.text" not in shdr:
    sys.exit(f"GATE FAIL ({elf}): .bolt.org.text missing in BOLT output!")
print(f"BOLT ELF gates PASSED ({elf}): loads={loads} (16KB aligned), GNU_STACK=RW, .bolt.org.text=OK")
PYGATE
}

if [[ "$MODE" == "pgo-train" || "$MODE" == "cspgo-train" ]]; then
  log "=== 5. Building ${MODE}-instrumented Mesa (configure + build + stage into debian/tmp) ==="
  # Send any build-time helper .profraw to /tmp (discarded) so training profile stays 100% pure V3D/V3DV!
  export LLVM_PROFILE_FILE="/tmp/mesa-build-ignore_%p.profraw"
  debian/rules build-arch
  dh_auto_install --builddirectory=build/ --buildsystem=meson
  rm -f /tmp/mesa-build-ignore_*.profraw

  log "=== 6. Running Headless V3D 7.1 (GLES3/GL31/GBM/ReadPixels) + V3DV 7.1 (Vulkan 1.3) drm-shim ${MODE} training ==="
  unset LLVM_PROFILE_FILE
  PGO_OUT="${WORK_DIR}/pgo-train-out"
  rm -rf "$PGO_OUT"
  EXTRA_ARGS=()
  if [[ "$MODE" == "cspgo-train" ]]; then
    EXTRA_ARGS=(--base-profdata "${PGO_READY_DIR}/base.profdata")
  fi
  python3 "${REPO_DIR}/scripts/run-mesa-pgo-train.py" \
    --mesa-root "${SRC_DIR}/debian/tmp" \
    --output-dir "$PGO_OUT" \
    --llvm-profdata "$PROFDATA_BIN" \
    --cc gcc \
    "${EXTRA_ARGS[@]}"

  log "=== 7. Compressing merged.profdata into ${OUT_DIR} ==="
  zstd -T0 -15 -f "${PGO_OUT}/merged.profdata" -o "${OUT_DIR}/merged.profdata.zst"
  printf '%s\n' "$SRC_VER" > "${OUT_DIR}/src_ver.txt"
  printf '%s\n' "$LLVM_MAJOR" > "${OUT_DIR}/llvm_major.txt"
  printf '%s\n' "$V3D_CACHE_STATUS" > "${OUT_DIR}/v3d_cache_status.txt"
  if [[ "$MODE" == "cspgo-train" ]]; then
    printf 'cspgo\n' > "${OUT_DIR}/profile_type.txt"
  else
    printf 'ir\n' > "${OUT_DIR}/profile_type.txt"
  fi
  (cd "$OUT_DIR" && sha256sum merged.profdata.zst src_ver.txt llvm_major.txt v3d_cache_status.txt profile_type.txt > SHA256SUMS.txt)
  ls -lh "${OUT_DIR}/"
  log "MODE (${MODE}) COMPLETED SUCCESSFULLY!"
else
  BOLT_STATUS="none"
  BOLT_STRIP_ARGS=""

  if [[ "$BOLT_READY" -eq 1 ]]; then
    log "=== 5a. Building Cortex-A76 Mesa (LTO=${LTO_MODE}, PGO=${PROFILE_TYPE}, BOLT-22 prep) via debian/rules build-arch ==="
    debian/rules build-arch

    log "=== 5b. Staging Mesa into debian/tmp for live headless V3D/V3DV BOLT-22 instrumentation & smoke-test ==="
    rm -rf debian/tmp
    dh_auto_install --builddirectory=build/ --buildsystem=meson

    BOLT_WORK="${WORK_DIR}/bolt-work"
    rm -rf "$BOLT_WORK"
    mkdir -p "${BOLT_WORK}/prof_gal" "${BOLT_WORK}/prof_v3dv"

    GAL_BUILD="$(find build/src/gallium/targets/dri -maxdepth 1 -type f -name 'libgallium-*.so' | head -n 1)"
    V3DV_BUILD="build/src/broadcom/vulkan/libvulkan_broadcom.so"
    GAL_NAME="$(basename "${GAL_BUILD:-}")"
    GAL_STAGED="${SRC_DIR}/debian/tmp/usr/lib/aarch64-linux-gnu/${GAL_NAME}"
    V3DV_STAGED="${SRC_DIR}/debian/tmp/usr/lib/aarch64-linux-gnu/libvulkan_broadcom.so"

    GAL_OK=0
    V3DV_OK=0

    if [[ -f "$GAL_BUILD" && -f "$GAL_STAGED" && -f "$V3DV_BUILD" && -f "$V3DV_STAGED" ]]; then
      cp -p "$GAL_BUILD" "${BOLT_WORK}/libgallium.so.orig"
      cp -p "$V3DV_BUILD" "${BOLT_WORK}/libvulkan_broadcom.so.orig"
      log "Unstripped BOLT targets: ${GAL_NAME} ($(du -h "$GAL_BUILD" | cut -f1)), libvulkan_broadcom.so ($(du -h "$V3DV_BUILD" | cut -f1))"

      log "BOLT Step 1/4: Instrumenting ${GAL_NAME} & libvulkan_broadcom.so..."
      GAL_INSTR_OK=0
      V3DV_INSTR_OK=0
      if timeout 900 "$BOLT_BIN" "${BOLT_WORK}/libgallium.so.orig" \
           --instrument \
           --instrumentation-file="${BOLT_WORK}/prof_gal/gal.fdata" \
           --instrumentation-file-append-pid \
           --align-text=0x4000 --no-huge-pages --thread-count=2 \
           -o "${BOLT_WORK}/libgallium.so.instr"; then
        cp -f "${BOLT_WORK}/libgallium.so.instr" "$GAL_STAGED"
        chmod 0755 "$GAL_STAGED"
        GAL_INSTR_OK=1
      else
        log "WARNING: llvm-bolt instrumentation failed for ${GAL_NAME}"
      fi

      if timeout 900 "$BOLT_BIN" "${BOLT_WORK}/libvulkan_broadcom.so.orig" \
           --instrument \
           --instrumentation-file="${BOLT_WORK}/prof_v3dv/v3dv.fdata" \
           --instrumentation-file-append-pid \
           --align-text=0x4000 --no-huge-pages --thread-count=2 \
           -o "${BOLT_WORK}/libvulkan_broadcom.so.instr"; then
        cp -f "${BOLT_WORK}/libvulkan_broadcom.so.instr" "$V3DV_STAGED"
        chmod 0755 "$V3DV_STAGED"
        V3DV_INSTR_OK=1
      else
        log "WARNING: llvm-bolt instrumentation failed for libvulkan_broadcom.so"
      fi

      if [[ "$GAL_INSTR_OK" -eq 1 || "$V3DV_INSTR_OK" -eq 1 ]]; then
        log "BOLT Step 2/4: Running full headless V3D 7.1 + V3DV 7.1 drm-shim BOLT training..."
        if python3 "${REPO_DIR}/scripts/run-mesa-pgo-train.py" \
             --mesa-root "${SRC_DIR}/debian/tmp" \
             --output-dir "${BOLT_WORK}/train-out" \
             --cc gcc \
             --bolt-mode; then

          log "BOLT Step 3/4: Merging .fdata & optimizing binaries (ext-tsp, cdsort, split-functions, split-all-cold, icf=safe, plt=hot)..."
          if [[ "$GAL_INSTR_OK" -eq 1 ]]; then
            shopt -s nullglob
            GF=("${BOLT_WORK}"/prof_gal/*.fdata*)
            shopt -u nullglob
            if [[ "${#GF[@]}" -ge 1 && -s "${GF[0]}" ]] \
               && "$MERGE_FDATA_BIN" "${GF[@]}" -o "${BOLT_WORK}/gal.merged.fdata" \
               && timeout 1200 "$BOLT_BIN" "${BOLT_WORK}/libgallium.so.orig" \
                    -o "${BOLT_WORK}/libgallium.so.bolt" \
                    -data="${BOLT_WORK}/gal.merged.fdata" \
                    --lite=1 --reorder-blocks=ext-tsp --reorder-functions=cdsort \
                    --split-functions --split-all-cold --split-eh \
                    --icf=safe --plt=hot --dyno-stats \
                    --align-text=0x4000 --no-huge-pages --thread-count=2 \
               && validate_bolt_elf "${BOLT_WORK}/libgallium.so.bolt"; then
              GAL_OK=1
              cp -f "${BOLT_WORK}/libgallium.so.bolt" "$GAL_STAGED"
              chmod 0755 "$GAL_STAGED"
              log "BOLT-22 ${GAL_NAME} ELF gates PASSED ($(du -h "${BOLT_WORK}/libgallium.so.bolt" | cut -f1))!"
            else
              log "WARNING: BOLT-22 optimization/validation failed for ${GAL_NAME} -> keeping original!"
              cp -f "${BOLT_WORK}/libgallium.so.orig" "$GAL_STAGED"
            fi
          fi

          if [[ "$V3DV_INSTR_OK" -eq 1 ]]; then
            shopt -s nullglob
            VF=("${BOLT_WORK}"/prof_v3dv/*.fdata*)
            shopt -u nullglob
            if [[ "${#VF[@]}" -ge 1 && -s "${VF[0]}" ]] \
               && "$MERGE_FDATA_BIN" "${VF[@]}" -o "${BOLT_WORK}/v3dv.merged.fdata" \
               && timeout 1200 "$BOLT_BIN" "${BOLT_WORK}/libvulkan_broadcom.so.orig" \
                    -o "${BOLT_WORK}/libvulkan_broadcom.so.bolt" \
                    -data="${BOLT_WORK}/v3dv.merged.fdata" \
                    --lite=1 --reorder-blocks=ext-tsp --reorder-functions=cdsort \
                    --split-functions --split-all-cold --split-eh \
                    --icf=safe --plt=hot --dyno-stats \
                    --align-text=0x4000 --no-huge-pages --thread-count=2 \
               && validate_bolt_elf "${BOLT_WORK}/libvulkan_broadcom.so.bolt"; then
              V3DV_OK=1
              cp -f "${BOLT_WORK}/libvulkan_broadcom.so.bolt" "$V3DV_STAGED"
              chmod 0755 "$V3DV_STAGED"
              log "BOLT-22 libvulkan_broadcom.so ELF gates PASSED ($(du -h "${BOLT_WORK}/libvulkan_broadcom.so.bolt" | cut -f1))!"
            else
              log "WARNING: BOLT-22 optimization/validation failed for libvulkan_broadcom.so -> keeping original!"
              cp -f "${BOLT_WORK}/libvulkan_broadcom.so.orig" "$V3DV_STAGED"
            fi
          fi

          if [[ "$GAL_OK" -eq 1 || "$V3DV_OK" -eq 1 ]]; then
            log "BOLT Step 4/4: Live headless V3D 7.1 + V3DV 7.1 drm-shim smoke test on BOLT-22 binaries..."
            if python3 "${REPO_DIR}/scripts/run-mesa-pgo-train.py" \
                 --mesa-root "${SRC_DIR}/debian/tmp" \
                 --output-dir "${BOLT_WORK}/smoke-out" \
                 --cc gcc \
                 --smoke-only; then
              log "LIVE BOLT-22 V3D + V3DV SMOKE GATE PASSED!"
              if [[ "$GAL_OK" -eq 1 ]]; then
                cp -f "${BOLT_WORK}/libgallium.so.bolt" "$GAL_BUILD"
                chmod 0755 "$GAL_BUILD"
                touch -r "${BOLT_WORK}/libgallium.so.orig" "$GAL_BUILD"
                BOLT_STRIP_ARGS="${BOLT_STRIP_ARGS} -Xlibgallium"
              fi
              if [[ "$V3DV_OK" -eq 1 ]]; then
                cp -f "${BOLT_WORK}/libvulkan_broadcom.so.bolt" "$V3DV_BUILD"
                chmod 0755 "$V3DV_BUILD"
                touch -r "${BOLT_WORK}/libvulkan_broadcom.so.orig" "$V3DV_BUILD"
                BOLT_STRIP_ARGS="${BOLT_STRIP_ARGS} -Xlibvulkan_broadcom"
              fi
              if [[ "$GAL_OK" -eq 1 && "$V3DV_OK" -eq 1 ]]; then
                BOLT_STATUS="gallium+v3dv"
              elif [[ "$GAL_OK" -eq 1 ]]; then
                BOLT_STATUS="gallium"
              else
                BOLT_STATUS="v3dv"
              fi
            else
              log "WARNING: Live BOLT-22 smoke test FAILED -> reverting both binaries to non-BOLT!"
              GAL_OK=0; V3DV_OK=0
            fi
          fi
        else
          log "WARNING: BOLT-22 training run failed -> keeping un-bolted binaries!"
        fi
      fi
    else
      log "WARNING: Could not locate ${GAL_BUILD} or ${V3DV_BUILD} for BOLT-22!"
    fi

    rm -rf "$BOLT_WORK" debian/tmp
    log "=== 5c. Packaging final Cortex-A76 Mesa .debs (BOLT=${BOLT_STATUS}, STRIP_ARGS='${BOLT_STRIP_ARGS}') ==="
    LMDE_BOLT_STRIP_ARGS="${BOLT_STRIP_ARGS}" dpkg-buildpackage -B -d -uc -us -nc
  else
    log "=== 5. Building final Cortex-A76 Mesa .debs (dpkg-buildpackage -B -d -uc -us, PGO=${PROFILE_TYPE}, LTO=${LTO_MODE}, V3D_CACHE=${V3D_CACHE_STATUS}) ==="
    dpkg-buildpackage -B -d -uc -us
  fi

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
  printf '%s\n' "$LTO_MODE" > "${OUT_DIR}/lto_mode.txt"
  printf '%s\n' "$PROFILE_TYPE" > "${OUT_DIR}/profile_type.txt"
  printf '%s\n' "$BOLT_STATUS" > "${OUT_DIR}/bolt_status.txt"
  (cd "$OUT_DIR" && sha256sum ./*.deb > SHA256SUMS.txt)
  ls -lh "${OUT_DIR}/"
  log "PASS 3 (build-deb) COMPLETED SUCCESSFULLY: ${#DEBS[@]} .deb packages (${SRC_VER}${PKG_VER_SUFFIX}, LTO=${LTO_MODE}, PGO=${PROFILE_TYPE}, BOLT=${BOLT_STATUS})!"
fi
