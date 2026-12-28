#!/usr/bin/env bash
# ==============================================================================
# LMDE 7 ARM64 (Raspberry Pi 5 / BCM2712 Cortex-A76, 16KB pages)
# Firefox v3 ("Königsdisziplin"): Cross-ThinLTO + 3-Pass CS-PGO + Jarlog +
# Post-Link LLVM BOLT-22 (with automatic 10-min ThinLTO fallback to SMF+Ext-TSP+RELR)
#
# Preserves Raspberry Pi OS's 2 Widevine EME patches verbatim while upgrading
# compilation from stock RPi OS (Clang 19, -O2, no LTO, no PGO, ARMv8.0-A,
# PAC/BTI NOPs) to matched LLVM-22 Clang + rustc-web Cross-ThinLTO + 3-Pass CS-PGO
# + Jarlog + -O3 + -mcpu=cortex-a76+crypto + Rust target-cpu=cortex-a76 +
# --enable-rust-simd + -mbranch-protection=none + 16KB PT_LOAD alignment +
# optional Post-Link LLVM BOLT-22 (or SMF + Ext-TSP + DT_RELR fallback).
#
# Modes:
#   build-firefox-pi5.sh pgo-train    (Pass 1: IR-PGO instrumented build + 10x SP3.1/Jarlog)
#   build-firefox-pi5.sh cspgo-train  (Pass 2: ThinLTO + Pass-1 PGO + CS-PGO instrumentation)
#   build-firefox-pi5.sh build-deb    (Pass 3: Final CS-PGO+ThinLTO + optional BOLT-22 .deb)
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
BOLT_SP3_ITERATIONS="${BOLT_SP3_ITERATIONS:-2}"
LTO_MODE="${LTO_MODE:-thin}"
ENABLE_BOLT="${ENABLE_BOLT:-0}"
PKG_VER_SUFFIX="${PKG_VER_SUFFIX:-+c0pi5}"
PINNED_SRC_VER="${PINNED_SRC_VER:-}"

export MOZ_PARALLEL_BUILD CARGO_BUILD_JOBS CARGO_PROFILE_RELEASE_DEBUG RUSTC_OPT_LEVEL
export DPKG_DEB_THREADS_MAX="${MOZ_PARALLEL_BUILD}"
export DEB_BUILD_OPTIONS="nocheck noddebs parallel=${MOZ_PARALLEL_BUILD}"
# Prevent Cargo from ignoring Firefox's internal RUSTFLAGS (Cross-LTO / bitcode)
unset CARGO_ENCODED_RUSTFLAGS CARGO_TARGET_AARCH64_UNKNOWN_LINUX_GNU_RUSTFLAGS RUSTFLAGS

mkdir -p "$OUT_DIR" "$PGO_READY_DIR" "$SRC_PARENT"

log() {
  echo "[$(date -u +%H:%M:%S)] [ff-pi5:${MODE}] $*"
}

start_xvfb_dbus() {
  rm -f /tmp/.X99-lock /tmp/.X11-unix/X99
  Xvfb :99 -screen 0 1920x1080x24 +extension GLX +render -noreset -ac -nolisten tcp >/tmp/xvfb.log 2>&1 &
  XVFB_PID=$!
  DBUS_ADDR="$(dbus-daemon --session --fork --print-address)"
  trap 'kill "${XVFB_PID:-}" 2>/dev/null || true' EXIT
  for _ in $(seq 1 40); do
    [[ -S /tmp/.X11-unix/X99 ]] && break
    sleep 0.25
  done
  [[ -S /tmp/.X11-unix/X99 ]] || { echo "ERROR: Xvfb failed to start"; cat /tmp/xvfb.log || true; exit 1; }
}

locate_sp3_dir() {
  local in_tree="${SRC_DIR}/third_party/webkit/PerformanceTests/Speedometer3"
  if [[ -f "${in_tree}/resources/main.mjs" \
     && -f "${in_tree}/resources/todomvc/architecture-examples/react-complex/dist/index.html" ]]; then
    SP3_DIR="$in_tree"
    log "Using verified prebuilt in-tree Speedometer 3 at ${SP3_DIR}"
  else
    SP3_DIR="${WORK_DIR}/speedometer-3.1"
    if [[ ! -f "${SP3_DIR}/resources/main.mjs" ]]; then
      rm -rf "$SP3_DIR"
      git clone --depth 1 --branch release/3.1 https://github.com/WebKit/Speedometer.git "$SP3_DIR"
    fi
    log "Using official Speedometer 3.1 at ${SP3_DIR}"
  fi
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

log "=== 2. Installing Firefox build-deps + matched Rust/LLVM/BOLT toolchain ==="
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
BOLT_BIN="/usr/bin/llvm-bolt-${LLVM_MAJOR}"
MERGE_FDATA_BIN="/usr/bin/merge-fdata-${LLVM_MAJOR}"
LIBCLANG_DIR="/usr/lib/llvm-${LLVM_MAJOR}/lib"

CLANG_MAJOR="$("$CC_BIN" --version | sed -nE 's/.*clang version ([0-9]+)\..*/\1/p' | head -n1)"
LLD_MAJOR="$("$LLD_BIN" --version | sed -nE 's/.*LLD ([0-9]+)\..*/\1/p' | head -n1)"

for tool in ld.lld wasm-ld llvm-profdata llvm-ar llvm-nm llvm-ranlib llvm-objdump llvm-readelf llvm-bolt merge-fdata; do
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

# Honor Pass-1 recorded pgo_mode.txt in Pass 2 (cspgo-train) and Pass 3 (build-deb)
PGO_SUFFIX="$DETECTED_PGO_SUFFIX"
LTO_OPT="$DETECTED_LTO_OPT"
if [[ "$MODE" != "pgo-train" && -f "${PGO_IN_DIR}/pgo_mode.txt" ]]; then
  JOB1_MODE="$(tr -d '[:space:]' < "${PGO_IN_DIR}/pgo_mode.txt")"
  if [[ "$JOB1_MODE" == "cross" && "$DETECTED_PGO_SUFFIX" == "=cross" ]]; then
    PGO_SUFFIX="=cross"
    LTO_OPT="thin,cross"
  else
    PGO_SUFFIX=""
    LTO_OPT="thin"
    export DEBIAN_RUST_LTO="-Clto=thin"
  fi
  log "Prior PGO mode='${JOB1_MODE}' -> using PGO_SUFFIX='${PGO_SUFFIX}', LTO_OPT='${LTO_OPT}'"
fi

# In Pass 1 (pgo-train), --enable-lto is omitted -> disable Fat Rust LTO to save 6-10 GB RAM & ~25 min.
# In Pass 2 (cspgo-train) and Pass 3 (build-deb), keep Cross-ThinLTO active so CS-PGO instruments post-inlining!
if [[ "$MODE" == "pgo-train" ]]; then
  export DEBIAN_RUST_LTO="-Clto=off"
  log "Pass 1 (pgo-train): set DEBIAN_RUST_LTO=-Clto=off (avoids Fat Rust LTO OOM during Pass-1 instrumentation)"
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

# Decompress PGO + Jarlog inputs for Pass 2 (cspgo-train) and Pass 3 (build-deb)
HAS_CSPGO=0
if [[ "$MODE" == "cspgo-train" || "$MODE" == "build-deb" ]]; then
  zstd -dc "${PGO_IN_DIR}/merged.profdata.zst" > "${PGO_READY_DIR}/merged.profdata"
  zstd -dc "${PGO_IN_DIR}/en-US.log.zst" > "${PGO_READY_DIR}/en-US.log"
  test -s "${PGO_READY_DIR}/merged.profdata"
  test -s "${PGO_READY_DIR}/en-US.log"
  log "Decompressed PGO inputs: $(ls -lh "${PGO_READY_DIR}/merged.profdata" "${PGO_READY_DIR}/en-US.log" | tr '\n' ' ')"

  if [[ "$MODE" == "build-deb" ]]; then
    CS_SHOW="$("$PROFDATA_BIN" show --showcs --topn=5 "${PGO_READY_DIR}/merged.profdata" 2>/dev/null || true)"
    CS_FUNCS="$(printf '%s\n' "$CS_SHOW" | sed -nE 's/^Total functions:\s*([0-9]+).*/\1/p' | head -n1)"
    if [[ "${CS_FUNCS:-0}" -ge 10000 ]]; then
      HAS_CSPGO=1
      log "Detected Context-Sensitive PGO profile (CS functions=${CS_FUNCS}) -> enabling LLD ThinLTO CSIRUse!"
    else
      log "Standard IR-PGO profile (no CS-PGO records, CS functions=${CS_FUNCS:-0})."
    fi
  fi
fi

# Live toolchain probes for Pass 3 (build-deb): SMF, Ext-TSP, ICF, CS-PGO LDFLAG, and BOLT-22!
SMF_OK=0
EXTTSP_OK=0
ICF_OK=0
CSPGO_LD_OK=0
BOLT_READY=0
if [[ "$MODE" == "build-deb" ]]; then
  PROBE_DIR="$(mktemp -d /tmp/ff-flag-probe-XXXXXX)"
  cat << 'EOF' > "${PROBE_DIR}/p.c"
#include <stdio.h>
int hot(int n) { int s = 0; for (int i = 0; i < n; i++) s += i; return s; }
int main(void) { printf("%d\n", hot(100)); return 0; }
EOF
  if "$CC_BIN" -O3 -mcpu=cortex-a76+crypto -flto=thin -fuse-ld=lld \
       -fsplit-machine-functions -Wl,-mllvm,-split-machine-functions -Wl,-z,keep-text-section-prefix \
       "${PROBE_DIR}/p.c" -o "${PROBE_DIR}/p_smf" >/dev/null 2>&1 && [[ -x "${PROBE_DIR}/p_smf" ]]; then
    SMF_OK=1
  fi
  if "$CC_BIN" -O3 -mcpu=cortex-a76+crypto -flto=thin -fuse-ld=lld \
       -Wl,-mllvm,-enable-ext-tsp-block-placement=1 \
       "${PROBE_DIR}/p.c" -o "${PROBE_DIR}/p_tsp" >/dev/null 2>&1 && [[ -x "${PROBE_DIR}/p_tsp" ]]; then
    EXTTSP_OK=1
  fi
  if "$CC_BIN" -O3 -mcpu=cortex-a76+crypto -flto=thin -fuse-ld=lld \
       -Wl,--icf=safe "${PROBE_DIR}/p.c" -o "${PROBE_DIR}/p_icf" >/dev/null 2>&1 && [[ -x "${PROBE_DIR}/p_icf" ]]; then
    ICF_OK=1
  fi
  if [[ "$HAS_CSPGO" -eq 1 ]]; then
    if "$CC_BIN" -O3 -mcpu=cortex-a76+crypto -flto=thin -fuse-ld=lld \
         -Wl,--lto-cs-profile-file="${PGO_READY_DIR}/merged.profdata" \
         "${PROBE_DIR}/p.c" -o "${PROBE_DIR}/p_cs" >/dev/null 2>&1 && [[ -x "${PROBE_DIR}/p_cs" ]]; then
      CSPGO_LD_OK=1
    fi
  fi

  # 5-second live C++ AArch64 .so BOLT-22 sanity probe (verifies libbolt_rt_instr.a, LD_PRELOAD QuickExit
  # _exit(0) flush hook, --split-eh, --plt=hot, --icf=safe, 16KB PT_LOAD, RW GNU_STACK & dlopen!)
  if [[ "$ENABLE_BOLT" == "1" && -x "$BOLT_BIN" && -x "$MERGE_FDATA_BIN" ]]; then
    cat << 'EOF' > "${PROBE_DIR}/libt.cpp"
#include <string.h>
#include <stdexcept>
static int helper_even(int x) { return x + 1; }
static int helper_odd(int x) { return x * 3; }
extern "C" int compute(int n) {
  int s = 0;
  try {
    if (n < 0) throw std::runtime_error("neg");
    for (int i = 0; i < n; i++) s += (i & 1) ? helper_odd(i) : helper_even(i);
    if (strlen("bolt22") != 6) s = -1;
  } catch (const std::exception &) {
    return -2;
  }
  return s;
}
EOF
    cat << 'EOF' > "${PROBE_DIR}/drv.cpp"
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
int main(int argc, char **argv) {
  void *h = dlopen(argv[1], RTLD_NOW);
  if (!h) { fprintf(stderr, "dlopen fail: %s\n", dlerror()); return 1; }
  auto fn = (int(*)(int))dlsym(h, "compute");
  int r = fn ? fn(1000) : -1;
  if (r != 1000000) { fprintf(stderr, "compute(1000)=%d expected 1000000\n", r); return 2; }
  if (argc >= 3 && strcmp(argv[2], "quick") == 0) _exit(0);
  dlclose(h);
  return 0;
}
EOF
    cat << 'EOF' > "${PROBE_DIR}/bolt_quickexit_hook.c"
#define _GNU_SOURCE
#include <dlfcn.h>
#include <link.h>
#include <stdint.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>

static volatile int g_bolt_flushed = 0;

static uintptr_t resolve_dyn_ptr(uintptr_t base, uintptr_t val) {
  return (val >= base) ? val : (base + val);
}

static int flush_bolt_phdr(struct dl_phdr_info *info, size_t size, void *data) {
  (void)size; (void)data;
  if (!info->dlpi_name || (!strstr(info->dlpi_name, "libxul.so") && !strstr(info->dlpi_name, "libt.instr.so")))
    return 0;
  uintptr_t fini_addr = 0, fini_arr = 0, fini_arr_sz = 0;
  for (int i = 0; i < info->dlpi_phnum; i++) {
    if (info->dlpi_phdr[i].p_type != PT_DYNAMIC) continue;
    const ElfW(Dyn) *dyn = (const ElfW(Dyn) *)(info->dlpi_addr + info->dlpi_phdr[i].p_vaddr);
    for (; dyn->d_tag != DT_NULL; dyn++) {
      if (dyn->d_tag == DT_FINI) fini_addr = dyn->d_un.d_ptr;
      else if (dyn->d_tag == DT_FINI_ARRAY) fini_arr = dyn->d_un.d_ptr;
      else if (dyn->d_tag == DT_FINI_ARRAYSZ) fini_arr_sz = dyn->d_un.d_val;
    }
  }
  if (fini_addr) {
    ((void (*)(void))resolve_dyn_ptr(info->dlpi_addr, fini_addr))();
  } else if (fini_arr && fini_arr_sz >= sizeof(void *)) {
    void (**arr)(void) = (void (**)(void))resolve_dyn_ptr(info->dlpi_addr, fini_arr);
    if (arr[0]) arr[0]();
  }
  return 0;
}

__attribute__((destructor))
static void mark_normal_exit_flushed(void) {
  __sync_lock_test_and_set(&g_bolt_flushed, 1);
}

void _exit(int status) {
  if (status == 0 && __sync_bool_compare_and_swap(&g_bolt_flushed, 0, 1)) {
    dl_iterate_phdr(flush_bolt_phdr, NULL);
  }
  syscall(SYS_exit_group, status);
  __builtin_unreachable();
}

void _Exit(int status) {
  _exit(status);
}
EOF
    mkdir -p "${PROBE_DIR}/bprof"
    PROBE_LOG="${PROBE_DIR}/bolt_probe.log"
    : > "$PROBE_LOG"
    if "$CC_BIN" -shared -fPIC -O2 "${PROBE_DIR}/bolt_quickexit_hook.c" -ldl -o "${PROBE_DIR}/bolt_quickexit_hook.so" >>"$PROBE_LOG" 2>&1 \
       && "$CXX_BIN" -shared -fPIC -O3 -mcpu=cortex-a76+crypto -flto=thin -fuse-ld=lld \
         -Wl,--emit-relocs -Wl,--no-relax -Wl,-z,now -Wl,-z,max-page-size=16384 -Wl,-z,common-page-size=16384 \
         "${PROBE_DIR}/libt.cpp" -o "${PROBE_DIR}/libt.so" >>"$PROBE_LOG" 2>&1 \
       && "$CXX_BIN" -O2 "${PROBE_DIR}/drv.cpp" -ldl -o "${PROBE_DIR}/drv" >>"$PROBE_LOG" 2>&1 \
       && "$BOLT_BIN" "${PROBE_DIR}/libt.so" --instrument \
            --instrumentation-file="${PROBE_DIR}/bprof/p.fdata" \
            --instrumentation-file-append-pid \
            --align-text=0x4000 --no-huge-pages --thread-count=1 \
            -o "${PROBE_DIR}/libt.instr.so" >>"$PROBE_LOG" 2>&1 \
       && LD_PRELOAD="${PROBE_DIR}/bolt_quickexit_hook.so" "${PROBE_DIR}/drv" "${PROBE_DIR}/libt.instr.so" quick >>"$PROBE_LOG" 2>&1; then
      shopt -s nullglob
      PROBE_FDATAS=("${PROBE_DIR}"/bprof/*.fdata*)
      shopt -u nullglob
      if [[ "${#PROBE_FDATAS[@]}" -ge 1 && -s "${PROBE_FDATAS[0]}" ]] \
         && "$MERGE_FDATA_BIN" "${PROBE_FDATAS[@]}" -o "${PROBE_DIR}/merged.fdata" >>"$PROBE_LOG" 2>&1 \
         && "$BOLT_BIN" "${PROBE_DIR}/libt.so" -o "${PROBE_DIR}/libt.bolt.so" -data="${PROBE_DIR}/merged.fdata" \
              --lite=1 --reorder-blocks=ext-tsp --reorder-functions=cdsort \
              --split-functions --split-all-cold --split-eh \
              --icf=safe --plt=hot --dyno-stats \
              --align-text=0x4000 --no-huge-pages --thread-count=1 >>"$PROBE_LOG" 2>&1 \
         && "${PROBE_DIR}/drv" "${PROBE_DIR}/libt.bolt.so" >>"$PROBE_LOG" 2>&1 \
         && readelf -SW "${PROBE_DIR}/libt.bolt.so" | grep -q '\.bolt\.org\.text'; then
        BOLT_READY=1
      fi
    fi
    if [[ "$BOLT_READY" -ne 1 ]]; then
      log "WARNING: Live C++ .so BOLT-22 sanity probe failed -> falling back cleanly to SMF + Ext-TSP + DT_RELR!"
      tail -n 40 "$PROBE_LOG" || true
    fi
  fi
  rm -rf "$PROBE_DIR"
  log "Clang-${LLVM_MAJOR}+LLD-${LLVM_MAJOR} v3 probes: SMF=${SMF_OK} EXTTSP=${EXTTSP_OK} ICF_SAFE=${ICF_OK} HAS_CSPGO=${HAS_CSPGO} CSPGO_LD=${CSPGO_LD_OK} BOLT_READY=${BOLT_READY} LTO_MODE=${LTO_MODE} THINLTO_JOBS=${THINLTO_JOBS}"
fi

# Adjust LTO_OPT if full LTO was requested (keep ,cross suffix if Rust/Clang LLVM matched)
if [[ "$LTO_MODE" == "full" ]]; then
  if [[ "$LTO_OPT" == *"cross"* ]]; then
    LTO_OPT="full,cross"
  else
    LTO_OPT="full"
  fi
fi

log "=== 4. Applying surgical Cortex-A76 + CS-PGO/LTO/BOLT v3 patches to debian/rules, lto-pgo.configure & browser.mozconfig.in ==="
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
  "$ICF_OK" \
  "$CSPGO_LD_OK" \
  "$BOLT_READY" << 'PYPATCH'
import pathlib, re, sys

(
    mode, llvm_maj, libclang_dir, pgo_suf, lto_opt, thin_jobs, wasm_ok,
    prof_path, jarlog_path, smf_ok, exttsp_ok, icf_ok, cspgo_ld_ok, bolt_ready
) = sys.argv[1:15]
wasm_ok = (wasm_ok == "1")
smf_ok = (smf_ok == "1")
exttsp_ok = (exttsp_ok == "1")
icf_ok = (icf_ok == "1")
cspgo_ld_ok = (cspgo_ld_ok == "1")
bolt_ready = (bolt_ready == "1")

# --- Check if Firefox natively supports --enable-cs-profile-generate (Firefox 163+) ---
ltopgo_p = pathlib.Path("build/moz.configure/lto-pgo.configure")
ltopgo_txt = ltopgo_p.read_text(encoding="utf-8") if ltopgo_p.is_file() else ""
native_cspgo = "--enable-cs-profile-generate" in ltopgo_txt

if mode == "cspgo-train" and not native_cspgo:
    # Surgical Firefox 162 Pass-2 CS-PGO patch inside lto-pgo.configure:
    # Inject -fcs-profile-generate ONLY into target PROFILE_USE_CFLAGS (never Cargo cc-rs host scripts!)
    # and -fcs-profile-generate -Wl,-u,__llvm_profile_runtime into target LDFLAGS!
    patched = False
    # Match Clang profile-use flag list in pgo_flags() (e.g. "-fprofile-use=%s" or f"-fprofile-use={...}")
    pat = re.compile(r'(["\']-fprofile-use=(?:%s|\{[^}]+\})?["\'](?:\s*[+%]\s*[^,\]]+)?)')
    m = pat.search(ltopgo_txt)
    if m:
        ltopgo_txt = ltopgo_txt[:m.end()] + ', "-fcs-profile-generate"' + ltopgo_txt[m.end():]
        ltopgo_p.write_text(ltopgo_txt, encoding="utf-8")
        patched = True
        print(f"Patched build/moz.configure/lto-pgo.configure: matched {m.group(0)!r} -> injected -fcs-profile-generate!")
    if not patched:
        sys.exit("ERROR: Could not locate Clang -fprofile-use anchor in build/moz.configure/lto-pgo.configure for CS-PGO!")

# --- Patch debian/rules ---
rules_p = pathlib.Path("debian/rules")
rules = rules_p.read_text(encoding="utf-8")

# 1. Strip -g, -O2, -mbranch-protection=standard from dpkg-buildflags
old_bf = 'DEB_CFLAGS_MAINT_STRIP="-g" DEB_CXXFLAGS_MAINT_STRIP="-g"'
new_bf = 'DEB_CFLAGS_MAINT_STRIP="-g -O2 -mbranch-protection=standard" DEB_CXXFLAGS_MAINT_STRIP="-g -O2 -mbranch-protection=standard"'
assert old_bf in rules, "Anchor 1 (dpkg_buildflags) not found in debian/rules"
rules = rules.replace(old_bf, new_bf, 1)

# 2. Always disable debug symbols on arm64 (cuts disk 40GB->10GB, link RAM >50%, skips dh_dwz!)
old_dbg = "ifneq (64,$(DEB_BUILD_ARCH_BITS))\n\tCONFIGURE_FLAGS += --disable-debug-symbols\nendif"
new_dbg = "CONFIGURE_FLAGS += --disable-debug-symbols"
assert old_dbg in rules, "Anchor 2 (--disable-debug-symbols) not found in debian/rules"
rules = rules.replace(old_dbg, new_dbg, 1)

# 3. Inject Cortex-A76 + 16KB + -fno-semantic-interposition + -Bsymbolic-non-weak-functions
#    + Mode-specific LTO / CS-PGO / BOLT-22 / SMF + Ext-TSP flags!
old_stats = "LDFLAGS += -Wl,--stats"
lto_ld_parts = ["-Wl,-O2"]
extra_c_parts = []
use_relr = True

if mode == "cspgo-train":
    # Pass 2: Same ThinLTO inlining as Pass 3, plus CS-PGO runtime & NS_FREE_PERMANENT_DATA
    # so Content/Utility child processes flush cs_*.profraw instead of calling _exit(0)!
    lto_ld_parts.extend(["-Wl,--lto-O3", "-Wl,-plugin-opt=mcpu=cortex-a76"])
    if not lto_opt.startswith("full"):
        lto_ld_parts.append(f"-Wl,--thinlto-jobs={thin_jobs}")
    if not native_cspgo:
        lto_ld_parts.extend(["-fcs-profile-generate", "-Wl,-u,__llvm_profile_runtime"])
        extra_c_parts.append("-DNS_FREE_PERMANENT_DATA=1")
elif mode == "build-deb":
    lto_ld_parts.extend(["-Wl,--lto-O3", "-Wl,-plugin-opt=mcpu=cortex-a76"])
    if not lto_opt.startswith("full"):
        lto_ld_parts.append(f"-Wl,--thinlto-jobs={thin_jobs}")
    if cspgo_ld_ok:
        # CRITICAL: Explicitly pass merged CS-PGO profile to LLD-22 ThinLTO (otherwise silently ignored!)
        lto_ld_parts.append(f"-Wl,--lto-cs-profile-file={prof_path}")
    if icf_ok:
        lto_ld_parts.append("-Wl,--icf=safe")
    if bolt_ready:
        # BOLT-22 prep: omit SMF/Ext-TSP & DT_RELR, emit static relocs & no-relax for clean AArch64 CFG!
        use_relr = False
        lto_ld_parts.extend(["-Wl,--emit-relocs", "-Wl,--no-relax"])
    else:
        # Pure v2/v3 ThinLTO layout: SMF + Ext-TSP + keep-text-section-prefix + DT_RELR
        if smf_ok:
            extra_c_parts.append("-fsplit-machine-functions")
            lto_ld_parts.extend(["-Wl,-mllvm,-split-machine-functions", "-Wl,-z,keep-text-section-prefix"])
        if exttsp_ok:
            lto_ld_parts.append("-Wl,-mllvm,-enable-ext-tsp-block-placement=1")

relr_flag = " -Wl,-z,pack-relative-relocs" if use_relr else ""
lto_ld_line = f"LDFLAGS += {' '.join(lto_ld_parts)}\n" if lto_ld_parts else ""
extra_c_str = (" " + " ".join(extra_c_parts)) if extra_c_parts else ""
pi5_block = f"""LDFLAGS += -Wl,--stats
LDFLAGS += -Wl,-z,relro -Wl,-z,now{relr_flag} -Wl,-z,max-page-size=16384 -Wl,-z,common-page-size=16384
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

# 4. Add -C target-cpu=cortex-a76 to RUSTFLAGS
old_rf = "RUSTFLAGS = --remap-path-prefix=$(CURDIR)=."
new_rf = "RUSTFLAGS = --remap-path-prefix=$(CURDIR)=. -C target-cpu=cortex-a76"
assert old_rf in rules, "Anchor 4 (RUSTFLAGS) not found in debian/rules"
rules = rules.replace(old_rf, new_rf, 1)

# 5. Remove hardcoded ASFLAGS="-g"
assert '\tASFLAGS="-g" \\\n' in rules, "Anchor 5 (ASFLAGS=-g) not found in debian/rules"
rules = rules.replace('\tASFLAGS="-g" \\\n', "", 1)

# 6. Prevent debian/control regeneration on dch +c0pi5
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
    "# --- LMDE 7 ARM64 Pi 5 v3 (BCM2712 Cortex-A76, 16KB pages) ---",
    'ac_add_options --enable-optimize="-O3"',
    "ac_add_options --enable-rust-simd",
    "ac_add_options --enable-linker=lld",
    f"ac_add_options --with-libclang-path={libclang_dir}",
    "ac_add_options --disable-elf-hack",
    "ac_add_options --disable-tests",
]
if use_relr:
    extra.append("ac_add_options --enable-packed-relative-relocs")
else:
    extra.append("ac_add_options --disable-packed-relative-relocs")
    extra.append("ac_add_options --disable-strip")
    extra.append("ac_add_options --disable-install-strip")
if not wasm_ok:
    extra.append("ac_add_options --without-wasm-sandboxed-libraries")

if mode == "pgo-train":
    extra.append(f"ac_add_options --enable-profile-generate{pgo_suf}")
elif mode == "cspgo-train":
    if native_cspgo:
        extra.append(f"ac_add_options --enable-cs-profile-generate{pgo_suf}")
    else:
        extra.append(f"ac_add_options --enable-profile-use{pgo_suf}")
    extra.append(f"ac_add_options --enable-lto={lto_opt}")
    extra.append(f"ac_add_options --with-pgo-profile-path={prof_path}")
else:
    extra.append(f"ac_add_options --enable-profile-use{pgo_suf}")
    extra.append(f"ac_add_options --enable-lto={lto_opt}")
    extra.append(f"ac_add_options --with-pgo-profile-path={prof_path}")
    extra.append(f"ac_add_options --with-pgo-jarlog={jarlog_path}")

for line in extra:
    assert "system-" not in line, f"Forbidden substring 'system-' in mozconfig line: {line}"

moz_p.write_text(moz + "\n".join(extra) + "\n", encoding="utf-8")
print(f"Patched debian/rules and debian/browser.mozconfig.in successfully (mode={mode}, native_cspgo={native_cspgo}, bolt_ready={bolt_ready}).")
PYPATCH

export DEB_BUILD_OPTIONS="nocheck noddebs parallel=${MOZ_PARALLEL_BUILD}"

if [[ "$MODE" == "pgo-train" || "$MODE" == "cspgo-train" ]]; then
  log "=== 5. Building instrumented Firefox (${MODE}) ==="
  debian/rules build-arch

  if [[ "$MODE" == "cspgo-train" ]]; then
    if ! grep -q "fcs-profile-generate" build-browser/config/autoconf.mk 2>/dev/null; then
      echo "ERROR: -fcs-profile-generate did NOT propagate into build-browser/config/autoconf.mk!" >&2
      grep -E "PROFILE_USE|LDFLAGS" build-browser/config/autoconf.mk | head -n 20 || true
      exit 1
    fi
    log "Verified -fcs-profile-generate active in build-browser/config/autoconf.mk."
  fi

  log "=== 6. Staging packaged Firefox (creates omni.ja & browser/omni.ja for Jarlog!) ==="
  make -C build-browser/browser/installer stage-package

  locate_sp3_dir
  log "=== 7. Launching standalone Xvfb (+GLX) + session D-Bus & running ${MODE} training ==="
  start_xvfb_dbus

  PGO_TRAIN_OUT="${WORK_DIR}/pgo-train-out"
  rm -rf "$PGO_TRAIN_OUT"
  EXTRA_TRAIN_ARGS=()
  if [[ "$MODE" == "cspgo-train" ]]; then
    EXTRA_TRAIN_ARGS=(--base-profdata "${PGO_READY_DIR}/merged.profdata" --require-cs)
  fi

  DISPLAY=:99 DBUS_SESSION_BUS_ADDRESS="$DBUS_ADDR" \
  python3 "${REPO_DIR}/scripts/run-firefox-pgo-train.py" \
    --firefox "${SRC_DIR}/build-browser/dist/firefox/firefox" \
    --sp3-dir "$SP3_DIR" \
    --src-dir "$SRC_DIR" \
    --llvm-profdata "$PROFDATA_BIN" \
    --output-dir "$PGO_TRAIN_OUT" \
    --sp3-iterations "${SP3_ITERATIONS}" \
    --timeout 1200 \
    "${EXTRA_TRAIN_ARGS[@]}"

  log "=== 8. Compressing merged.profdata & en-US.log into /work/out ==="
  zstd -T0 -15 -f "${PGO_TRAIN_OUT}/merged.profdata" -o "${OUT_DIR}/merged.profdata.zst"
  zstd -T0 -15 -f "${PGO_TRAIN_OUT}/en-US.log" -o "${OUT_DIR}/en-US.log.zst"
  printf '%s\n' "$SRC_VER" > "${OUT_DIR}/src_ver.txt"
  if [[ "$PGO_SUFFIX" == "=cross" ]]; then
    printf 'cross\n' > "${OUT_DIR}/pgo_mode.txt"
  else
    printf 'cpp\n' > "${OUT_DIR}/pgo_mode.txt"
  fi
  if [[ "$MODE" == "cspgo-train" ]]; then
    printf 'cspgo\n' > "${OUT_DIR}/profile_type.txt"
  else
    printf 'ir\n' > "${OUT_DIR}/profile_type.txt"
  fi
  ls -lh "${OUT_DIR}/"
  log "MODE (${MODE}) COMPLETED SUCCESSFULLY!"
else
  log "=== 5. Bumping changelog version (${SRC_VER} -> ${SRC_VER}${PKG_VER_SUFFIX}) ==="
  export DEBFULLNAME="LMDE ARM64 Pi 5 Builder"
  export DEBEMAIL="builder@lmde-arm64.local"
  dch --force-bad-version --newversion "${SRC_VER}${PKG_VER_SUFFIX}" --distribution trixie \
    "LMDE 7 ARM64 Pi 5 Cortex-A76 v3 build (Clang-${LLVM_MAJOR}, -O3, Cross-LTO(${LTO_OPT}), CS-PGO=${HAS_CSPGO}, BOLT=${BOLT_READY}, 16KB pages, Widevine preserved)."
  touch debian/control

  # Maximize .deb compression (-Zxz -z9 -Sextreme --uniform-compression) for arch-only (-B) build
  if ! grep -q "override_dh_builddeb" debian/rules; then
    printf '\noverride_dh_builddeb-arch:\n\tdh_builddeb -a -- -Zxz -z9 -Sextreme --uniform-compression --threads-max=%s\n' "${MOZ_PARALLEL_BUILD}" >> debian/rules
  fi
  # Conditional dh_strip-arch guard so BOLT-22 libxul.so is never stripped without editing debian/rules after build-arch!
  if ! grep -q "LMDE_BOLT_SKIP_STRIP" debian/rules; then
    python3 - << 'PYSTRIP'
import pathlib, re
p = pathlib.Path("debian/rules")
txt = p.read_text(encoding="utf-8")
if "override_dh_strip:" in txt or "override_dh_strip-arch:" in txt:
    txt2 = re.sub(
        r"(\bdh_strip\b(?![^\n]*LMDE_BOLT_SKIP_STRIP))",
        r"\1 $(if $(LMDE_BOLT_SKIP_STRIP),-Xlibxul.so,)",
        txt,
        count=1,
    )
    p.write_text(txt2, encoding="utf-8")
else:
    p.write_text(txt.rstrip() + "\n\noverride_dh_strip-arch:\n\tdh_strip -a $(if $(LMDE_BOLT_SKIP_STRIP),-Xlibxul.so,)\n", encoding="utf-8")
print("Wired conditional LMDE_BOLT_SKIP_STRIP into debian/rules.")
PYSTRIP
  fi

  BOLT_SUCCESS=0
  if [[ "$BOLT_READY" -eq 1 ]]; then
    log "=== 6a. Building arch binaries for Post-Link LLVM BOLT-22 (debian/rules build-arch) ==="
    debian/rules build-arch

    log "=== 6b. Staging packaged Firefox for live BOLT-22 instrumentation & smoke-test ==="
    make -C build-browser/browser/installer stage-package

    BOLT_WORK="${WORK_DIR}/bolt-work"
    rm -rf "$BOLT_WORK"
    mkdir -p "${BOLT_WORK}/prof"
    chmod 0777 "${BOLT_WORK}/prof"

    XUL_REAL=""
    for cand in build-browser/dist/bin/libxul.so build-browser/toolkit/library/build/libxul.so build-browser/dist/firefox/libxul.so; do
      if [[ -f "$cand" ]]; then
        XUL_REAL="$(readlink -f "$cand")"
        break
      fi
    done
    if [[ -z "$XUL_REAL" || ! -f "$XUL_REAL" ]]; then
      echo "ERROR: Could not locate unstripped libxul.so under build-browser!" >&2
      find build-browser -maxdepth 5 -name 'libxul.so' -ls >&2 || true
      exit 1
    fi
    cp -f "$XUL_REAL" "${BOLT_WORK}/libxul.so.orig"
    log "Unstripped libxul.so for BOLT-22 (${XUL_REAL}): $(ls -lh "${BOLT_WORK}/libxul.so.orig")"

    run_bolt_pipeline() {
      log "BOLT Step 1/5: Instrumenting libxul.so (--thread-count=1, --instrumentation-file-append-pid, --align-text=0x4000, --no-huge-pages)..."
      free -m | awk '/Mem:/{printf "RAM %s/%sMiB ",$3,$2} /Swap:/{printf "Swap %s/%sMiB\n",$3,$2}'
      timeout 1800 "$BOLT_BIN" "${BOLT_WORK}/libxul.so.orig" \
        --instrument \
        --instrumentation-file="${BOLT_WORK}/prof/prof.fdata" \
        --instrumentation-file-append-pid \
        --align-text=0x4000 \
        --no-huge-pages \
        --thread-count=1 \
        -o "${BOLT_WORK}/libxul.so.instr" || return 1
      test -s "${BOLT_WORK}/libxul.so.instr" || return 1
      log "Instrumented libxul.so ready: $(ls -lh "${BOLT_WORK}/libxul.so.instr")"

      # Build tiny LD_PRELOAD hook so Firefox Content/RDD/Utility child processes flush
      # BOLT .fdata even when ProcessChild::QuickExit() terminates via _exit(0)!
      cat << 'EOF' > "${BOLT_WORK}/bolt_quickexit_hook.c"
#define _GNU_SOURCE
#include <dlfcn.h>
#include <link.h>
#include <stdint.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>

static volatile int g_bolt_flushed = 0;

static uintptr_t resolve_dyn_ptr(uintptr_t base, uintptr_t val) {
  return (val >= base) ? val : (base + val);
}

static int flush_bolt_phdr(struct dl_phdr_info *info, size_t size, void *data) {
  (void)size; (void)data;
  if (!info->dlpi_name || !strstr(info->dlpi_name, "libxul.so"))
    return 0;
  uintptr_t fini_addr = 0, fini_arr = 0, fini_arr_sz = 0;
  for (int i = 0; i < info->dlpi_phnum; i++) {
    if (info->dlpi_phdr[i].p_type != PT_DYNAMIC) continue;
    const ElfW(Dyn) *dyn = (const ElfW(Dyn) *)(info->dlpi_addr + info->dlpi_phdr[i].p_vaddr);
    for (; dyn->d_tag != DT_NULL; dyn++) {
      if (dyn->d_tag == DT_FINI) fini_addr = dyn->d_un.d_ptr;
      else if (dyn->d_tag == DT_FINI_ARRAY) fini_arr = dyn->d_un.d_ptr;
      else if (dyn->d_tag == DT_FINI_ARRAYSZ) fini_arr_sz = dyn->d_un.d_val;
    }
  }
  if (fini_addr) {
    ((void (*)(void))resolve_dyn_ptr(info->dlpi_addr, fini_addr))();
  } else if (fini_arr && fini_arr_sz >= sizeof(void *)) {
    void (**arr)(void) = (void (**)(void))resolve_dyn_ptr(info->dlpi_addr, fini_arr);
    if (arr[0]) arr[0]();
  }
  return 0;
}

__attribute__((destructor))
static void mark_normal_exit_flushed(void) {
  __sync_lock_test_and_set(&g_bolt_flushed, 1);
}

void _exit(int status) {
  if (status == 0 && __sync_bool_compare_and_swap(&g_bolt_flushed, 0, 1)) {
    dl_iterate_phdr(flush_bolt_phdr, NULL);
  }
  syscall(SYS_exit_group, status);
  __builtin_unreachable();
}

void _Exit(int status) {
  _exit(status);
}
EOF
      "$CC_BIN" -shared -fPIC -O2 "${BOLT_WORK}/bolt_quickexit_hook.c" -ldl -o "${BOLT_WORK}/bolt_quickexit_hook.so" || return 1

      log "BOLT Step 2/5: Live Xvfb Firefox BOLT training (${BOLT_SP3_ITERATIONS}x SP3.1 + Pi 5 extra workload, QuickExit hook active)..."
      cp -f "${BOLT_WORK}/libxul.so.instr" "${SRC_DIR}/build-browser/dist/firefox/libxul.so"
      chmod 0755 "${SRC_DIR}/build-browser/dist/firefox/libxul.so"
      locate_sp3_dir
      start_xvfb_dbus
      DISPLAY=:99 DBUS_SESSION_BUS_ADDRESS="$DBUS_ADDR" \
      python3 "${REPO_DIR}/scripts/run-firefox-pgo-train.py" \
        --firefox "${SRC_DIR}/build-browser/dist/firefox/firefox" \
        --sp3-dir "$SP3_DIR" \
        --src-dir "$SRC_DIR" \
        --output-dir "${BOLT_WORK}/train-out" \
        --sp3-iterations "${BOLT_SP3_ITERATIONS}" \
        --timeout 1800 \
        --bolt-mode \
        --bolt-fdata-dir "${BOLT_WORK}/prof" \
        --bolt-preload "${BOLT_WORK}/bolt_quickexit_hook.so" || return 1

      log "BOLT Step 3/5: Merging per-PID .fdata profiles via merge-fdata-${LLVM_MAJOR}..."
      shopt -s nullglob
      local fdatas=("${BOLT_WORK}"/prof/*.fdata*)
      shopt -u nullglob
      local nonempty=()
      for f in "${fdatas[@]}"; do
        [[ -s "$f" ]] && nonempty+=("$f")
      done
      log "Non-empty BOLT .fdata files: ${#nonempty[@]} (total ${#fdatas[@]})"
      [[ "${#nonempty[@]}" -ge 2 ]] || { log "ERROR: Expected >=2 non-empty BOLT .fdata files (Parent + Content processes), got ${#nonempty[@]}!"; return 1; }
      ls -lhS "${nonempty[@]}" | head -n 20
      timeout 600 "$MERGE_FDATA_BIN" "${nonempty[@]}" -o "${BOLT_WORK}/merged.fdata" || return 1
      test -s "${BOLT_WORK}/merged.fdata" || return 1
      log "Merged BOLT profile size: $(ls -lh "${BOLT_WORK}/merged.fdata")"

      log "BOLT Step 4/5: Optimizing libxul.so (--lite=1, ext-tsp, cdsort, split-functions, split-all-cold, split-eh, icf=safe, plt=hot)..."
      free -m | awk '/Mem:/{printf "RAM %s/%sMiB ",$3,$2} /Swap:/{printf "Swap %s/%sMiB\n",$3,$2}'
      timeout 1800 "$BOLT_BIN" "${BOLT_WORK}/libxul.so.orig" \
        -o "${BOLT_WORK}/libxul.so.bolt" \
        -data="${BOLT_WORK}/merged.fdata" \
        --lite=1 \
        --reorder-blocks=ext-tsp \
        --reorder-functions=cdsort \
        --split-functions --split-all-cold --split-eh \
        --icf=safe \
        --plt=hot \
        --dyno-stats \
        --align-text=0x4000 \
        --no-huge-pages \
        --thread-count=2 || return 1
      test -s "${BOLT_WORK}/libxul.so.bolt" || return 1
      log "BOLT-22 optimized libxul.so ready: $(ls -lh "${BOLT_WORK}/libxul.so.bolt")"

      log "BOLT Step 5/5: Running 5 hard validation gates (ELF, 16KB PT_LOAD, RW GNU_STACK, .bolt.org.text, live Xvfb smoke)..."
      python3 - "${BOLT_WORK}/libxul.so.bolt" << 'PYGATE' || return 1
import subprocess, sys
elf = sys.argv[1]
phdr = subprocess.check_output(["readelf", "-lW", elf], text=True)
loads = 0
has_rw_stack = False
for line in phdr.splitlines():
    cols = line.split()
    if not cols: continue
    if cols[0] == "LOAD":
        loads += 1
        off = int(cols[1], 16)
        vaddr = int(cols[2], 16)
        align = int(cols[-1], 16)
        if align < 0x4000:
            sys.exit(f"GATE FAIL: PT_LOAD align {hex(align)} < 0x4000")
        if (vaddr - off) % 0x4000 != 0:
            sys.exit(f"GATE FAIL: PT_LOAD (vaddr-off)%0x4000 != 0 ({hex(vaddr)}, {hex(off)})")
    elif cols[0] == "GNU_STACK":
        flags = cols[-2] if len(cols) >= 3 else ""
        if "E" in flags:
            sys.exit(f"GATE FAIL: PT_GNU_STACK is executable ({flags}) -> breaks glibc 2.41!")
        has_rw_stack = ("R" in flags and "W" in flags)
if loads == 0 or not has_rw_stack:
    sys.exit(f"GATE FAIL: loads={loads}, has_rw_stack={has_rw_stack}")
shdr = subprocess.check_output(["readelf", "-SW", elf], text=True)
if ".bolt.org.text" not in shdr:
    sys.exit("GATE FAIL: .bolt.org.text missing in BOLT output!")
print(f"ELF gates PASSED: loads={loads} (all 16KB aligned), GNU_STACK=RW, .bolt.org.text=OK")
PYGATE

      # Gate 5: Boot the BOLT-rewritten libxul.so live in Firefox under Xvfb!
      cp -f "${BOLT_WORK}/libxul.so.bolt" "${SRC_DIR}/build-browser/dist/firefox/libxul.so"
      chmod 0755 "${SRC_DIR}/build-browser/dist/firefox/libxul.so"
      DISPLAY=:99 DBUS_SESSION_BUS_ADDRESS="$DBUS_ADDR" \
      python3 "${REPO_DIR}/scripts/run-firefox-pgo-train.py" \
        --firefox "${SRC_DIR}/build-browser/dist/firefox/firefox" \
        --sp3-dir "$SP3_DIR" \
        --src-dir "$SRC_DIR" \
        --output-dir "${BOLT_WORK}/smoke-out" \
        --timeout 180 \
        --smoke-only || return 1
      return 0
    }

    if run_bolt_pipeline; then
      BOLT_SUCCESS=1
      log "ALL 5 POST-BOLT GATES PASSED! Installing BOLT-22 libxul.so (LMDE_BOLT_SKIP_STRIP=1)..."
      cp -f "${BOLT_WORK}/libxul.so.bolt" "$XUL_REAL"
      chmod 0755 "$XUL_REAL"
      for dst_xul in build-browser/dist/bin/libxul.so build-browser/dist/firefox/libxul.so; do
        if [[ -e "$dst_xul" && ! -L "$dst_xul" && "$(readlink -f "$dst_xul")" != "$XUL_REAL" ]]; then
          cp -f "${BOLT_WORK}/libxul.so.bolt" "$dst_xul"
          chmod 0755 "$dst_xul"
        fi
      done
      rm -rf "$BOLT_WORK"
    else
      log "WARNING: BOLT-22 on libxul.so failed/timed out -> executing clean 10-min ThinLTO fallback re-link (SMF + Ext-TSP + DT_RELR)!"
      rm -rf "$BOLT_WORK"
      # Patch build-browser link configs to swap --emit-relocs/--no-relax for SMF + Ext-TSP + DT_RELR!
      python3 - "$SMF_OK" "$EXTTSP_OK" << 'PYFALLBACK'
import os, pathlib, sys
smf_ok = (sys.argv[1] == "1")
exttsp_ok = (sys.argv[2] == "1")
repl = ["-Wl,-z,pack-relative-relocs"]
if smf_ok:
    repl.extend(["-Wl,-mllvm,-split-machine-functions", "-Wl,-z,keep-text-section-prefix"])
if exttsp_ok:
    repl.append("-Wl,-mllvm,-enable-ext-tsp-block-placement=1")
repl_str = " ".join(repl)

patched = 0
for mk in list(pathlib.Path("build-browser").glob("config/autoconf.mk")) + \
          list(pathlib.Path("build-browser/toolkit/library/build").glob("*.mk")) + \
          list(pathlib.Path("build-browser/toolkit/library/build").glob("Makefile")):
    if not mk.is_file(): continue
    st = mk.stat()
    txt = mk.read_text(encoding="utf-8", errors="ignore")
    if "--emit-relocs" in txt:
        txt2 = txt.replace("-Wl,--emit-relocs -Wl,--no-relax", repl_str).replace("-Wl,--emit-relocs", repl_str).replace("-Wl,--no-relax", "")
        mk.write_text(txt2, encoding="utf-8")
        # Preserve original mtime so Firefox's config/rules.mk:150 doesn't abort with "Build configuration changed"!
        os.utime(mk, (st.st_atime_ns / 1e9, st.st_mtime_ns / 1e9))
        patched += 1
        print(f"Fallback-patched {mk} -> {repl_str}")
if patched == 0:
    sys.exit("ERROR: Fallback could not locate --emit-relocs in build-browser/*.mk!")
PYFALLBACK
      rm -f build-browser/toolkit/library/build/libxul.so build-browser/dist/bin/libxul.so
      make -C build-browser/toolkit/library/build -j"${MOZ_PARALLEL_BUILD}"
      FALLBACK_XUL=""
      for cand in build-browser/dist/bin/libxul.so build-browser/toolkit/library/build/libxul.so; do
        [[ -f "$cand" ]] && { FALLBACK_XUL="$cand"; break; }
      done
      [[ -n "$FALLBACK_XUL" ]] || { echo "ERROR: Fallback re-link did not produce libxul.so!"; exit 1; }
      readelf -dW "$FALLBACK_XUL" | grep -q "(RELR)" || { echo "ERROR: Fallback libxul.so missing DT_RELR!"; exit 1; }
      log "10-min ThinLTO fallback re-link SUCCEEDED (SMF + Ext-TSP + DT_RELR active)!"
    fi

    log "=== 6c. Packaging final arch-only Firefox .deb (dpkg-buildpackage -B -d -uc -us -nc, BOLT=${BOLT_SUCCESS}) ==="
    if [[ "$BOLT_SUCCESS" -eq 1 ]]; then
      LMDE_BOLT_SKIP_STRIP=1 dpkg-buildpackage -B -d -uc -us -nc
    else
      dpkg-buildpackage -B -d -uc -us -nc
    fi
  else
    log "=== 6. Building final optimized arch-only Firefox .deb (dpkg-buildpackage -B -d -uc -us) ==="
    dpkg-buildpackage -B -d -uc -us
  fi

  DEB_OUT="$(find "$SRC_PARENT" -maxdepth 1 -name "firefox_*${PKG_VER_SUFFIX}_arm64.deb" | head -n 1)"
  if [[ -z "$DEB_OUT" || ! -f "$DEB_OUT" ]]; then
    echo "ERROR: Expected firefox_*${PKG_VER_SUFFIX}_arm64.deb not found in ${SRC_PARENT}" >&2
    ls -la "$SRC_PARENT"
    exit 1
  fi
  cp -v "$DEB_OUT" "${OUT_DIR}/"
  (cd "$OUT_DIR" && sha256sum "$(basename "$DEB_OUT")" > SHA256SUMS.txt)
  ls -lh "${OUT_DIR}/"
  log "JOB 3 (build-deb) COMPLETED SUCCESSFULLY: $(basename "$DEB_OUT") (CS-PGO=${HAS_CSPGO}, BOLT=${BOLT_SUCCESS})"
fi
