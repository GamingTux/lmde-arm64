#!/usr/bin/env bash
# ==============================================================================
# LMDE 7 ARM64 (Raspberry Pi 5 / BCM2712 Cortex-A76, 16KB pages)
# Drop-in zlib-ng (--zlib-compat) Builder: Clang-22 + LLD-22 + FullLTO + 2-Pass PGO
#
# Guarantees:
#   - Equal-700 compliant version: <stock_debian_zlib1g_ver>+c0pi5
#     (newer Debian +deb13u* security updates ALWAYS win immediately!)
#   - 100% ABI & ZLIB_1.2.* symbol-version parity verified against stock zlib1g
#   - Shared libz.so.1 built with Clang-22 + FullLTO + 2-Pass PGO + 16KB PT_LOAD + DT_RELR
#   - Static libz.a in zlib1g-dev built WITHOUT LTO bitcode (100% GCC/Clang linkable!)
# ==============================================================================
set -euo pipefail

export DEBIAN_FRONTEND=noninteractive
export LC_ALL=C.UTF-8
export LANG=C.UTF-8

WORK_DIR="${WORK_DIR:-/work}"
OUT_DIR="${WORK_DIR}/out"
REPO_DIR="${REPO_DIR:-/repo}"
ZLIB_NG_TAG="${ZLIB_NG_TAG:-2.2.5}"
JOBS="${BUILD_JOBS:-$(nproc)}"

mkdir -p "$WORK_DIR" "$OUT_DIR"

log() {
  echo "[$(date -u +%H:%M:%S)] [zlib-ng-pi5] $*"
}

log "=== 1. Installing Clang-22, LLD-22, CMake, Ninja & packaging tools ==="
apt-get update
apt-get install -y --no-install-recommends \
  clang-22 lld-22 llvm-22 libclang-rt-22-dev \
  cmake ninja-build dpkg-dev devscripts binutils \
  git curl ca-certificates python3 gzip zlib1g zlib1g-dev xz-utils

CC_BIN="/usr/bin/clang-22"
PROFDATA_BIN="/usr/bin/llvm-profdata-22"
log "Toolchain: $("$CC_BIN" --version | head -n 1)"

log "=== 2. Resolving exact Debian Trixie stock zlib1g version & downloading baseline .deb ==="
STOCK_DIR="${WORK_DIR}/stock"
mkdir -p "$STOCK_DIR"
STOCK_VER="$(apt-cache policy zlib1g | awk '/Candidate:/{print $2; exit}')"
if [[ -z "$STOCK_VER" || "$STOCK_VER" == "(none)" ]]; then
  echo "ERROR: Could not resolve Debian Trixie stock zlib1g version!" >&2
  exit 1
fi
TARGET_VER="${STOCK_VER}+c0pi5"
log "Stock Debian zlib1g=${STOCK_VER} -> Target Equal-700 version=${TARGET_VER}"

(cd "$STOCK_DIR" && apt-get download "zlib1g=${STOCK_VER}" "zlib1g-dev=${STOCK_VER}")
STOCK_ZLIB_DEB="$(ls -1 "${STOCK_DIR}"/zlib1g_*.deb | head -n 1)"
STOCK_DEV_DEB="$(ls -1 "${STOCK_DIR}"/zlib1g-dev_*.deb | head -n 1)"
mkdir -p "${STOCK_DIR}/ctrl_rt" "${STOCK_DIR}/ctrl_dev"
dpkg-deb -e "$STOCK_ZLIB_DEB" "${STOCK_DIR}/ctrl_rt"
dpkg-deb -e "$STOCK_DEV_DEB" "${STOCK_DIR}/ctrl_dev"

log "=== 3. Fetching zlib-ng ${ZLIB_NG_TAG} source ==="
SRC_DIR="${WORK_DIR}/zlib-ng"
rm -rf "$SRC_DIR"
if ! git clone --depth 1 --branch "$ZLIB_NG_TAG" https://github.com/zlib-ng/zlib-ng.git "$SRC_DIR" 2>/dev/null; then
  RESOLVED_TAG="$(curl -fsSL https://api.github.com/repos/zlib-ng/zlib-ng/releases/latest | python3 -c 'import json,sys; print(json.load(sys.stdin)["tag_name"])')"
  log "Tag ${ZLIB_NG_TAG} not found; resolved latest stable release: ${RESOLVED_TAG}"
  ZLIB_NG_TAG="$RESOLVED_TAG"
  git clone --depth 1 --branch "$ZLIB_NG_TAG" https://github.com/zlib-ng/zlib-ng.git "$SRC_DIR"
fi

BASE_CFLAGS="-O3 -mcpu=cortex-a76+crypto -mtune=cortex-a76 -mbranch-protection=none -mno-outline-atomics -fno-semantic-interposition"
BASE_LDFLAGS="-fuse-ld=lld -Wl,-O2 -Wl,-z,relro -Wl,-z,now -Wl,-z,max-page-size=16384 -Wl,-z,common-page-size=16384 -Wl,-z,pack-relative-relocs"

COMMON_CMAKE=(
  -G Ninja
  -DCMAKE_C_COMPILER="$CC_BIN"
  -DCMAKE_INSTALL_PREFIX=/usr
  -DCMAKE_INSTALL_LIBDIR=lib/aarch64-linux-gnu
  -DZLIB_COMPAT=ON
  -DZLIB_ENABLE_TESTS=ON
  -DWITH_GTEST=OFF
  -DWITH_NATIVE_INSTRUCTIONS=OFF
  -DWITH_OPTIM=ON
  -DWITH_ACLE=ON
  -DWITH_NEON=ON
)

log "=== 4. Pass 1 — IR-PGO instrumented build + ctest + rich deflate/inflate/crc32/adler32 training ==="
PGO_DIR="${WORK_DIR}/pgo_data"
B1_DIR="${WORK_DIR}/build_pgo1"
rm -rf "$PGO_DIR" "$B1_DIR"
mkdir -p "$PGO_DIR" "$B1_DIR"

cmake -S "$SRC_DIR" -B "$B1_DIR" "${COMMON_CMAKE[@]}" \
  -DBUILD_SHARED_LIBS=ON \
  -DCMAKE_C_FLAGS="${BASE_CFLAGS} -fprofile-generate=${PGO_DIR}" \
  -DCMAKE_SHARED_LINKER_FLAGS="${BASE_LDFLAGS} -fprofile-generate=${PGO_DIR}" \
  -DCMAKE_EXE_LINKER_FLAGS="${BASE_LDFLAGS} -fprofile-generate=${PGO_DIR}"
cmake --build "$B1_DIR" -j"$JOBS"

LLVM_PROFILE_FILE="${PGO_DIR}/ctest_%p_%m.profraw" ctest --test-dir "$B1_DIR" --output-on-failure -j"$JOBS"

# Rich PGO workload exercising levels 1/3/6/9 deflate, inflate, crc32, adler32
LLVM_PROFILE_FILE="${PGO_DIR}/train_%p_%m.profraw" LD_LIBRARY_PATH="$B1_DIR" python3 - << 'PYTRAIN'
import gzip, zlib
text_chunk = (b"LMDE 7 ARM64 Raspberry Pi 5 Cortex-A76 Btrfs zstd Cinnamon Firefox Mesa " * 12000)
bin_chunk = bytes((i * 131 + 17) & 0xFF for i in range(512 * 1024))
for payload in (text_chunk, bin_chunk, text_chunk[:200000] + bin_chunk[:200000]):
    for lvl in (1, 3, 6, 9):
        c = zlib.compress(payload, lvl)
        assert zlib.decompress(c) == payload
    g = gzip.compress(payload, compresslevel=6)
    assert gzip.decompress(g) == payload
    for _ in range(12):
        zlib.crc32(payload)
        zlib.adler32(payload)
print("PGO training workload completed cleanly.")
PYTRAIN

"$PROFDATA_BIN" merge -output "${PGO_DIR}/merged.profdata" "${PGO_DIR}"/*.profraw
test -s "${PGO_DIR}/merged.profdata"
log "Merged PGO profile: $(ls -lh "${PGO_DIR}/merged.profdata")"

log "=== 5. Pass 2 — Final Clang-22 + LLD-22 + FullLTO + PGO shared libz.so.1 + ctest ==="
B2_DIR="${WORK_DIR}/build_final"
STAGE_SHARED="${WORK_DIR}/stage_shared"
rm -rf "$B2_DIR" "$STAGE_SHARED"
mkdir -p "$B2_DIR" "$STAGE_SHARED"

cmake -S "$SRC_DIR" -B "$B2_DIR" "${COMMON_CMAKE[@]}" \
  -DBUILD_SHARED_LIBS=ON \
  -DCMAKE_C_FLAGS="${BASE_CFLAGS} -flto=full -fprofile-use=${PGO_DIR}/merged.profdata -Wno-profile-instr-unprofiled -Wno-profile-instr-out-of-date" \
  -DCMAKE_SHARED_LINKER_FLAGS="${BASE_LDFLAGS} -flto=full -Wl,--lto-O3 -Wl,-plugin-opt=mcpu=cortex-a76 -fprofile-use=${PGO_DIR}/merged.profdata" \
  -DCMAKE_EXE_LINKER_FLAGS="${BASE_LDFLAGS} -flto=full -Wl,--lto-O3 -Wl,-plugin-opt=mcpu=cortex-a76 -fprofile-use=${PGO_DIR}/merged.profdata"
cmake --build "$B2_DIR" -j"$JOBS"
ctest --test-dir "$B2_DIR" --output-on-failure -j"$JOBS"
DESTDIR="$STAGE_SHARED" cmake --install "$B2_DIR"

log "=== 6. Static libz.a (non-LTO, 100% GCC/Clang linkable for zlib1g-dev) ==="
BSTATIC_DIR="${WORK_DIR}/build_static"
STAGE_STATIC="${WORK_DIR}/stage_static"
rm -rf "$BSTATIC_DIR" "$STAGE_STATIC"
cmake -S "$SRC_DIR" -B "$BSTATIC_DIR" "${COMMON_CMAKE[@]}" \
  -DZLIB_ENABLE_TESTS=OFF \
  -DBUILD_SHARED_LIBS=OFF \
  -DCMAKE_C_FLAGS="${BASE_CFLAGS} -fPIC -fprofile-use=${PGO_DIR}/merged.profdata -Wno-profile-instr-unprofiled -Wno-profile-instr-out-of-date"
cmake --build "$BSTATIC_DIR" -j"$JOBS"
DESTDIR="$STAGE_STATIC" cmake --install "$BSTATIC_DIR"

log "=== 7. Packaging zlib1g & zlib1g-dev (${TARGET_VER}) ==="
PKG_RT="${WORK_DIR}/pkg_zlib1g"
PKG_DEV="${WORK_DIR}/pkg_zlib1g_dev"
rm -rf "$PKG_RT" "$PKG_DEV"
mkdir -p "${PKG_RT}/DEBIAN" "${PKG_RT}/usr/lib/aarch64-linux-gnu" "${PKG_RT}/usr/share/doc/zlib1g"
mkdir -p "${PKG_DEV}/DEBIAN" "${PKG_DEV}/usr/lib/aarch64-linux-gnu/pkgconfig" "${PKG_DEV}/usr/include" "${PKG_DEV}/usr/share/doc/zlib1g-dev"

# Runtime libz.so.1
BUILT_SO="$(find "${STAGE_SHARED}/usr/lib/aarch64-linux-gnu" -maxdepth 1 -type f -name 'libz.so.1.*' | head -n 1)"
test -f "$BUILT_SO"
BUILT_SO_NAME="$(basename "$BUILT_SO")"
cp -a "$BUILT_SO" "${PKG_RT}/usr/lib/aarch64-linux-gnu/${BUILT_SO_NAME}"
strip --strip-unneeded "${PKG_RT}/usr/lib/aarch64-linux-gnu/${BUILT_SO_NAME}"
ln -sf "${BUILT_SO_NAME}" "${PKG_RT}/usr/lib/aarch64-linux-gnu/libz.so.1"
cp -f "${SRC_DIR}/LICENSE.md" "${PKG_RT}/usr/share/doc/zlib1g/copyright"

# Preserve stock Debian shlibs, symbols & triggers so reverse-dep dpkg metadata stays 100% intact!
for meta in shlibs symbols triggers; do
  [[ -f "${STOCK_DIR}/ctrl_rt/${meta}" ]] && cp -f "${STOCK_DIR}/ctrl_rt/${meta}" "${PKG_RT}/DEBIAN/${meta}"
done

INST_KB_RT="$(du -sk "${PKG_RT}/usr" | awk '{print $1}')"
cat << EOF > "${PKG_RT}/DEBIAN/control"
Package: zlib1g
Source: zlib
Version: ${TARGET_VER}
Architecture: arm64
Multi-Arch: same
Maintainer: LMDE ARM64 Project <https://github.com/GamingTux/lmde-arm64>
Installed-Size: ${INST_KB_RT}
Depends: libc6 (>= 2.17)
Breaks: libxml2 (<< 2.7.6.dfsg-2), texlive-binaries (<< 2009-12)
Conflicts: zlib1 (<= 1:1.0.4-7)
Section: libs
Priority: optional
Homepage: https://github.com/zlib-ng/zlib-ng
Description: compression library - runtime (zlib-ng ${ZLIB_NG_TAG} Cortex-A76 compat)
 Drop-in ABI-compatible zlib-ng ${ZLIB_NG_TAG} (--zlib-compat) compiled with
 Clang-22 + LLD-22 + FullLTO + 2-Pass PGO + ARMv8.2-A CRC32/PMULL/NEON
 specifically for Raspberry Pi 5 (BCM2712 Cortex-A76, 16KB pages).
EOF

# Dev package
cp -a "${STAGE_SHARED}/usr/include/"*.h "${PKG_DEV}/usr/include/"
cp -a "${STAGE_STATIC}/usr/lib/aarch64-linux-gnu/libz.a" "${PKG_DEV}/usr/lib/aarch64-linux-gnu/"
ln -sf "libz.so.1" "${PKG_DEV}/usr/lib/aarch64-linux-gnu/libz.so"
if [[ -f "${STAGE_SHARED}/usr/lib/aarch64-linux-gnu/pkgconfig/zlib.pc" ]]; then
  cp -a "${STAGE_SHARED}/usr/lib/aarch64-linux-gnu/pkgconfig/zlib.pc" "${PKG_DEV}/usr/lib/aarch64-linux-gnu/pkgconfig/"
fi
cp -f "${SRC_DIR}/LICENSE.md" "${PKG_DEV}/usr/share/doc/zlib1g-dev/copyright"

INST_KB_DEV="$(du -sk "${PKG_DEV}/usr" | awk '{print $1}')"
cat << EOF > "${PKG_DEV}/DEBIAN/control"
Package: zlib1g-dev
Source: zlib
Version: ${TARGET_VER}
Architecture: arm64
Multi-Arch: same
Maintainer: LMDE ARM64 Project <https://github.com/GamingTux/lmde-arm64>
Installed-Size: ${INST_KB_DEV}
Depends: zlib1g (= ${TARGET_VER}), libc6-dev | libc-dev
Provides: libz-dev
Conflicts: zlib1-dev
Section: libdevel
Priority: optional
Homepage: https://github.com/zlib-ng/zlib-ng
Description: compression library - development (zlib-ng ${ZLIB_NG_TAG} Cortex-A76 compat)
 Development headers and non-LTO static library for LMDE 7 ARM64 Pi 5 zlib-ng.
EOF

OUT_RT_DEB="${OUT_DIR}/zlib1g_${TARGET_VER}_arm64.deb"
OUT_DEV_DEB="${OUT_DIR}/zlib1g-dev_${TARGET_VER}_arm64.deb"
dpkg-deb -Zxz -z9 -Sextreme --uniform-compression --threads-max="$JOBS" --root-owner-group -b "$PKG_RT" "$OUT_RT_DEB"
dpkg-deb -Zxz -z9 -Sextreme --uniform-compression --threads-max="$JOBS" --root-owner-group -b "$PKG_DEV" "$OUT_DEV_DEB"

log "=== 8. Running strict 4-Gate ABI, ELF, Smoke & A/B Speed Verification ==="
python3 "${REPO_DIR}/scripts/verify-zlib-ng-deb.py" "$OUT_RT_DEB" "$STOCK_ZLIB_DEB"

(cd "$OUT_DIR" && sha256sum "$(basename "$OUT_RT_DEB")" "$(basename "$OUT_DEV_DEB")" > SHA256SUMS.txt)
printf '%s\n' "$TARGET_VER" > "${OUT_DIR}/pkg_ver.txt"
printf '%s\n' "$ZLIB_NG_TAG" > "${OUT_DIR}/zlib_ng_tag.txt"
ls -lh "$OUT_DIR"
log "SUCCESS: Built & verified zlib-ng ${ZLIB_NG_TAG} (${TARGET_VER})!"
