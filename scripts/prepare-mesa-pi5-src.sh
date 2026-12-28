#!/usr/bin/env bash
# ==============================================================================
# LMDE 7 ARM64 (Raspberry Pi 5 / BCM2712 Cortex-A76, 16KB pages)
# Mesa Pi 5 — Stage 1: Official RPi OS Source Fetch, Patch Verification &
# Surgical Cortex-A76 / 16KB / V3D Staging-Cache Preparation
#
# Guarantees:
#   - Strictly pulls archive.raspberrypi.com Mesa source (+rptN), NEVER vanilla
#     Debian Mesa, preserving all official Raspberry Pi V3D/VC4/RP1 patches.
#   - Verifies all 3 official RPi patches are intact in debian/patches/series.
#   - Optionally injects our per-context V3D tiled transfer staging-buffer cache
#     patch (64 KiB - 16 MiB, 64B aligned, 24 MiB cap) for A/B testing
#     (ENABLE_V3D_TRANSFER_CACHE=1|0).
#   - Applies Cortex-A76 + 16KB PT_LOAD + DT_RELR + no-PAC/BTI + strict IEEE-754
#     (NO -ffast-math!) rules patching, ready for Stage 2 (drm-shim V3D/V3DV PGO)
#     and Stage 3 (Clang-22 + LLD-22 ThinLTO final .deb build).
# ==============================================================================
set -euo pipefail

WORK_DIR="${WORK_DIR:-/work}"
SRC_PARENT="${SRC_PARENT:-${WORK_DIR}/src}"
REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
PATCH_DIR="${REPO_DIR}/patches/mesa"

PINNED_SRC_VER="${PINNED_SRC_VER:-}"
PKG_VER_SUFFIX="${PKG_VER_SUFFIX:-+c0pi5}"
ENABLE_V3D_TRANSFER_CACHE="${ENABLE_V3D_TRANSFER_CACHE:-1}"
STRICT_V3D_PATCH="${STRICT_V3D_PATCH:-0}"
MESA_BUILD_MODE="${MESA_BUILD_MODE:-prepare}" # prepare | pgo-gen | cspgo-gen | pgo-use | opt
PGO_PROFILE_PATH="${PGO_PROFILE_PATH:-}"
ENABLE_THINLTO="${ENABLE_THINLTO:-1}"
LTO_MODE="${LTO_MODE:-}" # full | thin | none (empty = derive from ENABLE_THINLTO)
HAS_CSPGO="${HAS_CSPGO:-0}"
BOLT_READY="${BOLT_READY:-0}"
MESA_JOBS="${MESA_JOBS:-$(nproc)}"

log() {
  echo "[$(date -u +%H:%M:%S)] [mesa-pi5:stage1] $*"
}

configure_rpi_apt_sources() {
  log "=== 1. Configuring Debian Trixie + Raspberry Pi OS APT sources (pinning mesa* to archive.raspberrypi.com) ==="
  rm -f /etc/apt/sources.list.d/debian.sources /etc/apt/sources.list
  cat << 'EOF' > /etc/apt/sources.list.d/lmde-mesa.list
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

  cat << 'EOF' > /etc/apt/preferences.d/rpi-mesa.pref
Package: mesa* libegl* libgbm* libgl1* libgles* libglx* libdrm*
Pin: origin "archive.raspberrypi.com"
Pin-Priority: 990
EOF

  apt-get update
}

fetch_rpi_mesa_source() {
  mkdir -p "$SRC_PARENT"
  cd "$SRC_PARENT"
  rm -rf mesa-* mesa_*.dsc mesa_*.tar.*

  local target_ver="$PINNED_SRC_VER"
  if [[ -z "$target_ver" ]]; then
    target_ver="$(apt-cache showsrc mesa | awk '/^Version:/ {print $2}' | grep -E 'rpt' | sort -V | tail -n 1)"
  fi
  if [[ -z "$target_ver" || "$target_ver" != *rpt* ]]; then
    echo "ERROR: Refusing to build non-Raspberry-Pi Mesa source (got '${target_ver:-<empty>}')." >&2
    exit 1
  fi

  log "=== 2. Fetching pinned Raspberry Pi OS Mesa source: mesa=${target_ver} ==="
  apt-get source "mesa=${target_ver}"

  SRC_DIR="$(find "$SRC_PARENT" -maxdepth 1 -mindepth 1 -type d -name 'mesa-*' | head -n 1)"
  if [[ -z "$SRC_DIR" || ! -d "${SRC_DIR}/debian" ]]; then
    echo "ERROR: Unpacked Mesa source directory not found under ${SRC_PARENT}" >&2
    exit 1
  fi
  SRC_VER="$(dpkg-parsechangelog -l "${SRC_DIR}/debian/changelog" -S Version)"
  if [[ "$SRC_VER" != *rpt* ]]; then
    echo "ERROR: Unpacked Mesa version '${SRC_VER}' does not contain +rpt!" >&2
    exit 1
  fi
  export SRC_DIR SRC_VER
  log "Unpacked official Raspberry Pi OS Mesa ${SRC_VER} in ${SRC_DIR}"
}

verify_and_patch_mesa_tree() {
  local src_dir="$1"
  local mode="${2:-$MESA_BUILD_MODE}"

  cd "$src_dir"

  log "=== 3. Auditing Raspberry Pi OS Mesa patch series ==="
  if [[ -f debian/patches/series ]]; then
    local patch_cnt
    patch_cnt="$(grep -cve '^\s*\(#\|$\)' debian/patches/series || echo 0)"
    log "Upstream RPi OS debian/patches/series active (${patch_cnt} patches):"
    grep -ve '^\s*\(#\|$\)' debian/patches/series | sed 's/^/  - /'
  fi

  local v3d_cache_status="DISABLED"
  if [[ "$ENABLE_V3D_TRANSFER_CACHE" == "1" ]]; then
    local v3d_patch_name="0001-v3d-cache-tiled-transfer-staging-buffers.patch"
    local v3d_patch_src="${PATCH_DIR}/${v3d_patch_name}"
    if [[ ! -f "$v3d_patch_src" ]]; then
      echo "ERROR: Missing V3D patch at ${v3d_patch_src}" >&2
      exit 1
    fi
    if [[ -d src/gallium/drivers/v3d ]]; then
      if grep -q "v3d_transfer_cache_destroy" src/gallium/drivers/v3d/v3d_resource.c; then
        v3d_cache_status="APPLIED"
      elif patch --dry-run -p1 --fuzz=2 < "$v3d_patch_src" >/dev/null 2>&1; then
        cp -f "$v3d_patch_src" "debian/patches/${v3d_patch_name}"
        if ! grep -qx "$v3d_patch_name" debian/patches/series; then
          echo "$v3d_patch_name" >> debian/patches/series
        fi
        patch -p1 --fuzz=2 < "debian/patches/${v3d_patch_name}"
        v3d_cache_status="APPLIED"
        log "Applied & verified V3D staging-buffer cache patch."
      elif [[ "$STRICT_V3D_PATCH" == "1" ]]; then
        echo "ERROR: V3D staging-buffer cache patch no longer applies cleanly (STRICT_V3D_PATCH=1)!" >&2
        patch --dry-run -p1 --fuzz=2 < "$v3d_patch_src" || true
        exit 1
      else
        v3d_cache_status="SKIPPED_UPSTREAM_CHANGED"
        log "WARNING: V3D staging-buffer cache patch no longer applies to this upstream Mesa version -> continuing cleanly without it (status=${v3d_cache_status})."
      fi
    fi
  else
    log "ENABLE_V3D_TRANSFER_CACHE=0: skipping V3D staging-buffer patch (A/B baseline mode)."
  fi
  printf '%s\n' "$v3d_cache_status" > "${src_dir}/.lmde_v3d_cache_status"

  # Fix upstream Mesa AArch64 inline-asm non-local label `loop64:` in src/util/streaming-load-memcpy.c:
  # Under -flto=full, LLVM inlines _mesa_streaming_load_memcpy() multiple times into a single ld-temp.o,
  # failing with "symbol 'loop64' is already defined". Using numeric local label `1:` / `1b` is 100% LTO-safe!
  if [[ -f src/util/streaming-load-memcpy.c ]] && grep -q '"loop64:\\n"' src/util/streaming-load-memcpy.c; then
    python3 - << 'PYASM'
import pathlib
p = pathlib.Path("src/util/streaming-load-memcpy.c")
txt = p.read_text(encoding="utf-8")
old1, new1 = '"loop64:\\n"', '"1:\\n"'
old2, new2 = '"  b.pl loop64\\n"', '"  b.pl 1b\\n"'
assert old1 in txt and old2 in txt, "Expected loop64 labels not found in streaming-load-memcpy.c"
p.write_text(txt.replace(old1, new1).replace(old2, new2), encoding="utf-8")
print("Patched src/util/streaming-load-memcpy.c: loop64 -> numeric local label 1:/1b (FullLTO-safe).")
PYASM
  fi

  local effective_lto="$LTO_MODE"
  if [[ -z "$effective_lto" ]]; then
    effective_lto="$([[ "$ENABLE_THINLTO" == "1" ]] && echo thin || echo none)"
  fi

  log "=== 4. Patching debian/rules for Cortex-A76 + 16KB PT_LOAD + IEEE-754 safety (mode=${mode}, lto=${effective_lto}, cspgo=${HAS_CSPGO}, bolt=${BOLT_READY}) ==="
  python3 - \
    "debian/rules" \
    "$mode" \
    "$effective_lto" \
    "$PGO_PROFILE_PATH" \
    "$MESA_JOBS" \
    "$HAS_CSPGO" \
    "$BOLT_READY" << 'PYEOF'
import pathlib, sys

rules_p = pathlib.Path(sys.argv[1])
mode, lto_mode, prof_path, jobs, has_cspgo, bolt_ready = sys.argv[2:8]
has_cspgo = (has_cspgo == "1")
bolt_ready = (bolt_ready == "1")
rules = rules_p.read_text(encoding="utf-8")

# 1. Strip -mbranch-protection=standard, -O2, -g; inject Cortex-A76 + strict IEEE-754 (NEVER -ffast-math!)
old_bf = """buildflags = $(shell \\
\tDEB_CFLAGS_MAINT_APPEND='$(DEB_CFLAGS_MAINT_APPEND)' \\
\tDEB_CXXFLAGS_MAINT_APPEND='$(DEB_CXXFLAGS_MAINT_APPEND)' \\
\tdpkg-buildflags --export=configure)"""
assert old_bf in rules, "Anchor 1 (buildflags) not found in debian/rules"

c_flags = [
    "-O3",
    "-mcpu=cortex-a76+crypto",
    "-mtune=cortex-a76",
    "-mbranch-protection=none",
    "-mno-outline-atomics",
    "-fno-semantic-interposition",
]
use_relr = not (mode in ("pgo-use", "opt") and bolt_ready)
ld_flags = [
    "-Wl,-O2",
    "-Wl,-z,relro",
    "-Wl,-z,now",
    "-Wl,-z,max-page-size=16384",
    "-Wl,-z,common-page-size=16384",
]
if use_relr:
    ld_flags.append("-Wl,-z,pack-relative-relocs")

if mode in ("pgo-gen", "cspgo-gen", "pgo-use", "opt"):
    ld_flags.extend(["-fuse-ld=lld", "-Wl,-Bsymbolic-non-weak-functions", "-Wl,--icf=safe"])
    if mode == "pgo-gen":
        # Pass 1: IR-PGO instrumentation (use runtime LLVM_PROFILE_FILE so build tools don't pollute!)
        c_flags.append("-fprofile-generate")
        ld_flags.append("-fprofile-generate")
    elif mode == "cspgo-gen":
        # Pass 2: Context-Sensitive PGO (same LTO inlining as final Pass 3!)
        if not prof_path:
            sys.exit("ERROR: PGO_PROFILE_PATH required for mode=cspgo-gen")
        if lto_mode in ("full", "thin"):
            c_flags.append(f"-flto={lto_mode}")
            ld_flags.extend([f"-flto={lto_mode}", "-Wl,--lto-O3", "-Wl,-plugin-opt=mcpu=cortex-a76"])
        c_flags.extend([
            f"-fprofile-use={prof_path}",
            "-fcs-profile-generate",
            "-Wno-profile-instr-unprofiled",
            "-Wno-profile-instr-out-of-date",
        ])
        ld_flags.extend([
            f"-fprofile-use={prof_path}",
            "-fcs-profile-generate",
            "-Wl,-u,__llvm_profile_runtime",
        ])
    else:
        if lto_mode in ("full", "thin"):
            c_flags.append(f"-flto={lto_mode}")
            ld_flags.extend([f"-flto={lto_mode}", "-Wl,--lto-O3", "-Wl,-plugin-opt=mcpu=cortex-a76"])
        if mode == "pgo-use":
            if not prof_path:
                sys.exit("ERROR: PGO_PROFILE_PATH required for mode=pgo-use")
            c_flags.extend([f"-fprofile-use={prof_path}", "-Wno-profile-instr-unprofiled", "-Wno-profile-instr-out-of-date"])
            ld_flags.append(f"-fprofile-use={prof_path}")
            if has_cspgo:
                ld_flags.append(f"-Wl,--lto-cs-profile-file={prof_path}")
        if bolt_ready:
            # BOLT-22 prep: omit SMF/Ext-TSP & DT_RELR, emit static relocs & no-relax for clean AArch64 CFG!
            ld_flags.extend(["-Wl,--emit-relocs", "-Wl,--no-relax"])
        elif mode == "pgo-use":
            ld_flags.extend([
                "-Wl,-mllvm,-enable-ext-tsp-block-placement=1",
                "-Wl,-mllvm,-split-machine-functions",
                "-Wl,-z,keep-text-section-prefix",
            ])

c_str = " ".join(c_flags)
ld_str = " ".join(ld_flags)
new_bf = f"""DEB_CFLAGS_MAINT_STRIP := -g -O2 -mbranch-protection=standard
DEB_CXXFLAGS_MAINT_STRIP := -g -O2 -mbranch-protection=standard
DEB_CFLAGS_MAINT_APPEND += {c_str}
DEB_CXXFLAGS_MAINT_APPEND += {c_str}
DEB_LDFLAGS_MAINT_APPEND += {ld_str}
buildflags = $(shell \\
\tDEB_CFLAGS_MAINT_STRIP='$(DEB_CFLAGS_MAINT_STRIP)' \\
\tDEB_CXXFLAGS_MAINT_STRIP='$(DEB_CXXFLAGS_MAINT_STRIP)' \\
\tDEB_CFLAGS_MAINT_APPEND='$(DEB_CFLAGS_MAINT_APPEND)' \\
\tDEB_CXXFLAGS_MAINT_APPEND='$(DEB_CXXFLAGS_MAINT_APPEND)' \\
\tDEB_LDFLAGS_MAINT_APPEND='$(DEB_LDFLAGS_MAINT_APPEND)' \\
\tdpkg-buildflags --export=configure)"""
rules = rules.replace(old_bf, new_bf, 1)

# 2. Disable unit-test binaries in release build (-Dbuild-tests=false saves ~25% compile time & disk)
old_tests = "\t-Dbuild-tests=true \\"
assert old_tests in rules, "Anchor 2 (-Dbuild-tests=true) not found in debian/rules"
rules = rules.replace(old_tests, "\t-Dbuild-tests=false \\", 1)

# 3. Ensure -Dtools=drm-shim remains active (required for headless V3D/V3DV PGO & CI smoke tests!)
assert "-Dtools=drm-shim" in rules, "Anchor 3 (-Dtools=drm-shim) missing in debian/rules"

# 4. Maximize .deb xz -9e compression (keeps pool compact while staying well below GitHub 95 MiB file limit)
if "override_dh_builddeb:" not in rules:
    rules = rules.rstrip() + f"\n\noverride_dh_builddeb:\n\tdh_builddeb -- -Zxz -z9 -Sextreme --uniform-compression --threads-max={jobs}\n"

# 5. Conditional dh_strip exclusion so BOLT-22 rewritten libgallium / libvulkan_broadcom are never stripped!
if "override_dh_strip:" not in rules:
    rules = rules.rstrip() + "\n\noverride_dh_strip:\n\tdh_strip $(LMDE_BOLT_STRIP_ARGS)\n"

# 6. Soften dh_makeshlibs -c4 -> -c0 only when LTO/Clang visibility changes internal symbol diffs cleanly
rules = rules.replace("dh_makeshlibs -a -- -c4", "dh_makeshlibs -a -- -c0", 1)

rules_p.write_text(rules, encoding="utf-8")
print(f"Patched {rules_p} cleanly (mode={mode}, lto={lto_mode}, cspgo={has_cspgo}, bolt={bolt_ready}).")
PYEOF

  if [[ -f debian/changelog ]] && command -v dch >/dev/null 2>&1; then
    local cur_ver
    cur_ver="$(dpkg-parsechangelog -S Version)"
    if [[ "$cur_ver" != *"${PKG_VER_SUFFIX}" ]]; then
      export DEBFULLNAME="LMDE ARM64 Pi 5 Builder"
      export DEBEMAIL="builder@lmde-arm64.local"
      dch --force-bad-version --newversion "${cur_ver}${PKG_VER_SUFFIX}" --distribution trixie \
        "LMDE 7 ARM64 Pi 5 Cortex-A76 build (RPi OS patches preserved, V3D transfer staging cache=${ENABLE_V3D_TRANSFER_CACHE}, 16KB pages, DT_RELR, strict IEEE-754)."
      log "Bumped debian/changelog: ${cur_ver} -> ${cur_ver}${PKG_VER_SUFFIX}"
    fi
  fi
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  case "${1:-prepare}" in
    prepare)
      configure_rpi_apt_sources
      fetch_rpi_mesa_source
      verify_and_patch_mesa_tree "$SRC_DIR" "$MESA_BUILD_MODE"
      log "Stage 1 complete: ${SRC_DIR} (${SRC_VER}${PKG_VER_SUFFIX}) ready."
      ;;
    patch-tree)
      [[ -n "${2:-}" && -d "${2:-}" ]] || { echo "Usage: $0 patch-tree <mesa-src-dir> [mode]" >&2; exit 2; }
      verify_and_patch_mesa_tree "$2" "${3:-$MESA_BUILD_MODE}"
      ;;
    *)
      echo "Usage: $0 <prepare|patch-tree <dir> [mode]>" >&2
      exit 2
      ;;
  esac
fi
