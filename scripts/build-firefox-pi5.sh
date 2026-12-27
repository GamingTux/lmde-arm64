#!/usr/bin/env bash
# ==============================================================================
# LMDE 7 ARM64 (Raspberry Pi 5 / BCM2712 Cortex-A76, 16KB pages)
# Firefox Cross-LTO + 2-Pass PGO + Jarlog Builder (runs inside debian:trixie)
#
# Preserves Raspberry Pi OS's 2 Widevine EME patches verbatim while upgrading
# compilation from stock RPi OS (Clang 19, -O2, no LTO, no PGO, ARMv8.0-A,
# PAC/BTI NOPs) to matched LLVM-22 Clang + rustc-web Cross-ThinLTO + 2-Pass PGO
# + Jarlog + -O3 + -mcpu=cortex-a76+crypto + Rust target-cpu=cortex-a76 +
# --enable-rust-simd + -mbranch-protection=none + RELR + 16KB PT_LOAD alignment.
#
# Modes:
#   build-firefox-pi5.sh pgo-train   (Job 1: instrumented build + PGO/Jarlog)
#   build-firefox-pi5.sh build-deb   (Job 2: final PGO+ThinLTO .deb build)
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

WORK_DIR="/work"
OUT_DIR="${WORK_DIR}/out"
PGO_IN_DIR="${WORK_DIR}/pgo-in"
PGO_READY_DIR="${WORK_DIR}/pgo-ready"
SRC_PARENT="${WORK_DIR}/src"
REPO_DIR="/repo"

MOZ_PARALLEL_BUILD="${MOZ_PARALLEL_BUILD:-$(nproc)}"
CARGO_BUILD_JOBS="${CARGO_BUILD_JOBS:-$(nproc)}"
CARGO_PROFILE_RELEASE_DEBUG="${CARGO_PROFILE_RELEASE_DEBUG:-0}"
RUSTC_OPT_LEVEL="${RUSTC_OPT_LEVEL:-3}"
THINLTO_JOBS="${THINLTO_JOBS:-4}"
SP3_ITERATIONS="${SP3_ITERATIONS:-10}"
LTO_MODE="${LTO_MODE:-thin}"
PKG_VER_SUFFIX="${PKG_VER_SUFFIX:-+c0pi5}"
PINNED_SRC_VER="${PINNED_SRC_VER:-}"

export MOZ_PARALLEL_BUILD CARGO_BUILD_JOBS CARGO_PROFILE_RELEASE_DEBUG RUSTC_OPT_LEVEL
export DPKG_DEB_THREADS_MAX="${MOZ_PARALLEL_BUILD}"
# Maximize .deb compression (-Zxz -z9 -Sextreme --uniform-compression) to save GitHub storage
export DEB_BUILD_OPTIONS="nocheck noddebs parallel=${MOZ_PARALLEL_BUILD}"
# Prevent Cargo from ignoring Firefox's internal RUSTFLAGS (Cross-LTO / bitcode)
unset CARGO_ENCODED_RUSTFLAGS CARGO_TARGET_AARCH64_UNKNOWN_LINUX_GNU_RUSTFLAGS RUSTFLAGS

mkdir -p "$OUT_DIR" "$PGO_READY_DIR" "$SRC_PARENT"

log() {
  echo "[$(date -u +%H:%M:%S)] [ff-pi5:${MODE}] $*"
}

log "=== 1. Configuring Debian Trixie + Raspberry Pi OS APT sources ==="
rm -f /etc/apt/sources.list.d/debian.sources /etc/apt/sources.list
cat << 'EOF' > /etc/apt/sources.list.d/lmde-firefox.list
deb [trusted=yes] http://archive.raspberrypi.com/debian trixie main
deb-src [trusted=yes] http://archive.raspberrypi.com/debian trixie main
deb http://deb.debian.org/debian trixie main contrib non-free non-free-firmware
deb-src http://deb.debian.org/debian trixie main contrib non-free non-free-firmware
deb http://deb.debian.org/debian-security trixie-security main contrib non-free non-free-firmware
deb-src http://deb.debian.org/debian-security trixie-security main contrib non-free non-free-firmware
deb http://deb.debian.org/debian trixie-updates main contrib non-free non-free-firmware
deb-src http://deb.debian.org/debian trixie-updates main contrib non-free non-free-firmware
deb http://deb.debian.org/debian trixie-backports main contrib non-free non-free-firmware
deb-src http://deb.debian.org/debian trixie-backports main contrib non-free non-free-firmware
EOF

cat << 'EOF' > /etc/apt/preferences.d/rpi-firefox.pref
Package: firefox*
Pin: origin "archive.raspberrypi.com"
Pin-Priority: 990
EOF

apt-get update
apt-get install -y --no-install-recommends \
  build-essential devscripts dpkg-dev debhelper fakeroot \
  ca-certificates curl gnupg git zstd tar xz-utils unzip zip \
  python3 binutils sed \
  xvfb dbus xauth libgl1 libegl1 libgles2 libgl1-mesa-dri libglx-mesa0 libegl-mesa0 libavcodec61 fonts-dejavu-core

log "=== 2. Installing Firefox build-deps + matched Rust/LLVM toolchain ==="
# Run build-dep FIRST so versioned wasm32/llvm packages installed next cleanly replace defaults
apt-get build-dep -y firefox

# rustc, cargo, cbindgen are commented out in RPi debian/control -> install explicitly!
apt-get install -y --no-install-recommends rustc-web cargo-web cbindgen-web

RUST_LLVM_VER="$(rustc -vV | awk '/^LLVM version:/ {print $3}')"
RUST_LLVM_MAJOR="${RUST_LLVM_VER%%.*}"
log "Installed $(rustc --version) | cbindgen=$(cbindgen --version) | Rust LLVM=${RUST_LLVM_VER} (major=${RUST_LLVM_MAJOR})"

install_llvm_major() {
  local N="$1"
  local PKGS=(
    "clang-${N}" "lld-${N}" "llvm-${N}" "llvm-${N}-dev" "libclang-${N}-dev"
    "libclang-rt-${N}-dev" "libc++-${N}-dev-wasm32" "libclang-rt-${N}-dev-wasm32" "wasi-libc"
  )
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

LLVM_MATCHED=0
if [[ -n "$RUST_LLVM_MAJOR" ]] && install_llvm_major "$RUST_LLVM_MAJOR"; then
  LLVM_MAJOR="$RUST_LLVM_MAJOR"
  LLVM_MATCHED=1
else
  if apt-cache show clang-22 >/dev/null 2>&1; then
    LLVM_MAJOR=22
    install_llvm_major 22 || true
  else
    LLVM_MAJOR="$(clang --version | sed -nE 's/.*clang version ([0-9]+)\..*/\1/p' | head -n1)"
  fi
fi

CC_BIN="/usr/bin/clang-${LLVM_MAJOR}"
CXX_BIN="/usr/bin/clang++-${LLVM_MAJOR}"
LLD_BIN="/usr/bin/ld.lld-${LLVM_MAJOR}"
PROFDATA_BIN="/usr/bin/llvm-profdata-${LLVM_MAJOR}"
LIBCLANG_DIR="/usr/lib/llvm-${LLVM_MAJOR}/lib"

CLANG_MAJOR="$("$CC_BIN" --version | sed -nE 's/.*clang version ([0-9]+)\..*/\1/p' | head -n1)"
LLD_MAJOR="$("$LLD_BIN" --version | sed -nE 's/.*LLD ([0-9]+)\..*/\1/p' | head -n1)"

# Symlink matching LLVM tools into /usr/local/bin (first in PATH) so neither ld.lld-19,
# wasm-ld-19, nor llvm-objdump-19 can ever leak in, and --enable-linker=lld always picks lld-${LLVM_MAJOR}!
for tool in ld.lld wasm-ld llvm-profdata llvm-ar llvm-nm llvm-ranlib llvm-objdump llvm-readelf; do
  if [[ -x "/usr/bin/${tool}-${LLVM_MAJOR}" ]]; then
    ln -sf "/usr/bin/${tool}-${LLVM_MAJOR}" "/usr/local/bin/${tool}"
  fi
done

if [[ "$LLVM_MATCHED" -eq 1 && "$CLANG_MAJOR" == "$RUST_LLVM_MAJOR" && "$LLD_MAJOR" == "$RUST_LLVM_MAJOR" && -e "${LIBCLANG_DIR}/libclang.so" ]]; then
  DETECTED_PGO_SUFFIX="=cross"
  DETECTED_LTO_OPT="thin,cross"
  unset DEBIAN_RUST_LTO
  log "Matched LLVM ${LLVM_MAJOR} <-> Rust LLVM ${RUST_LLVM_MAJOR}: Cross-LTO + Cross-PGO ENABLED!"
else
  DETECTED_PGO_SUFFIX=""
  DETECTED_LTO_OPT="thin"
  export DEBIAN_RUST_LTO="-Clto=thin"
  log "LLVM mismatch (rustc=${RUST_LLVM_MAJOR}, clang=${CLANG_MAJOR}, lld=${LLD_MAJOR}) -> fallback to C++-only PGO + non-cross ThinLTO"
fi

# In Job 2, honor Job 1's recorded pgo_mode.txt so profile-generate and profile-use ALWAYS match!
PGO_SUFFIX="$DETECTED_PGO_SUFFIX"
LTO_OPT="$DETECTED_LTO_OPT"
if [[ "$MODE" == "build-deb" && -f "${PGO_IN_DIR}/pgo_mode.txt" ]]; then
  JOB1_MODE="$(tr -d '[:space:]' < "${PGO_IN_DIR}/pgo_mode.txt")"
  if [[ "$JOB1_MODE" == "cross" && "$DETECTED_PGO_SUFFIX" == "=cross" ]]; then
    PGO_SUFFIX="=cross"
    LTO_OPT="thin,cross"
  else
    PGO_SUFFIX=""
    LTO_OPT="thin"
    export DEBIAN_RUST_LTO="-Clto=thin"
  fi
  log "Job 1 PGO mode='${JOB1_MODE}' -> Job 2 using PGO_SUFFIX='${PGO_SUFFIX}', LTO_OPT='${LTO_OPT}'"
fi

# CRITICAL: In Job 1 (pgo-train), --enable-lto is intentionally omitted, which makes
# Firefox's rust.configure set RUST_LTO_ELIGIBLE=True -> Full Fat single-threaded Rust LTO (-Clto)
# on top of PGO instrumentation! Disable Rust LTO in Job 1 only (saves 6-10 GB RAM & ~25 min;
# Debian's patch keeps -C profile-generate intact!).
if [[ "$MODE" == "pgo-train" ]]; then
  export DEBIAN_RUST_LTO="-Clto=off"
  log "Job 1 (pgo-train): set DEBIAN_RUST_LTO=-Clto=off (avoids Fat Rust LTO OOM during instrumentation)"
fi

export CC="$CC_BIN"
export CXX="$CXX_BIN"
export WASM_CC="$CC_BIN"
export WASM_CXX="$CXX_BIN"
export AR="/usr/bin/llvm-ar-${LLVM_MAJOR}"
export NM="/usr/bin/llvm-nm-${LLVM_MAJOR}"
export RANLIB="/usr/bin/llvm-ranlib-${LLVM_MAJOR}"
export LLVM_PROFDATA="$PROFDATA_BIN"
export PATH="/usr/local/bin:${PATH}"

WASI_TARGET="wasm32-wasi"
[[ "${CLANG_MAJOR:-0}" -ge 22 ]] && WASI_TARGET="wasm32-wasip1"
WASM_SANDBOX_OK=0
if printf '#include <cstring>\nint main(){return 0;}\n' \
    | "$CXX_BIN" --target="$WASI_TARGET" -x c++ - -o /tmp/wasi-probe.wasm 2>/dev/null; then
  rm -f /tmp/wasi-probe.wasm
  WASM_SANDBOX_OK=1
  log "WASI RLBox C++ compile+link probe OK (${WASI_TARGET})"
else
  rm -f /tmp/wasi-probe.wasm
  log "WARNING: WASI C++ link probe failed (${WASI_TARGET}) -> adding --without-wasm-sandboxed-libraries"
fi

log "=== 3. Fetching Raspberry Pi OS Firefox source package ==="
rm -rf "${SRC_PARENT:?}"/*
cd "$SRC_PARENT"
if [[ -n "$PINNED_SRC_VER" ]]; then
  apt-get -o APT::Sandbox::User=root source "firefox=${PINNED_SRC_VER}"
else
  apt-get -o APT::Sandbox::User=root source firefox
fi
# Immediately delete ~860 MiB of source tarballs to keep /mnt disk lean!
rm -f "${SRC_PARENT}"/*.tar.* "${SRC_PARENT}"/*.dsc

SRC_DIR="$(find "$SRC_PARENT" -maxdepth 1 -mindepth 1 -type d -name 'firefox-*' | head -n 1)"
if [[ -z "$SRC_DIR" || ! -f "${SRC_DIR}/debian/rules" ]]; then
  echo "ERROR: Could not locate unpacked Firefox source tree in ${SRC_PARENT}" >&2
  exit 1
fi
cd "$SRC_DIR"
SRC_VER="$(dpkg-parsechangelog -S Version)"
log "Unpacked Firefox source: ${SRC_DIR} (version=${SRC_VER})"

# Verify BOTH Raspberry Pi OS Widevine patches are intact!
grep -q "0001-Enable-widevine-EME" debian/patches/series || { echo "ERROR: RPi Widevine patch 0001 missing from series!"; exit 1; }
grep -q "0002-Add-search-for-system-installed-widevine" debian/patches/series || { echo "ERROR: RPi Widevine patch 0002 missing from series!"; exit 1; }
grep -q "/opt/WidevineCdm/gmp-widevinecdm/latest" toolkit/mozapps/extensions/internal/GMPProvider.sys.mjs || { echo "ERROR: Widevine patch 0002 not applied in source tree!"; exit 1; }
log "Verified RPi OS Widevine patches 0001 + 0002 are applied and intact."

# Decompress PGO + Jarlog inputs for Job 2 BEFORE patching mozconfig (configure requires existing abs paths!)
if [[ "$MODE" == "build-deb" ]]; then
  zstd -dc "${PGO_IN_DIR}/merged.profdata.zst" > "${PGO_READY_DIR}/merged.profdata"
  zstd -dc "${PGO_IN_DIR}/en-US.log.zst" > "${PGO_READY_DIR}/en-US.log"
  test -s "${PGO_READY_DIR}/merged.profdata"
  test -s "${PGO_READY_DIR}/en-US.log"
  log "Decompressed PGO inputs: $(ls -lh "${PGO_READY_DIR}/merged.profdata" "${PGO_READY_DIR}/en-US.log" | tr '\n' ' ')"
fi

# Probe Clang-22 + LLD-22 support for PGO Hot/Cold Machine Function Splitting (SMF),
# Ext-TSP basic-block placement, keep-text-section-prefix & safe ICF in LTO mode!
SMF_OK=0
EXTTSP_OK=0
ICF_OK=0
if [[ "$MODE" == "build-deb" ]]; then
  PROBE_DIR="$(mktemp -d /tmp/ff-flag-probe-XXXXXX)"
  cat << 'EOF' > "${PROBE_DIR}/p.c"
#include <stdio.h>
int hot(int n) { int s = 0; for (int i = 0; i < n; i++) s += i; return s; }
int main(void) { printf("%d\n", hot(100)); return 0; }
EOF
  if "clang-${LLVM_MAJOR}" -O3 -mcpu=cortex-a76+crypto -flto=thin -fuse-ld="lld-${LLVM_MAJOR}" \
       -fsplit-machine-functions -Wl,-mllvm,-split-machine-functions -Wl,-z,keep-text-section-prefix \
       "${PROBE_DIR}/p.c" -o "${PROBE_DIR}/p_smf" >/dev/null 2>&1 && [[ -x "${PROBE_DIR}/p_smf" ]]; then
    SMF_OK=1
  fi
  if "clang-${LLVM_MAJOR}" -O3 -mcpu=cortex-a76+crypto -flto=thin -fuse-ld="lld-${LLVM_MAJOR}" \
       -mllvm -enable-ext-tsp-block-placement=1 -Wl,-mllvm,-enable-ext-tsp-block-placement=1 \
       "${PROBE_DIR}/p.c" -o "${PROBE_DIR}/p_tsp" >/dev/null 2>&1 && [[ -x "${PROBE_DIR}/p_tsp" ]]; then
    EXTTSP_OK=1
  fi
  if "clang-${LLVM_MAJOR}" -O3 -mcpu=cortex-a76+crypto -flto=thin -fuse-ld="lld-${LLVM_MAJOR}" \
       -Wl,--icf=safe "${PROBE_DIR}/p.c" -o "${PROBE_DIR}/p_icf" >/dev/null 2>&1 && [[ -x "${PROBE_DIR}/p_icf" ]]; then
    ICF_OK=1
  fi
  rm -rf "$PROBE_DIR"
  log "Clang-${LLVM_MAJOR}+LLD-${LLVM_MAJOR} v2 layout probes: SMF=${SMF_OK} EXTTSP=${EXTTSP_OK} ICF_SAFE=${ICF_OK} LTO_MODE=${LTO_MODE} THINLTO_JOBS=${THINLTO_JOBS}"
fi

# Adjust LTO_OPT if full LTO was requested (keep ,cross suffix if Rust/Clang LLVM matched)
if [[ "$LTO_MODE" == "full" ]]; then
  if [[ "$LTO_OPT" == *"cross"* ]]; then
    LTO_OPT="full,cross"
  else
    LTO_OPT="full"
  fi
fi

log "=== 4. Applying surgical Cortex-A76 + PGO/LTO v2 patches to debian/rules & browser.mozconfig.in ==="
python3 - \
  "$MODE" \
  "$LLVM_MAJOR" \
  "$LIBCLANG_DIR" \
  "$PGO_SUFFIX" \
  "$LTO_OPT" \
  "$THINLTO_JOBS" \
  "$WASM_SANDBOX_OK" \
  "${PGO_READY_DIR}/merged.profdata" \
  "${PGO_READY_DIR}/en-US.log" \
  "$SMF_OK" \
  "$EXTTSP_OK" \
  "$ICF_OK" << 'PYPATCH'
import pathlib, re, sys

(
    mode, llvm_maj, libclang_dir, pgo_suf, lto_opt, thin_jobs, wasm_ok,
    prof_path, jarlog_path, smf_ok, exttsp_ok, icf_ok
) = sys.argv[1:13]
wasm_ok = (wasm_ok == "1")
smf_ok = (smf_ok == "1")
exttsp_ok = (exttsp_ok == "1")
icf_ok = (icf_ok == "1")

# --- Patch debian/rules ---
rules_p = pathlib.Path("debian/rules")
rules = rules_p.read_text(encoding="utf-8")

# 1. Strip -g, -O2, -mbranch-protection=standard from dpkg-buildflags
old_bf = 'DEB_CFLAGS_MAINT_STRIP="-g" DEB_CXXFLAGS_MAINT_STRIP="-g"'
new_bf = 'DEB_CFLAGS_MAINT_STRIP="-g -O2 -mbranch-protection=standard" DEB_CXXFLAGS_MAINT_STRIP="-g -O2 -mbranch-protection=standard"'
assert old_bf in rules, "Anchor 1 (dpkg_buildflags) not found in debian/rules"
rules = rules.replace(old_bf, new_bf, 1)

# 2. Always disable debug symbols on arm64 (cuts disk 40GB->10GB, link RAM >50%, skips dh_dwz at line 320!)
old_dbg = "ifneq (64,$(DEB_BUILD_ARCH_BITS))\n\tCONFIGURE_FLAGS += --disable-debug-symbols\nendif"
new_dbg = "CONFIGURE_FLAGS += --disable-debug-symbols"
assert old_dbg in rules, "Anchor 2 (--disable-debug-symbols) not found in debian/rules"
rules = rules.replace(old_dbg, new_dbg, 1)

# 3. Inject Cortex-A76 + RELR + 16KB + -fno-semantic-interposition + -Bsymbolic-non-weak-functions
#    + v2 PGO Hot/Cold Machine Function Splitting (SMF) + Ext-TSP + keep-text-section-prefix + --icf=safe!
old_stats = "LDFLAGS += -Wl,--stats"
lto_ld_parts = []
extra_c_parts = []
if mode == "build-deb":
    lto_ld_parts.extend(["-Wl,--lto-O3", "-Wl,-plugin-opt=mcpu=cortex-a76"])
    if not lto_opt.startswith("full"):
        lto_ld_parts.append(f"-Wl,--thinlto-jobs={thin_jobs}")
    if icf_ok:
        lto_ld_parts.append("-Wl,--icf=safe")
    if smf_ok:
        extra_c_parts.append("-fsplit-machine-functions")
        lto_ld_parts.extend(["-Wl,-mllvm,-split-machine-functions", "-Wl,-z,keep-text-section-prefix"])
    if exttsp_ok:
        extra_c_parts.append("-mllvm -enable-ext-tsp-block-placement=1")
        lto_ld_parts.append("-Wl,-mllvm,-enable-ext-tsp-block-placement=1")

lto_ld_line = f"LDFLAGS += {' '.join(lto_ld_parts)}\n" if lto_ld_parts else ""
extra_c_str = (" " + " ".join(extra_c_parts)) if extra_c_parts else ""
pi5_block = f"""LDFLAGS += -Wl,--stats
LDFLAGS += -Wl,-z,relro -Wl,-z,now -Wl,-z,pack-relative-relocs -Wl,-z,max-page-size=16384 -Wl,-z,common-page-size=16384
ifneq (,$(findstring clang,$(CC)))
LDFLAGS += -Wl,-Bsymbolic-non-weak-functions
{lto_ld_line}PI5_C_FLAGS := -O3 -mcpu=cortex-a76+crypto -mtune=cortex-a76 -mbranch-protection=none -mno-outline-atomics -fno-semantic-interposition{extra_c_str}
else
PI5_C_FLAGS := -O3 -mcpu=cortex-a76+crypto -mtune=cortex-a76 -mbranch-protection=none -mno-outline-atomics -fno-semantic-interposition --param l1-cache-size=64 --param l1-cache-line-size=64 --param l2-cache-size=512
endif
CFLAGS += $(PI5_C_FLAGS)
CXXFLAGS += $(PI5_C_FLAGS)"""
assert old_stats in rules, "Anchor 3 (LDFLAGS += -Wl,--stats) not found in debian/rules"
rules = rules.replace(old_stats, pi5_block, 1)

# 4. Add -C target-cpu=cortex-a76 to RUSTFLAGS (line 160 uses '=' unconditionally)
old_rf = "RUSTFLAGS = --remap-path-prefix=$(CURDIR)=."
new_rf = "RUSTFLAGS = --remap-path-prefix=$(CURDIR)=. -C target-cpu=cortex-a76"
assert old_rf in rules, "Anchor 4 (RUSTFLAGS) not found in debian/rules"
rules = rules.replace(old_rf, new_rf, 1)

# 5. Remove hardcoded ASFLAGS="-g"
assert '\tASFLAGS="-g" \\\n' in rules, "Anchor 5 (ASFLAGS=-g) not found in debian/rules"
rules = rules.replace('\tASFLAGS="-g" \\\n', "", 1)

# 6. Prevent debian/control regeneration on dch +c0pi5 (avoids DIST=unknown wipe)
rules = rules.replace("\tdebian/rules debian/control TESTDIR=\n", "\t# LMDE: skip debian/control regen\n", 1)
old_gen = "install binary binary-arch binary-indep: $(filter-out %.pc,$(GENERATED_FILES))"
new_gen = "install binary binary-arch binary-indep: $(filter-out %.pc debian/control,$(GENERATED_FILES))"
assert old_gen in rules, "Anchor 6 (GENERATED_FILES) not found in debian/rules"
rules = rules.replace(old_gen, new_gen, 1)

rules_p.write_text(rules, encoding="utf-8")

# --- Patch debian/browser.mozconfig.in ---
# NOTE: NEVER put the substring "system-" anywhere in added lines or comments (breaks configure-check awk!)
moz_p = pathlib.Path("debian/browser.mozconfig.in")
moz = moz_p.read_text(encoding="utf-8").rstrip() + "\n\n"
extra = [
    "# --- LMDE 7 ARM64 Pi 5 (BCM2712 Cortex-A76, 16KB pages) ---",
    'ac_add_options --enable-optimize="-O3"',
    "ac_add_options --enable-rust-simd",
    f"ac_add_options --enable-linker=lld",
    f"ac_add_options --with-libclang-path={libclang_dir}",
    "ac_add_options --disable-elf-hack",
    "ac_add_options --enable-packed-relative-relocs",
    "ac_add_options --disable-tests",
]
if not wasm_ok:
    extra.append("ac_add_options --without-wasm-sandboxed-libraries")

if mode == "pgo-train":
    # Job 1: Profile-generate (Firefox configure automatically disables LTO & sets fastShutdownStage=0!)
    extra.append(f"ac_add_options --enable-profile-generate{pgo_suf}")
else:
    # Job 2: Final PGO + ThinLTO + Jarlog release build
    extra.append(f"ac_add_options --enable-profile-use{pgo_suf}")
    extra.append(f"ac_add_options --enable-lto={lto_opt}")
    extra.append(f"ac_add_options --with-pgo-profile-path={prof_path}")
    extra.append(f"ac_add_options --with-pgo-jarlog={jarlog_path}")

for line in extra:
    assert "system-" not in line, f"Forbidden substring 'system-' in mozconfig line: {line}"

moz_p.write_text(moz + "\n".join(extra) + "\n", encoding="utf-8")
print("Patched debian/rules and debian/browser.mozconfig.in successfully.")
PYPATCH

export DEB_BUILD_OPTIONS="nocheck noddebs parallel=${MOZ_PARALLEL_BUILD}"

if [[ "$MODE" == "pgo-train" ]]; then
  log "=== 5. Building PGO-instrumented Firefox (Job 1) ==="
  debian/rules build-arch

  log "=== 6. Staging packaged Firefox (creates omni.ja & browser/omni.ja for Jarlog!) ==="
  make -C build-browser/browser/installer stage-package

  # Locate or clone official Speedometer 3.1 (verify prebuilt dist/ exists before using in-tree!)
  IN_TREE_SP3="${SRC_DIR}/third_party/webkit/PerformanceTests/Speedometer3"
  if [[ -f "${IN_TREE_SP3}/resources/main.mjs" \
     && -f "${IN_TREE_SP3}/resources/todomvc/architecture-examples/react-complex/dist/index.html" ]]; then
    SP3_DIR="$IN_TREE_SP3"
    log "Using verified prebuilt in-tree Speedometer 3 at ${SP3_DIR}"
  else
    SP3_DIR="${WORK_DIR}/speedometer-3.1"
    rm -rf "$SP3_DIR"
    git clone --depth 1 --branch release/3.1 https://github.com/WebKit/Speedometer.git "$SP3_DIR"
    log "Cloned official Speedometer 3.1 to ${SP3_DIR}"
  fi

  log "=== 7. Launching standalone Xvfb (+GLX) + session D-Bus & running PGO + Jarlog training ==="
  Xvfb :99 -screen 0 1920x1080x24 +extension GLX +render -noreset -ac -nolisten tcp >/tmp/xvfb.log 2>&1 &
  XVFB_PID=$!
  DBUS_ADDR="$(dbus-daemon --session --fork --print-address)"
  trap 'kill "$XVFB_PID" 2>/dev/null || true' EXIT

  for _ in $(seq 1 40); do
    [[ -S /tmp/.X11-unix/X99 ]] && break
    sleep 0.25
  done
  [[ -S /tmp/.X11-unix/X99 ]] || { echo "ERROR: Xvfb failed to start"; cat /tmp/xvfb.log || true; exit 1; }

  PGO_TRAIN_OUT="${WORK_DIR}/pgo-train-out"
  rm -rf "$PGO_TRAIN_OUT"
  DISPLAY=:99 DBUS_SESSION_BUS_ADDRESS="$DBUS_ADDR" \
  python3 "${REPO_DIR}/scripts/run-firefox-pgo-train.py" \
    --firefox "${SRC_DIR}/build-browser/dist/firefox/firefox" \
    --sp3-dir "$SP3_DIR" \
    --src-dir "$SRC_DIR" \
    --llvm-profdata "$PROFDATA_BIN" \
    --output-dir "$PGO_TRAIN_OUT" \
    --sp3-iterations "${SP3_ITERATIONS}" \
    --timeout 1200

  log "=== 8. Compressing merged.profdata & en-US.log into /work/out ==="
  zstd -T0 -15 -f "${PGO_TRAIN_OUT}/merged.profdata" -o "${OUT_DIR}/merged.profdata.zst"
  zstd -T0 -15 -f "${PGO_TRAIN_OUT}/en-US.log" -o "${OUT_DIR}/en-US.log.zst"
  printf '%s\n' "$SRC_VER" > "${OUT_DIR}/src_ver.txt"
  if [[ "$PGO_SUFFIX" == "=cross" ]]; then
    printf 'cross\n' > "${OUT_DIR}/pgo_mode.txt"
  else
    printf 'cpp\n' > "${OUT_DIR}/pgo_mode.txt"
  fi
  ls -lh "${OUT_DIR}/"
  log "JOB 1 (pgo-train) COMPLETED SUCCESSFULLY!"
else
  log "=== 5. Bumping changelog version (${SRC_VER} -> ${SRC_VER}${PKG_VER_SUFFIX}) ==="
  export DEBFULLNAME="LMDE ARM64 Pi 5 Builder"
  export DEBEMAIL="builder@lmde-arm64.local"
  dch --force-bad-version --newversion "${SRC_VER}${PKG_VER_SUFFIX}" --distribution trixie \
    "LMDE 7 ARM64 Pi 5 Cortex-A76 optimized build (Clang-${LLVM_MAJOR}, -O3, ThinLTO(${LTO_OPT}), 2-Pass PGO+Jarlog, RELR, 16KB pages, Widevine preserved)."
  # Keep debian/control newer than changelog/rules so make never attempts to regenerate it
  touch debian/control

  log "=== 6. Building final optimized arch-only Firefox .deb (dpkg-buildpackage -B -d -uc -us) ==="
  # Maximize .deb compression (-Zxz -z9 -Sextreme --uniform-compression) to minimize release/repo size
  # MUST use override_dh_builddeb-arch + dh_builddeb -a because dpkg-buildpackage -B builds arch-only!
  if ! grep -q "override_dh_builddeb" debian/rules; then
    printf '\noverride_dh_builddeb-arch:\n\tdh_builddeb -a -- -Zxz -z9 -Sextreme --uniform-compression --threads-max=%s\n' "${MOZ_PARALLEL_BUILD}" >> debian/rules
  fi
  dpkg-buildpackage -B -d -uc -us

  DEB_OUT="$(find "$SRC_PARENT" -maxdepth 1 -name "firefox_*${PKG_VER_SUFFIX}_arm64.deb" | head -n 1)"
  if [[ -z "$DEB_OUT" || ! -f "$DEB_OUT" ]]; then
    echo "ERROR: Expected firefox_*${PKG_VER_SUFFIX}_arm64.deb not found in ${SRC_PARENT}" >&2
    ls -la "$SRC_PARENT"
    exit 1
  fi
  cp -v "$DEB_OUT" "${OUT_DIR}/"
  (cd "$OUT_DIR" && sha256sum "$(basename "$DEB_OUT")" > SHA256SUMS.txt)
  ls -lh "${OUT_DIR}/"
  log "JOB 2 (build-deb) COMPLETED SUCCESSFULLY: $(basename "$DEB_OUT")"
fi
