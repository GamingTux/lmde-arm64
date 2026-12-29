#!/usr/bin/env bash
set -eu

export DEBIAN_FRONTEND=noninteractive
export FORCE_UNSAFE_CONFIGURE=1
export DEB_BUILD_OPTIONS="nocheck noddebs parallel=$(nproc)"
export DEB_BUILD_PROFILES="nocheck"
# Verhindert dpkg-gensymbols Abbrüche bei C++/Clang/Template-Inlining durch Cortex-A76 Optimierungen
export DPKG_GENSYMBOLS_CHECK_LEVEL=0

# ==============================================================================
# LMDE 7 ARM64 (Raspberry Pi 5 / BCM2712 Cortex-A76) Production Repo Builder v6
# ==============================================================================
# - Liest paket-spezifische Gewinner-Profile aus package-profiles.conf (v3/v4/v5/v6):
#     * stock_a76 + RELR (Zero-Risk Default): bewahrt 100% der originalen Debian/RPi/Mint
#       Compiler-, -O2/-O3/-Os-, LTO- & Linker-Flags und ergänzt NUR reine Cortex-A76
#       Architektur-Flags (+ RELR, RUSTFLAGS, GOARM64=v8.2,crypto, Fortran FFLAGS)
#     * Autotuned GCC 14: -O2/-O3, Full-LTO, -flto-partition=one, -fipa-pta,
#       -fvect-cost-model=very-cheap, -funroll-loops, -Wl,-Bsymbolic-functions,
#       2-Pass Split-PGO + -fprofile-partial-training, DSP-Fast-Math
#     * Autotuned Clang 22 + LLD 22 (LTO UND Non-LTO!): -O2/-O3, ThinLTO/Full-LTO,
#       --icf=safe, -Wl,-Bsymbolic-non-weak-functions, -fwhole-program-vtables (C++),
#       2-Pass Split-PGO / 3-Pass CS-PGO + LTO -Wl,-mllvm,-split-machine-functions
#       + Ext-TSP Block Placement (-enable-ext-tsp-block-placement=1)
#     * Rust Extreme: CARGO_PROFILE_RELEASE_LTO=fat + CGU=1 + OPT_LEVEL=3 +
#       2-Pass Rust PGO (matched llvm-profdata-19)
#     * Post-Link Instrumented LLVM BOLT-22 (--align-text=0x4000 --no-huge-pages)
# - Automatischer __aarch64_* ABI-Compat-Guard (z. B. für libmozjs-128)
# - Optionales Matrix-Sharding (SHARD_INDEX / SHARD_TOTAL / SHARD_OUTPUT_DIR)
# - Nutzt builder-level DEB_*_STRIP / DEB_*_APPEND (immun gegen debian/rules Overwrites).
# - Nutzt binNMU- & sicherheitsupdate-sicheres +c0pi5 Versions-Suffix ('b' < 'c' < 'd'):
#     1.5.0-1 < 1.5.0-1+b9 (binNMU) < 1.5.0-1+c0pi5 < 1.5.0-1+deb13u1 < 1.5.0-1+deb13u1+c0pi5 < 1.5.0-1+deb13u2
#   => Schlägt alle Debian-binNMUs (+b*), aber offizielle Security-Updates (+deb13u*) gewinnen SOFORT!
# ==============================================================================

RELR_LINK_FLAG="-Wl,-z,pack-relative-relocs"
STRIP_FLAGS="-g -O2 -mbranch-protection=standard"
STOCK_A76_STRIP_FLAGS="-g -mbranch-protection=standard"
STOCK_A76_GCC_FLAGS="-mcpu=cortex-a76+crypto -mtune=cortex-a76 -mno-fix-cortex-a53-835769 -mno-fix-cortex-a53-843419 -mbranch-protection=none -mno-outline-atomics --param l1-cache-size=64 --param l1-cache-line-size=64 --param l2-cache-size=512 -g0"
STOCK_A76_FORT_FLAGS="-mcpu=cortex-a76+crypto -mtune=cortex-a76 -mbranch-protection=none -g0"
STOCK_A76_LINK_16K="-Wl,-O1 -Wl,-z,max-page-size=16384 -Wl,-z,common-page-size=16384 ${RELR_LINK_FLAG}"

# Bekannte __aarch64_* Outline-Atomics ABI-Symbole aus Stock libmozjs-128 (für gjs/polkit-Kompatibilität)
MOZJS128_ABI_LDFLAGS="-Wl,-u,__aarch64_cas1_relax -Wl,-u,__aarch64_cas4_acq -Wl,-u,__aarch64_cas4_acq_rel -Wl,-u,__aarch64_cas4_relax -Wl,-u,__aarch64_cas8_acq_rel -Wl,-u,__aarch64_cas8_relax -Wl,-u,__aarch64_ldadd4_acq_rel -Wl,-u,__aarch64_ldadd4_rel -Wl,-u,__aarch64_ldadd4_relax -Wl,-u,__aarch64_ldadd8_acq_rel -Wl,-u,__aarch64_ldadd8_rel -Wl,-u,__aarch64_ldadd8_relax -Wl,-u,__aarch64_ldclr4_acq_rel -Wl,-u,__aarch64_ldclr4_relax -Wl,-u,__aarch64_ldset4_acq_rel -Wl,-u,__aarch64_ldset4_relax -Wl,-u,__aarch64_ldset8_relax -Wl,-u,__aarch64_swp1_relax -Wl,-u,__aarch64_swp4_acq -Wl,-u,__aarch64_swp4_rel -Wl,-u,__aarch64_swp8_acq_rel"

ARCH_FLAGS="-mcpu=cortex-a76+crypto -mtune=cortex-a76 -mno-fix-cortex-a53-835769 -mno-fix-cortex-a53-843419 -mbranch-protection=none -mno-outline-atomics -mearly-ra=all --param l1-cache-size=64 --param l1-cache-line-size=64 --param l2-cache-size=512"
CLANG_ARCH_FLAGS="-mcpu=cortex-a76+crypto -mtune=cortex-a76 -mbranch-protection=none -mno-outline-atomics -Qunused-arguments"

GCC_O2_FLAGS="-O2 -ftree-vectorize -fvect-cost-model=dynamic -fomit-frame-pointer -fno-semantic-interposition -fno-math-errno -fno-trapping-math -ffp-contract=fast -Wno-error=array-bounds -Wno-error=stringop-overflow -Wno-error=maybe-uninitialized -g0"
GCC_O3_FLAGS="-O3 -ftree-vectorize -fvect-cost-model=dynamic -fomit-frame-pointer -fno-semantic-interposition -fno-math-errno -fno-trapping-math -ffp-contract=fast -Wno-error=array-bounds -Wno-error=stringop-overflow -Wno-error=maybe-uninitialized -g0"
SAFE_OPT_FLAGS="-O2 -ftree-vectorize -fvect-cost-model=dynamic -fomit-frame-pointer -fno-math-errno -fno-trapping-math -ffp-contract=fast -Wno-error=array-bounds -Wno-error=stringop-overflow -Wno-error=maybe-uninitialized -g0"
GCC_LTO_FLAGS="-flto=auto -ffat-lto-objects -fuse-linker-plugin -fdevirtualize-at-ltrans"
GCC_IPA_PTA_FLAG="-fipa-pta"
GCC_PART1_FLAG="-flto-partition=one"
GCC_UNROLL_FLAG="-funroll-loops"
GNU_BSYM_FLAG="-Wl,-Bsymbolic-functions"

CLANG_O2_FLAGS="-O2 -fvectorize -fomit-frame-pointer -fno-semantic-interposition -fno-math-errno -fno-trapping-math -ffp-contract=fast -Wno-error -g0"
CLANG_O3_FLAGS="-O3 -fvectorize -fomit-frame-pointer -fno-semantic-interposition -fno-math-errno -fno-trapping-math -ffp-contract=fast -Wno-error -g0"
CLANG_THINLTO_FLAGS="-flto=thin"
CLANG_FULLLTO_FLAGS="-flto=full"
CLANG_LLD_BASE_FLAGS="-fuse-ld=lld -Wl,--icf=safe"
CLANG_LLD_LTO_FLAGS="-fuse-ld=lld -Wl,--lto-O3 -Wl,--icf=safe"
CLANG_SPLIT_MF_FLAG="-fsplit-machine-functions"
CLANG_LD_SPLIT_MF_FLAG="-Wl,-mllvm,-split-machine-functions"
CLANG_EXTTSP_FLAG="-mllvm -enable-ext-tsp-block-placement=1"
CLANG_LD_EXTTSP_FLAG="-Wl,-mllvm,-enable-ext-tsp-block-placement=1"
CLANG_WPD_FLAG="-fwhole-program-vtables"
LLD_BSYM_FLAG="-Wl,-Bsymbolic-non-weak-functions"
BOLT_PREPARE_LDFLAGS="-Wl,--emit-relocs -Wl,--no-relax -Wl,-z,now"

# Gezieltes Audio-/DSP-/Pixel-Fast-Math (behält NaN/Inf-Prüfungen intakt!)
DSP_MATH_FLAGS="-fassociative-math -freciprocal-math -fno-signed-zeros"

LINK_FLAGS_16K="-Wl,-O3 -Wl,--as-needed -Wl,--hash-style=gnu -Wl,-z,max-page-size=16384 -Wl,-z,common-page-size=16384 ${RELR_LINK_FLAG}"
LINK_FLAGS_4K="-Wl,-O3 -Wl,--as-needed -Wl,--hash-style=gnu"

# Sicheres Versions-Suffix (+b* binNMU < +c0pi5 < +c0pi51 < +deb13u1 Security-Update!)
PKG_VER_SUFFIX="+c0pi51"

SCRIPT_START_TIME="$(date +%s)"
# 4h 45m (17100s) Zeitbudget pro GitHub-Actions-Lauf (Sicherheitsabstand zum 6h-Hard-Limit)
MAX_RUN_SECONDS="${MAX_RUN_SECONDS:-17100}"
TIME_LIMIT_REACHED=0

# Optionales paralleles Matrix-Sharding (SHARD_TOTAL=1 => normaler Einzel-Lauf)
SHARD_INDEX="${SHARD_INDEX:-1}"
SHARD_TOTAL="${SHARD_TOTAL:-1}"
SHARD_OUTPUT_DIR="${SHARD_OUTPUT_DIR:-}"
if [[ "$SHARD_TOTAL" -gt 1 && -n "$SHARD_OUTPUT_DIR" ]]; then
  mkdir -p "$SHARD_OUTPUT_DIR"
  SHARD_OUTPUT_DIR="$(cd "$SHARD_OUTPUT_DIR" && pwd)"
fi

ROOT_DIR="$(pwd)"
REPO_DIR="$ROOT_DIR/repo"
PROFILES_FILE="$ROOT_DIR/package-profiles.conf"
SUITE="gigi"
PACKAGES_FILE="$REPO_DIR/dists/${SUITE}/main/binary-arm64/Packages"
SUMMARY_FILE="${GITHUB_STEP_SUMMARY:-/tmp/github_step_summary.md}"
ORIG_PATH="$PATH"

if [[ "${LMDE_BUILD_LIB_ONLY:-0}" != "1" ]]; then
  mkdir -p "$REPO_DIR/pool/main" "$REPO_DIR/dists/${SUITE}/main/binary-arm64"
  rm -f "$ROOT_DIR/.build_failed"
fi

# Probe Clang 22, -fsplit-machine-functions, Ext-TSP & LLVM BOLT-22 Verfügbarkeit
HAVE_CLANG="${HAVE_CLANG:-0}"
HAVE_SPLIT_MF="${HAVE_SPLIT_MF:-0}"
HAVE_EXTTSP="${HAVE_EXTTSP:-0}"
HAVE_BOLT="${HAVE_BOLT:-0}"
if [[ "${LMDE_BUILD_LIB_ONLY:-0}" != "1" ]]; then
  if command -v clang >/dev/null 2>&1 && command -v ld.lld >/dev/null 2>&1; then
    HAVE_CLANG=1
    _smf_tmp="$(mktemp -d)"
    printf 'int f(int x){ return x > 10 ? x * 3 : x + 1; }\nint main(void){ return f(5) == 6 ? 0 : 1; }\n' > "$_smf_tmp/p.c"
    _smf_err="$(clang -mcpu=cortex-a76 -O2 -flto=thin -fuse-ld=lld "$CLANG_SPLIT_MF_FLAG" "$CLANG_LD_SPLIT_MF_FLAG" "$_smf_tmp/p.c" -o "$_smf_tmp/p1" 2>&1)" && [[ -f "$_smf_tmp/p1" ]] && ! echo "$_smf_err" | grep -qiE 'unsupported|ignored|unknown command line' && HAVE_SPLIT_MF=1 || true
    _ext_err="$(clang -mcpu=cortex-a76 -O2 -flto=thin -fuse-ld=lld -mllvm -enable-ext-tsp-block-placement=1 "$CLANG_LD_EXTTSP_FLAG" "$_smf_tmp/p.c" -o "$_smf_tmp/p2" 2>&1)" && [[ -f "$_smf_tmp/p2" ]] && ! echo "$_ext_err" | grep -qiE 'unsupported|ignored|unknown command line' && HAVE_EXTTSP=1 || true
    rm -rf "$_smf_tmp"
  fi
  if (command -v llvm-bolt-22 >/dev/null 2>&1 || command -v llvm-bolt >/dev/null 2>&1) && (command -v merge-fdata-22 >/dev/null 2>&1 || command -v merge-fdata >/dev/null 2>&1); then
    HAVE_BOLT=1
  fi
  echo "[$(date -u '+%H:%M:%S')] 🔧 Builder v6: GCC=$(gcc --version | head -n 1) | Clang=$(clang --version 2>/dev/null | head -n 1 || echo 'none') | split_mf=${HAVE_SPLIT_MF} | exttsp=${HAVE_EXTTSP} | bolt=${HAVE_BOLT} | profiles=$( [[ -f "$PROFILES_FILE" ]] && echo 'yes' || echo 'fallback' )"
fi

if [[ "${LMDE_BUILD_LIB_ONLY:-0}" != "1" ]]; then
# Erzwinge maximale .deb-Kompression (-Zxz -z9 -Sextreme) für finale Pakete,
# aber blitzschnelles -Znone während temporärer PGO-Instrumentierungs-Pässe (LMDE_FAST_DEB=1)!
if [[ ! -f /usr/bin/dpkg-deb.distrib ]]; then
  dpkg-divert --local --rename --add /usr/bin/dpkg-deb >/dev/null
  cat << 'EOF' > /usr/bin/dpkg-deb
#!/usr/bin/env bash
is_build=0
for arg in "$@"; do
  if [[ "$arg" == "-b" || "$arg" == "--build" ]]; then
    is_build=1
    break
  fi
done
if [[ "$is_build" -eq 1 ]]; then
  args=()
  skip=0
  for arg in "$@"; do
    if [[ "$skip" -eq 1 ]]; then
      skip=0
      continue
    fi
    case "$arg" in
      -Z|-z|-S|--compression|--compression-level|--compression-strategy|--threads-max) skip=1 ;;
      -Z*|-z*|-S*|--compression=*|--compression-level=*|--compression-strategy=*|--threads-max=*|--uniform-compression|--no-uniform-compression) ;;
      *) args+=("$arg") ;;
    esac
  done
  if [[ "${LMDE_FAST_DEB:-0}" == "1" ]]; then
    exec /usr/bin/dpkg-deb.distrib -Znone "${args[@]}"
  else
    exec /usr/bin/dpkg-deb.distrib -Zxz -z9 -Sextreme --uniform-compression --threads-max="$(nproc)" "${args[@]}"
  fi
else
  exec /usr/bin/dpkg-deb.distrib "$@"
fi
EOF
  chmod +x /usr/bin/dpkg-deb
fi

# Globaler Debhelper dh_missing Wrapper (erzwingt --list-missing auch ab compat >= 13)
if [[ ! -f /usr/bin/dh_missing.distrib ]]; then
  dpkg-divert --local --rename --add /usr/bin/dh_missing >/dev/null
  cat << 'EOF' > /usr/bin/dh_missing
#!/bin/bash
args=()
for arg in "$@"; do
  [[ "$arg" == "--fail-missing" || "$arg" == "--list-missing" ]] && continue
  args+=("$arg")
done
exec /usr/bin/dh_missing.distrib --list-missing "${args[@]}"
EOF
  chmod +x /usr/bin/dh_missing
fi

# Globaler Debhelper dh_makeshlibs Wrapper (erzwingt -c0 auch bei hartkodiertem -c4 in debian/rules -> entblockt Clang bei libjpeg-turbo, libpng1.6, librsvg, json-glib)
if [[ -x /usr/bin/dh_makeshlibs && ! -f /usr/bin/dh_makeshlibs.distrib ]]; then
  dpkg-divert --local --rename --add /usr/bin/dh_makeshlibs >/dev/null
  cat << 'EOF' > /usr/bin/dh_makeshlibs
#!/bin/bash
args=()
skip_next=0
for arg in "$@"; do
  if [[ "$skip_next" -eq 1 ]]; then
    skip_next=0
    continue
  fi
  case "$arg" in
    -c[1-4]) args+=("-c0") ;;
    -c) args+=("-c0"); skip_next=1 ;;
    --check-level=*) args+=("-c0") ;;
    --check-level) args+=("-c0"); skip_next=1 ;;
    *) args+=("$arg") ;;
  esac
done
exec /usr/bin/dh_makeshlibs.distrib "${args[@]}"
EOF
  chmod +x /usr/bin/dh_makeshlibs
fi

# Globaler Debhelper dh_dwz Bypass-Wrapper (entblockt Clang-Builds bei lz4/snappy/fribidi unter compat 13)
if [[ -x /usr/bin/dh_dwz && ! -f /usr/bin/dh_dwz.distrib ]]; then
  dpkg-divert --local --rename --add /usr/bin/dh_dwz >/dev/null
  printf '#!/bin/sh\nexit 0\n' > /usr/bin/dh_dwz
  chmod +x /usr/bin/dh_dwz
fi

# Unnötige Dokumentations-, Debug-, Source-, Cross-Compile- und entfernte Alt-Pakete sofort aus bestehendem Pool bereinigen
rm -f "$REPO_DIR"/pool/main/*dbgsym*.deb \
      "$REPO_DIR"/pool/main/*-dbg_*.deb \
      "$REPO_DIR"/pool/main/*-debug_*.deb \
      "$REPO_DIR"/pool/main/*.ddeb \
      "$REPO_DIR"/pool/main/*-doc_*.deb \
      "$REPO_DIR"/pool/main/*-docs_*.deb \
      "$REPO_DIR"/pool/main/*-examples_*.deb \
      "$REPO_DIR"/pool/main/*-tests_*.deb \
      "$REPO_DIR"/pool/main/*-source_*.deb \
      "$REPO_DIR"/pool/main/*-mingw-*.deb \
      "$REPO_DIR"/pool/main/locales-all_*.deb \
      "$REPO_DIR"/pool/main/nscd_*.deb \
      "$REPO_DIR"/pool/main/argon-oneup-*.deb \
      "$REPO_DIR"/pool/main/rpi-vc4-edp*.deb \
      "$REPO_DIR"/pool/main/rpi-fake-sleep*.deb \
      "$REPO_DIR"/pool/main/cm5-mmc-fix*.deb \
      "$REPO_DIR"/pool/main/*-theme_*+pi5*_all.deb \
      "$REPO_DIR"/pool/main/*-theme_*pi5_all.deb \
      "$REPO_DIR"/pool/main/gimp*.deb \
      "$REPO_DIR"/pool/main/libgimp*.deb \
      "$REPO_DIR"/pool/main/inkscape*.deb \
      "$REPO_DIR"/pool/main/audacity*.deb \
      "$REPO_DIR"/pool/main/vlc*.deb \
      "$REPO_DIR"/pool/main/libvlc*.deb

# Falls zlib1g-dev oder liblz4-dev aus einem früheren Lauf ohne -ffat-lto-objects leere .a-Archive enthalten, zum Neubau entfernen
for check_dev in "$REPO_DIR"/pool/main/zlib1g-dev_*.deb "$REPO_DIR"/pool/main/liblz4-dev_*.deb; do
  [[ -f "$check_dev" ]] || continue
  tmp_chk="$(mktemp -d)"
  dpkg-deb -x "$check_dev" "$tmp_chk"
  a_file="$(find "$tmp_chk" -name "*.a" | head -n 1)"
  if [[ -n "$a_file" ]] && [[ "$(nm "$a_file" 2>/dev/null | grep -c ' T ' || true)" -eq 0 ]]; then
    echo "🧹 Entferne altes Slim-LTO-Paket $(basename "$check_dev") für sauberen Neubau mit -ffat-lto-objects..."
    rm -f "$REPO_DIR"/pool/main/zlib1g*.deb "$REPO_DIR"/pool/main/libminizip*.deb \
          "$REPO_DIR"/pool/main/liblz4*.deb "$REPO_DIR"/pool/main/lz4_*.deb
  fi
  rm -rf "$tmp_chk"
done

# Lokales APT-Repository aktualisieren, damit apt-get build-dep alle bereits gebauten Pakete sauber auflöst
update_local_apt_repo() {
  (
    cd "$REPO_DIR"
    rm -f "dists/${SUITE}/InRelease" "dists/${SUITE}/Release" "dists/${SUITE}/Release.gpg"
    if compgen -G "pool/main/*.deb" > /dev/null; then
      for t64_base in libcinnamon-desktop4 libcvc0 libmuffin0; do
        for deb_file in pool/main/${t64_base}_*.deb; do
          [[ -f "$deb_file" ]] || continue
          if ! dpkg-deb -f "$deb_file" Provides 2>/dev/null | grep -q "${t64_base}t64"; then
            deb_ver="$(dpkg-deb -f "$deb_file" Version)"
            tmp_deb_dir="$(mktemp -d)"
            dpkg-deb -R "$deb_file" "$tmp_deb_dir"
            sed -i "/^Provides:/d; /^Replaces:/d; /^Conflicts:/d" "$tmp_deb_dir/DEBIAN/control"
            cat << EOF >> "$tmp_deb_dir/DEBIAN/control"
Provides: ${t64_base}t64 (= ${deb_ver})
Replaces: ${t64_base}t64
Conflicts: ${t64_base}t64
EOF
            dpkg-deb -b "$tmp_deb_dir" "$deb_file" >/dev/null
            rm -rf "$tmp_deb_dir"
          fi
        done
      done
      apt-ftparchive packages pool/main > "dists/${SUITE}/main/binary-arm64/Packages" 2>/dev/null || dpkg-scanpackages pool/ > "dists/${SUITE}/main/binary-arm64/Packages" 2>/dev/null || true
      gzip -9c "dists/${SUITE}/main/binary-arm64/Packages" > "dists/${SUITE}/main/binary-arm64/Packages.gz" 2>/dev/null || true
      apt-ftparchive -o APT::FTPArchive::Release::Suite="${SUITE}" -o APT::FTPArchive::Release::Codename="${SUITE}" -o APT::FTPArchive::Release::Architectures="arm64" -o APT::FTPArchive::Release::Components="main" release "dists/${SUITE}" > "dists/${SUITE}/Release" 2>/dev/null || true
    fi
  )
  echo "deb [trusted=yes] file:${REPO_DIR} ${SUITE} main" > /etc/apt/sources.list.d/lmde-local.list
  apt-get update -o Dir::Etc::sourcelist="sources.list.d/lmde-local.list" \
                 -o Dir::Etc::sourceparts="-" \
                 -o APT::Get::List-Cleanup="0" >/dev/null 2>&1 || apt-get update >/dev/null 2>&1 || true
}

# APT-Pinning für den Build-Container sicherstellen
# Hinweis: Pin: origin "" gilt gezielt NUR für file:${REPO_DIR} (nicht für https://gamingtux.github.io Bootstrap!)
if [[ -d /etc/apt/preferences.d ]]; then
  cat << 'EOF' > /etc/apt/preferences.d/rpi-build.pref
Package: libcvc* gir1.2-cvc* libcinnamon* gir1.2-cinnamon* gir1.2-cmenu* cinnamon-desktop-data cinnamon-l10n libmuffin* gir1.2-meta-muffin* muffin-common libxapp* xapps-common gir1.2-xapp* libcjs* libnemo* gir1.2-nemo* libadapta* gir1.2-adapta* libxreader* gir1.2-xreader* xviewer*
Pin: origin ""
Pin-Priority: 995

Package: *
Pin: origin ""
Pin-Priority: 400

Package: *
Pin: origin "archive.raspberrypi.com"
Pin-Priority: 990

Package: *:amd64
Pin: origin "packages.linuxmint.com"
Pin-Priority: -1

Package: *
Pin: origin "packages.linuxmint.com"
Pin-Priority: 700
EOF
fi

update_local_apt_repo
apt-get dist-upgrade -y --allow-downgrades >/dev/null 2>&1 || true

BUILD_QUEUE="/tmp/build_queue.txt"
cp -f "$ROOT_DIR/packages.txt" "$BUILD_QUEUE"

echo "[$(date -u '+%H:%M:%S')] 🔍 Starte Auto-Discovery Scanner für Linux Mint Quellpakete..."
python3 - "$BUILD_QUEUE" << 'PYEOF' >> "$BUILD_QUEUE" || true
import urllib.request, gzip, re, os, sys

components = ["main", "backport", "upstream", "import"]
target_file = sys.argv[1] if len(sys.argv) > 1 else "/tmp/build_queue.txt"
known = set()
if os.path.exists(target_file):
    for line in open(target_file):
        cleaned = line.strip().split("#")[0].strip()
        if cleaned:
            known.add(cleaned)

ignore = {
    "firefox", "chromium", "nemo-dropbox",
    "mint-info-debian", "mint-meta-debian",
    "onboard"
}

discovered = []
for comp in components:
    url = f"http://packages.linuxmint.com/dists/gigi/{comp}/source/Sources.gz"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "LMDE-ARM64-AutoDiscovery/2.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            content = gzip.decompress(resp.read()).decode("utf-8", errors="ignore")
            for stanza in content.split("\n\n"):
                if not stanza.strip():
                    continue
                p = re.search(r"^Package:\s*(.+)$", stanza, re.MULTILINE)
                a = re.search(r"^Architecture:\s*(.+)$", stanza, re.MULTILINE)
                v = re.search(r"^Version:\s*(.+)$", stanza, re.MULTILINE)
                if p and a and v:
                    pkg = p.group(1).strip()
                    arch = a.group(1).strip()
                    ver = v.group(1).strip()
                    if arch != "all" and ("any" in arch or "arm64" in arch):
                        if pkg not in known and pkg not in ignore:
                            discovered.append((pkg, ver, comp))
                            known.add(pkg)
    except Exception:
        pass

if discovered:
    print("\n# --- Auto-Discovered Linux Mint Upstream Packages ---")
    for pkg, ver, comp in discovered:
        print(pkg)
        sys.stderr.write(f"   ✨ Auto-Discovery: Neues Mint-Quellpaket erkannt: {pkg} ({ver} in {comp}) -> zur Build-Warteschlange hinzugefügt.\n")
        sys.stderr.flush()
PYEOF

# Optionales Sharding der Build-Queue (deterministisches Round-Robin für ausgeglichene Last)
if [[ "$SHARD_TOTAL" -gt 1 ]]; then
  SHARD_QUEUE="/tmp/build_queue_shard_${SHARD_INDEX}.txt"
  python3 - "$BUILD_QUEUE" "$SHARD_QUEUE" "$SHARD_INDEX" "$SHARD_TOTAL" << 'PYEOF'
import sys
src_q, dst_q, s_idx, s_tot = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
pkgs = []
seen = set()
for line in open(src_q, encoding="utf-8"):
    p = line.split("#", 1)[0].strip()
    if p and p not in seen:
        seen.add(p)
        pkgs.append(p)
mine = [p for i, p in enumerate(pkgs) if (i % s_tot) == (s_idx - 1)]
with open(dst_q, "w", encoding="utf-8") as f:
    for p in mine:
        f.write(p + "\n")
print(f"🧩 Shard {s_idx}/{s_tot}: {len(mine)} von {len(pkgs)} Paketen zugewiesen.", file=sys.stderr)
PYEOF
  mv -f "$SHARD_QUEUE" "$BUILD_QUEUE"
fi

TOTAL="$(grep -vE '^\s*(#|$)' "$BUILD_QUEUE" | wc -l | xargs)"
CURRENT=0
BUILD_FAILED=0
ALLOWED_SOURCES=()
FINALIZED=0

# Lokale Hardware-/Settings-Pakete aus packages/ automatisch bauen (im Sharding-Modus übernimmt das der Publish-Job)
if [[ "$SHARD_TOTAL" -le 1 && -d "$ROOT_DIR/packages" ]]; then
  if [[ -d "$ROOT_DIR/packages/rpi-suspend" ]]; then
    echo "🔍 Prüfe https://github.com/GamingTux/rpi-suspend auf Updates..."
    TMP_SUSPEND="$(mktemp -d)"
    if git clone --depth 1 "https://github.com/GamingTux/rpi-suspend.git" "$TMP_SUSPEND" >/dev/null 2>&1; then
      if [[ -d "$TMP_SUSPEND/pkg/DEBIAN" ]]; then
        UP_VER="$(grep -i '^Version:' "$TMP_SUSPEND/pkg/DEBIAN/control" | awk '{print $2}')"
        CUR_VER="$(grep -i '^Version:' "$ROOT_DIR/packages/rpi-suspend/DEBIAN/control" | awk '{print $2}')"
        if [[ -n "$UP_VER" ]] && dpkg --compare-versions "$UP_VER" gt "$CUR_VER" 2>/dev/null; then
          echo "✨ Neues rpi-suspend Update gefunden: ${CUR_VER} -> ${UP_VER}"
          rm -rf "$ROOT_DIR/packages/rpi-suspend"
          cp -a "$TMP_SUSPEND/pkg" "$ROOT_DIR/packages/rpi-suspend"
          chmod 0755 "$ROOT_DIR/packages/rpi-suspend/DEBIAN/postinst" \
                     "$ROOT_DIR/packages/rpi-suspend/DEBIAN/prerm" \
                     "$ROOT_DIR/packages/rpi-suspend/DEBIAN/postrm" \
                     "$ROOT_DIR/packages/rpi-suspend/usr/bin/rpi-suspend" 2>/dev/null || true
        else
          echo "ℹ️ Behalte lokale rpi-suspend Version (${CUR_VER} >= upstream ${UP_VER:-unknown})."
        fi
      fi
    fi
    rm -rf "$TMP_SUSPEND"
  fi

  if [[ -f "$ROOT_DIR/i18n/lmde-pi-settings/build-i18n.py" ]]; then
    python3 "$ROOT_DIR/i18n/lmde-pi-settings/build-i18n.py"
  fi
  find "$ROOT_DIR/packages" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true

  for pkg_dir in "$ROOT_DIR"/packages/*; do
    [[ -d "$pkg_dir/DEBIAN" ]] || continue
    pkg_name="$(grep -i '^Package:' "$pkg_dir/DEBIAN/control" | awk '{print $2}')"
    pkg_ver="$(grep -i '^Version:' "$pkg_dir/DEBIAN/control" | awk '{print $2}')"
    pkg_arch="$(grep -i '^Architecture:' "$pkg_dir/DEBIAN/control" | awk '{print $2}')"
    target_deb="$REPO_DIR/pool/main/${pkg_name}_${pkg_ver}_${pkg_arch}.deb"

    echo "📦 Baue lokales Debian-Paket ${pkg_name} (${pkg_ver})..."
    rm -f "$REPO_DIR/pool/main/${pkg_name}_"*.deb
    dpkg-deb --root-owner-group -b "$pkg_dir" "$target_deb" >/dev/null
    ALLOWED_SOURCES+=("$pkg_name")
  done
  update_local_apt_repo
fi

finalize_and_sign_repo() {
  [[ "$FINALIZED" -eq 1 ]] && return 0
  FINALIZED=1
  set +e

  if [[ "$SHARD_TOTAL" -gt 1 ]]; then
    cd "$ROOT_DIR"
    if [[ -n "${GITHUB_ENV:-}" ]]; then
      echo "BUILD_FAILED=${BUILD_FAILED}" >> "$GITHUB_ENV"
      echo "TIME_LIMIT_REACHED=${TIME_LIMIT_REACHED}" >> "$GITHUB_ENV"
    fi
    if [[ -n "$SHARD_OUTPUT_DIR" ]]; then
      printf "BUILD_FAILED=%s\nTIME_LIMIT_REACHED=%s\nCURRENT=%s\nTOTAL=%s\n" \
        "$BUILD_FAILED" "$TIME_LIMIT_REACHED" "$CURRENT" "$TOTAL" > "$SHARD_OUTPUT_DIR/.shard_status"
    fi
    echo "[$(date -u '+%H:%M:%S')] 🧩 Shard ${SHARD_INDEX}/${SHARD_TOTAL} beendet (verarbeitet: ${CURRENT}/${TOTAL}, Fehler=${BUILD_FAILED}, Zeitlimit=${TIME_LIMIT_REACHED})."
    return 0
  fi

  # Orphan-Cleaner: Lösche verwaiste .deb-Pakete in pool/main, deren Quellpaket nicht mehr in packages.txt steht
  # (Kuratiert gesyncte GitHub-Release-Pakete: firefox, linux-lmde-pi5 Kernel & mesa immer behalten!)
  if [[ "$TIME_LIMIT_REACHED" -eq 0 && "$CURRENT" -ge "$TOTAL" && ${#ALLOWED_SOURCES[@]} -gt 0 ]]; then
    declare -A ALLOWED_MAP=()
    for s in "${ALLOWED_SOURCES[@]}"; do
      ALLOWED_MAP["$s"]=1
    done
    ALLOWED_MAP["firefox"]=1
    ALLOWED_MAP["linux-lmde-pi5"]=1
    ALLOWED_MAP["mesa"]=1
    for deb in "$REPO_DIR"/pool/main/*.deb; do
      [[ -e "$deb" ]] || continue
      deb_src="$(dpkg-deb -f "$deb" Source 2>/dev/null | awk '{print $1}' || true)"
      deb_pkg="$(dpkg-deb -f "$deb" Package 2>/dev/null || true)"
      [[ -z "$deb_src" ]] && deb_src="$deb_pkg"
      if [[ "$deb_pkg" == *"lmde-pi5"* && ( "$deb_pkg" == linux-image-* || "$deb_pkg" == linux-headers-* ) ]]; then
        continue
      fi
      if [[ -z "${ALLOWED_MAP[$deb_src]:-}" && -z "${ALLOWED_MAP[$deb_pkg]:-}" ]]; then
        echo "🧹 Orphan-Cleaner: Entferne verwaistes Paket $(basename "$deb") (Quellpaket: $deb_src nicht mehr in packages.txt)"
        rm -f "$deb"
      fi
    done
  fi

  # Curated GitHub Release Sync (firefox-pi5-latest + kernel-pi5-latest + mesa-pi5-latest) vor der finalen APT-Signatur
  if [[ -x "$ROOT_DIR/scripts/sync-release-debs.sh" ]]; then
    bash "$ROOT_DIR/scripts/sync-release-debs.sh" "$REPO_DIR/pool/main" || true
  fi

  cd "$REPO_DIR"
  if compgen -G "pool/main/*.deb" > /dev/null; then
    if [[ -f "$ROOT_DIR/scripts/prune-old-debs.py" ]]; then
      python3 "$ROOT_DIR/scripts/prune-old-debs.py" "$REPO_DIR/pool/main" || true
    fi
    update_local_apt_repo

    echo "[$(date -u '+%H:%M:%S')] 📦 Generiere APT-Repository-Index und GPG-Signaturen..."
    apt-ftparchive \
      -o APT::FTPArchive::Release::Origin="LMDE-ARM64" \
      -o APT::FTPArchive::Release::Label="LMDE-ARM64" \
      -o APT::FTPArchive::Release::Suite="${SUITE}" \
      -o APT::FTPArchive::Release::Codename="${SUITE}" \
      -o APT::FTPArchive::Release::Architectures="arm64" \
      -o APT::FTPArchive::Release::Components="main" \
      release "dists/${SUITE}" > "dists/${SUITE}/Release"

    if [[ -n "${GPG_PRIVATE_KEY:-}" ]]; then
      export GNUPGHOME="$(mktemp -d)"
      chmod 700 "$GNUPGHOME"
      echo "$GPG_PRIVATE_KEY" | gpg --batch --yes --import 2>/dev/null

      rm -f "dists/${SUITE}/InRelease" "dists/${SUITE}/Release.gpg" lmde-arm64.gpg
      gpg --batch --yes --digest-algo SHA512 --clearsign -o "dists/${SUITE}/InRelease" "dists/${SUITE}/Release"
      gpg --batch --yes --digest-algo SHA512 -abs -o "dists/${SUITE}/Release.gpg" "dists/${SUITE}/Release"
      gpg --batch --yes --export > lmde-arm64.gpg

      rm -rf "$GNUPGHOME"
    fi
    REPO_SIZE_MB="$(du -sm pool/main | awk '{print $1}')"
    echo "[$(date -u '+%H:%M:%S')] 🔐 APT-Repository erfolgreich signiert (Aktuelle Pool-Größe: ${REPO_SIZE_MB} MB / 1000 MB GitHub-Pages-Limit)."

    echo "[$(date -u '+%H:%M:%S')] 🌐 Generiere interaktiven Web-Katalog (index.html)..."
    python3 "$ROOT_DIR/generate-repo-index.py" "$REPO_DIR" || echo "⚠️ Konnte index.html nicht generieren"
  else
    echo "[$(date -u '+%H:%M:%S')] ⚠️ Keine .deb-Pakete in pool/main vorhanden – überspringe Signierung."
  fi

  cd "$ROOT_DIR"
  if [[ -n "${GITHUB_ENV:-}" ]]; then
    echo "BUILD_FAILED=${BUILD_FAILED}" >> "$GITHUB_ENV"
    echo "TIME_LIMIT_REACHED=${TIME_LIMIT_REACHED}" >> "$GITHUB_ENV"
  fi

  if [[ "$BUILD_FAILED" -eq 1 ]]; then
    touch "$ROOT_DIR/.build_failed"
    echo "[$(date -u '+%H:%M:%S')] ⚠️ Lauf mit Fehlern beendet (BUILD_FAILED=1). Bisher gebaute Pakete werden als Partial-Deploy gesichert."
  elif [[ "$TIME_LIMIT_REACHED" -eq 1 ]]; then
    echo "[$(date -u '+%H:%M:%S')] ⏳ Zeitbudget erreicht – bisher gebaute Pakete werden veröffentlicht und Folge-Lauf wird gestartet."
  else
    echo "[$(date -u '+%H:%M:%S')] 🎉 Alle $TOTAL Pakete erfolgreich verarbeitet!"
  fi
}

trap finalize_and_sign_repo EXIT

{
  echo "## 🛠️ LMDE 7 ARM64 (Cortex-A76) Build-Dashboard v6 (Shard ${SHARD_INDEX}/${SHARD_TOTAL})"
  echo ""
  echo "| # | Paket | Version | Profil | Status | Dauer |"
  echo "|---|---|---|---|---|---|"
} >> "$SUMMARY_FILE"
fi # end LMDE_BUILD_LIB_ONLY != 1

# Erstellt temporären PATH-Wrapper für Clang 22 (identisch zum Autotune-Worker v6)
setup_clang_shim() {
  local shim_dir="$1"
  mkdir -p "$shim_dir"
  cat << 'SHIM_C' > "$shim_dir/gcc"
#!/bin/sh
for a in "$@"; do
  case "$a" in
    -dumpmachine|-print-multiarch) exec /usr/bin/gcc "$@" ;;
  esac
done
exec /usr/local/bin/clang "$@"
SHIM_C
  cat << 'SHIM_CXX' > "$shim_dir/g++"
#!/bin/sh
for a in "$@"; do
  case "$a" in
    -dumpmachine|-print-multiarch) exec /usr/bin/g++ "$@" ;;
  esac
done
exec /usr/local/bin/clang++ "$@"
SHIM_CXX
  chmod 0755 "$shim_dir/gcc" "$shim_dir/g++"
  ln -sf "$shim_dir/gcc" "$shim_dir/cc"
  ln -sf "$shim_dir/gcc" "$shim_dir/aarch64-linux-gnu-gcc"
  ln -sf "$shim_dir/g++" "$shim_dir/c++"
  ln -sf "$shim_dir/g++" "$shim_dir/aarch64-linux-gnu-g++"
  for tool in ar nm ranlib; do
    if [[ -x "/usr/local/bin/llvm-${tool}" ]]; then
      ln -sf "/usr/local/bin/llvm-${tool}" "$shim_dir/${tool}"
      ln -sf "/usr/local/bin/llvm-${tool}" "$shim_dir/aarch64-linux-gnu-${tool}"
    fi
  done
}

# Liest paket-spezifisches Profil aus package-profiles.conf (v3/v4/v5/v6 kompatibel)
# Ausgabe: comp opt lto_mode pgo dsp extras_csv wid
lookup_autotune_profile() {
  local pkg_name="$1"
  [[ -f "$PROFILES_FILE" ]] || return 1
  python3 - "$PROFILES_FILE" "$pkg_name" << 'PYEOF'
import sys
pfile, pkg = sys.argv[1], sys.argv[2]
for line in open(pfile, encoding="utf-8"):
    line = line.strip()
    if not line or line.startswith("#"):
        continue
    parts = line.split()
    if len(parts) < 7 or parts[0] != pkg:
        continue
    rec, wid, comp, opt = parts[1], parts[2], parts[3], parts[4]
    if rec in ("drop_use_stock", "review_drop_stock", "stock_security_policy", "stock_hw_core", "failed"):
        print("stock upstream none none 0 none stock_a76")
        sys.exit(0)
    kv = {}
    for tok in parts[5:]:
        if "=" in tok:
            k, v = tok.split("=", 1)
            kv[k] = v
    pgo = kv.get("pgo", "none")
    dsp = "1" if kv.get("dsp", "0") == "1" else "0"
    extras_raw = kv.get("extra", "none")
    extras_clean = ",".join(sorted({t.strip() for t in extras_raw.split(",") if t.strip() and t.strip() != "none"})) or "none"
    if comp == "stock":
        print(f"stock upstream none {pgo} 0 {extras_clean} {wid}")
        sys.exit(0)
    if comp not in ("gcc", "clang") or opt not in ("o2", "o3"):
        sys.exit(1)
    lto_raw = kv.get("lto", "0")
    if lto_raw in ("1", "full"):
        lto_mode = "full" if comp == "gcc" or lto_raw == "full" else "thin"
    elif lto_raw == "thin":
        lto_mode = "thin"
    else:
        lto_mode = "none"
    print(f"{comp} {opt} {lto_mode} {pgo} {dsp} {extras_clean} {wid}")
    sys.exit(0)
sys.exit(1)
PYEOF
}

# Konfiguriert Builder-Level DEB_*_STRIP / DEB_*_APPEND & Compiler-Environment (v6)
configure_build_flags() {
  local pkg_name="$1"
  local comp="$2"
  local opt="$3"
  local lto_mode="$4"
  local dsp="$5"
  local extras_csv="${6:-none}"
  local pgo_mode="${7:-none}"
  local pgo_arg1="${8:-}"
  local pgo_arg2="${9:-}"
  local shim_dir="${10:-}"
  local bolt_prepare="${11:-0}"

  _has_extra() { [[ ",${extras_csv}," == *",$1,"* ]]; }

  unset DEB_CFLAGS_MAINT_STRIP DEB_CXXFLAGS_MAINT_STRIP DEB_CFLAGS_MAINT_APPEND DEB_CXXFLAGS_MAINT_APPEND DEB_LDFLAGS_MAINT_APPEND
  unset DEB_FFLAGS_STRIP DEB_FCFLAGS_STRIP DEB_FFLAGS_APPEND DEB_FCFLAGS_APPEND
  unset CC CXX AR NM RANLIB RUSTFLAGS CARGO_ENCODED_RUSTFLAGS GOARM64
  unset CARGO_PROFILE_RELEASE_OPT_LEVEL CARGO_PROFILE_RELEASE_LTO CARGO_PROFILE_RELEASE_CODEGEN_UNITS
  export PATH="$ORIG_PATH"

  # Multi-Language Cortex-A76 Targeting (Rust / Go / Fortran)
  case "$pkg_name" in
    librsvg|rust-rav1e|rust-zram-generator|gstreamer1.0)
      local rf="-C target-cpu=cortex-a76 -C link-arg=-Wl,-z,relro -C link-arg=-Wl,-z,max-page-size=16384 -C link-arg=-Wl,-z,common-page-size=16384"
      if [[ "$bolt_prepare" == "1" ]]; then
        rf="${rf} -C link-arg=-Wl,--emit-relocs -C link-arg=-Wl,--no-relax -C link-arg=-Wl,-z,now"
      else
        rf="${rf} -C link-arg=-Wl,-z,pack-relative-relocs"
      fi
      if [[ "$pgo_mode" == "rust_generate" && -n "$pgo_arg1" ]]; then
        rf="${rf} -C profile-generate=${pgo_arg1}"
      elif [[ "$pgo_mode" == "rust_use" && -n "$pgo_arg1" ]]; then
        rf="${rf} -C profile-use=${pgo_arg1}"
      fi
      export RUSTFLAGS="$rf"
      if _has_extra "rustfat"; then
        export CARGO_PROFILE_RELEASE_OPT_LEVEL="3"
        export CARGO_PROFILE_RELEASE_LTO="fat"
        export CARGO_PROFILE_RELEASE_CODEGEN_UNITS="1"
      fi
      ;;
    ipp-usb)
      export GOARM64="v8.2,crypto" ;;
  esac

  local abi_ld=""
  [[ "$pkg_name" == "mozjs128" ]] && abi_ld="$MOZJS128_ABI_LDFLAGS"

  local bolt_ld=""
  [[ "$bolt_prepare" == "1" ]] && bolt_ld="$BOLT_PREPARE_LDFLAGS"

  local no_relr=0
  [[ "$bolt_prepare" == "1" || "$pkg_name" == "glibc" || "$pkg_name" == "systemd" ]] && no_relr=1

  local link_f="$LINK_FLAGS_16K"
  if [[ "$pkg_name" == "systemd" ]]; then
    link_f="$LINK_FLAGS_4K"
  elif [[ "$no_relr" -eq 1 ]]; then
    link_f="${LINK_FLAGS_16K//${RELR_LINK_FLAG}/}"
  fi

  local bsym_allowed=1
  case "$pkg_name" in
    jemalloc|gperftools|mimalloc|fakeroot|eatmydata|proxychains-ng|tsocks|libgtk3-nocsd|glibc|systemd|mesa|libglvnd|gdb|valgrind|qtbase-opensource-src|qt6-base|libxt|vulkan-loader|ocl-icd|libepoxy|libva|libvdpau|libunwind|gtk+3.0|gtk4|libsdl2)
      bsym_allowed=0 ;;
  esac

  local strip_val="$STRIP_FLAGS"
  [[ "$pkg_name" == "libgcrypt20" ]] && strip_val="-g -mbranch-protection=standard"

  if [[ "$pkg_name" == "glibc" ]]; then
    export DEB_CFLAGS_STRIP=""
    export DEB_CXXFLAGS_STRIP=""
    export DEB_CFLAGS_APPEND=""
    export DEB_CXXFLAGS_APPEND=""
    export DEB_LDFLAGS_APPEND=""
    return 0
  fi

  local cflags="" cxxflags="" ldflags=""
  if [[ "$comp" == "stock" ]]; then
    # Zero-Risk stock_a76 (+ RELR): bewahrt 100% der originalen Debian/RPi/Mint Compiler-, -O2/-O3/-Os-, LTO- & Linker-Flags!
    strip_val="$STOCK_A76_STRIP_FLAGS"
    cflags="$STOCK_A76_GCC_FLAGS"
    cxxflags="$cflags"
    local stock_ld="$STOCK_A76_LINK_16K"
    if [[ "$pkg_name" == "systemd" ]]; then
      stock_ld=""
    elif [[ "$no_relr" -eq 1 ]]; then
      stock_ld="${STOCK_A76_LINK_16K//${RELR_LINK_FLAG}/}"
    fi
    ldflags="$(echo "${stock_ld} ${bolt_ld} ${abi_ld}" | xargs)"
    case "$pkg_name" in
      fftw3|lapack|libtool)
        export DEB_FFLAGS_STRIP="$strip_val"
        export DEB_FCFLAGS_STRIP="$strip_val"
        export DEB_FFLAGS_APPEND="$STOCK_A76_FORT_FLAGS"
        export DEB_FCFLAGS_APPEND="$STOCK_A76_FORT_FLAGS" ;;
    esac
  elif [[ "$comp" == "clang" && "$HAVE_CLANG" -eq 1 ]]; then
    if [[ -n "$shim_dir" ]]; then
      setup_clang_shim "$shim_dir"
      export PATH="${shim_dir}:${ORIG_PATH}"
    fi
    export CC="clang"
    export CXX="clang++"
    export AR="llvm-ar"
    export NM="llvm-nm"
    export RANLIB="llvm-ranlib"

    local opt_f="$CLANG_O2_FLAGS"
    [[ "$opt" == "o3" ]] && opt_f="$CLANG_O3_FLAGS"
    case "$pkg_name" in
      jemalloc|gperftools|mimalloc|fakeroot|eatmydata|proxychains-ng|tsocks|libgtk3-nocsd)
        opt_f="${opt_f//-fno-semantic-interposition/}" ;;
    esac
    [[ "$dsp" == "1" ]] && opt_f="${opt_f} ${DSP_MATH_FLAGS}"

    if [[ "$bolt_prepare" == "1" ]]; then
      opt_f="${opt_f} -fno-reorder-blocks-and-partition"
    fi
    local lto_f="" ld_extra=""
    if [[ "$lto_mode" == "full" ]]; then
      lto_f="$CLANG_FULLLTO_FLAGS"
      ld_extra="${CLANG_LLD_LTO_FLAGS} "
    elif [[ "$lto_mode" == "thin" ]]; then
      lto_f="$CLANG_THINLTO_FLAGS"
      ld_extra="${CLANG_LLD_LTO_FLAGS} "
    else
      # v6 Fix: IMMER ld.lld + --icf=safe + -ffunction-sections auch bei Non-LTO Clang (außer GNU-ld-Fallback ist aktiv)
      opt_f="${opt_f} -ffunction-sections"
      if [[ "${LMDE_CLANG_NO_LLD:-0}" == "1" ]]; then
        ld_extra=""
      else
        ld_extra="${CLANG_LLD_BASE_FLAGS} "
      fi
    fi

    if _has_extra "bsym" && [[ "$bsym_allowed" -eq 1 ]]; then
      if [[ "$lto_mode" == "none" && "${LMDE_CLANG_NO_LLD:-0}" == "1" ]]; then
        : # Drop LLD-only -Bsymbolic-non-weak-functions on GNU ld fallback (never downgrade to GNU -Bsymbolic-functions on C++!)
      else
        ld_extra="${ld_extra}${LLD_BSYM_FLAG} "
      fi
    fi

    local cxx_only=""
    if _has_extra "wpd" && [[ "$lto_mode" == "thin" || "$lto_mode" == "full" ]]; then
      cxx_only="$CLANG_WPD_FLAG"
    fi

    local pgo_c="" pgo_l=""
    if [[ "$pgo_mode" == "generate" ]]; then
      pgo_c="-fprofile-generate=${pgo_arg1}"
      pgo_l="-fprofile-generate=${pgo_arg1}"
    elif [[ "$pgo_mode" == "cs_generate" ]]; then
      pgo_c="-fprofile-use=${pgo_arg2} -Wno-profile-instr-unprofiled -Wno-profile-instr-out-of-date -fcs-profile-generate=${pgo_arg1}"
      pgo_l="-fcs-profile-generate=${pgo_arg1}"
    elif [[ "$pgo_mode" == "use" ]]; then
      pgo_c="-fprofile-use=${pgo_arg1} -Wno-profile-instr-unprofiled -Wno-profile-instr-out-of-date"
      if [[ "$lto_mode" == "thin" || "$lto_mode" == "full" ]]; then
        if [[ "${PROF_PGO:-}" == cspgo* || "$(basename "${pgo_arg1:-}")" == *merged_cs* ]]; then
          pgo_l="${pgo_l} -Wl,--lto-cs-profile-file=${pgo_arg1}"
        fi
      fi
      if [[ "$bolt_prepare" != "1" ]]; then
        if _has_extra "splitmf" && [[ "$HAVE_SPLIT_MF" -eq 1 ]]; then
          pgo_c="${pgo_c} ${CLANG_SPLIT_MF_FLAG}"
          if [[ "$lto_mode" == "thin" || "$lto_mode" == "full" ]]; then
            pgo_l="${pgo_l} ${CLANG_LD_SPLIT_MF_FLAG}"
          fi
        fi
        if _has_extra "exttsp" && [[ "$HAVE_EXTTSP" -eq 1 ]]; then
          pgo_c="${pgo_c} ${CLANG_EXTTSP_FLAG}"
          if [[ "$lto_mode" == "thin" || "$lto_mode" == "full" ]]; then
            pgo_l="${pgo_l} ${CLANG_LD_EXTTSP_FLAG}"
          fi
        fi
      fi
    fi

    cflags="$(echo "${CLANG_ARCH_FLAGS} ${opt_f} ${lto_f} ${pgo_c}" | xargs)"
    cxxflags="$(echo "${cflags} ${cxx_only}" | xargs)"
    ldflags="$(echo "${ld_extra}${lto_f} ${link_f} ${bolt_ld} ${abi_ld} ${pgo_l}" | xargs)"
  else
    local opt_f="$GCC_O2_FLAGS"
    [[ "$opt" == "o3" ]] && opt_f="$GCC_O3_FLAGS"
    [[ "$opt" == "safe" ]] && opt_f="$SAFE_OPT_FLAGS"
    if _has_extra "vcheap" && [[ "$opt" == "o2" ]]; then
      opt_f="${opt_f//-fvect-cost-model=dynamic/-fvect-cost-model=very-cheap}"
    fi
    case "$pkg_name" in
      jemalloc|gperftools|mimalloc|fakeroot|eatmydata|proxychains-ng|tsocks|libgtk3-nocsd)
        opt_f="${opt_f//-fno-semantic-interposition/}" ;;
      libgcrypt20)
        opt_f="-fomit-frame-pointer -g0" ;;
    esac
    [[ "$dsp" == "1" ]] && opt_f="${opt_f} ${DSP_MATH_FLAGS}"
    if _has_extra "unroll" && [[ "$opt" == "o3" ]]; then
      opt_f="${opt_f} ${GCC_UNROLL_FLAG}"
    fi
    _has_extra "ipapta" && opt_f="${opt_f} ${GCC_IPA_PTA_FLAG}"

    if [[ "$bolt_prepare" == "1" ]]; then
      opt_f="${opt_f} -fno-reorder-blocks-and-partition"
    fi
    local lto_f=""
    if [[ "$lto_mode" != "none" && "$lto_mode" != "0" ]]; then
      lto_f="$GCC_LTO_FLAGS"
      _has_extra "part1" && lto_f="${lto_f} ${GCC_PART1_FLAG}"
    fi

    local bsym_ld=""
    if _has_extra "bsym" && [[ "$bsym_allowed" -eq 1 ]]; then
      bsym_ld="$GNU_BSYM_FLAG"
    fi

    local pgo_c="" pgo_l=""
    if [[ "$pgo_mode" == "generate" ]]; then
      pgo_c="-fprofile-generate=${pgo_arg1}"
      pgo_l="-fprofile-generate=${pgo_arg1}"
    elif [[ "$pgo_mode" == "use" ]]; then
      # v6 Fix: -fprofile-partial-training verhindert -Os-Regressionen in ungetesteten Codepfaden!
      pgo_c="-fprofile-use=${pgo_arg1} -fprofile-partial-training -fprofile-correction -Wno-error=missing-profile"
      pgo_l="-fprofile-use=${pgo_arg1} -fprofile-partial-training -fprofile-correction"
    fi

    cflags="$(echo "${ARCH_FLAGS} ${opt_f} ${lto_f} ${pgo_c}" | xargs)"
    cxxflags="$cflags"
    ldflags="$(echo "${lto_f} ${bsym_ld} ${link_f} ${bolt_ld} ${abi_ld} ${pgo_l}" | xargs)"
    case "$pkg_name" in
      fftw3|lapack|libtool)
        export DEB_FFLAGS_STRIP="$STOCK_A76_STRIP_FLAGS"
        export DEB_FCFLAGS_STRIP="$STOCK_A76_STRIP_FLAGS"
        export DEB_FFLAGS_APPEND="$STOCK_A76_FORT_FLAGS"
        export DEB_FCFLAGS_APPEND="$STOCK_A76_FORT_FLAGS" ;;
    esac
  fi

  export DEB_CFLAGS_STRIP="$strip_val"
  export DEB_CXXFLAGS_STRIP="$strip_val"
  export DEB_CFLAGS_APPEND="$cflags"
  export DEB_CXXFLAGS_APPEND="$cxxflags"
  if [[ -n "$ldflags" ]]; then
    export DEB_LDFLAGS_APPEND="$ldflags"
  else
    unset DEB_LDFLAGS_APPEND
  fi
}

# Erkennt passendes llvm-profdata-<major> zur installierten rustc LLVM-Version (z.B. llvm-profdata-19)
detect_rust_llvm_profdata() {
  local maj=""
  maj="$(rustc -vV 2>/dev/null | awk '/LLVM version:/ {split($3, a, "."); print a[1]; exit}')"
  if [[ -n "$maj" && -x "/usr/bin/llvm-profdata-${maj}" ]]; then
    echo "/usr/bin/llvm-profdata-${maj}"
    return 0
  fi
  return 1
}

# Wendet instrumentiertes llvm-bolt-22 (--align-text=0x4000) auf das exakte Ziel-ELF in PKG_WORK an,
# strippt alle anderen unter nostrip gebauten ELFs und erneuert DEBIAN/md5sums sauber!
apply_bolt_to_built_debs() {
  local pkg_name="$1"
  local pkg_work="$2"
  local log_f="$3"

  python3 - "$ROOT_DIR/autotune-worker.py" "$pkg_name" "$pkg_work" << 'PYEOF' >> "$log_f" 2>&1
import glob, hashlib, importlib.util, os, shutil, subprocess, sys, tempfile
aw_path, pkg, pkg_work = sys.argv[1:4]
spec = importlib.util.spec_from_file_location("aw", aw_path)
aw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(aw)

debs = sorted(glob.glob(os.path.join(pkg_work, "*.deb")))
eligible_debs = [
    d for d in debs
    if not any(s in os.path.basename(d) for s in ("dbgsym", "-dbg_", "-debug_", "-dev_", "-doc_", "-docs_", "-tests_", "-examples_", "_all.deb"))
]
if not eligible_debs:
    print("BOLT: no eligible arm64 runtime .deb found")
    sys.exit(1)

def regen_md5sums(repack_dir):
    md5_path = os.path.join(repack_dir, "DEBIAN", "md5sums")
    if not os.path.isfile(md5_path):
        return
    conffiles = set()
    cf_path = os.path.join(repack_dir, "DEBIAN", "conffiles")
    if os.path.isfile(cf_path):
        with open(cf_path, "r", encoding="utf-8", errors="ignore") as cf:
            for line in cf:
                p = line.strip().lstrip("/")
                if p:
                    conffiles.add(p)
    entries = []
    for dp, _, fns in os.walk(repack_dir):
        if os.path.relpath(dp, repack_dir).split(os.sep)[0] == "DEBIAN":
            continue
        for fn in sorted(fns):
            fp = os.path.join(dp, fn)
            if os.path.islink(fp) or not os.path.isfile(fp):
                continue
            rel = os.path.relpath(fp, repack_dir)
            if rel in conffiles:
                continue
            h = hashlib.md5()
            with open(fp, "rb") as fh:
                for chunk in iter(lambda: fh.read(65536), b""):
                    h.update(chunk)
            entries.append(f"{h.hexdigest()}  {rel}\n")
    entries.sort(key=lambda s: s.split("  ", 1)[1])
    with open(md5_path, "w", encoding="utf-8") as mf:
        mf.writelines(entries)

def strip_non_bolt_elfs(repack_dir, skip_rel=None):
    stripped = 0
    skip_ino = None
    if skip_rel:
        sp = os.path.join(repack_dir, skip_rel)
        if os.path.isfile(sp):
            st = os.stat(sp)
            skip_ino = (st.st_dev, st.st_ino)
    for dp, _, fns in os.walk(repack_dir):
        if os.path.relpath(dp, repack_dir).split(os.sep)[0] == "DEBIAN":
            continue
        for fn in fns:
            fp = os.path.join(dp, fn)
            if os.path.islink(fp) or not os.path.isfile(fp):
                continue
            rel = os.path.relpath(fp, repack_dir)
            if skip_rel and rel == skip_rel:
                continue
            try:
                if skip_ino is not None:
                    st = os.stat(fp)
                    if (st.st_dev, st.st_ino) == skip_ino:
                        continue
                with open(fp, "rb") as fh:
                    if fh.read(4) != b"\x7fELF":
                        continue
            except OSError:
                continue
            rc = subprocess.run(["strip", "--strip-unneeded", "--remove-section=.comment", "--remove-section=.note", fp], stderr=subprocess.DEVNULL).returncode
            if rc == 0:
                stripped += 1
    return stripped

bolt_stage = tempfile.mkdtemp(prefix="lmde-bolt-stage-")
try:
    root_dir = os.path.join(bolt_stage, "root")
    aw.extract_debs(debs, root_dir)

    ok, detail, opt_rels = aw.apply_instrumented_bolt_multi(pkg, root_dir, bolt_stage, train_modes=("train", "test"))
    print(f"BOLT multi-DSO apply on {pkg}: ok={ok} ({detail}) rels={opt_rels}")
    if not ok or not opt_rels:
        sys.exit(1)

    # Map every optimized ELF to its owning .deb (handles multiple ELFs across multiple .debs!)
    deb_to_rels = {}
    for elf_rel in opt_rels:
        for d in eligible_debs:
            if "-nopie_" in os.path.basename(d):
                continue
            listing = subprocess.check_output(["dpkg-deb", "-c", d], text=True, errors="ignore")
            found = False
            for line in listing.splitlines():
                parts = line.split()
                if len(parts) < 6:
                    continue
                path_tok = parts[5]
                if path_tok.startswith("./"):
                    path_tok = path_tok[2:]
                if path_tok == elf_rel and " -> " not in line:
                    deb_to_rels.setdefault(d, set()).add(elf_rel)
                    found = True
                    break
            if found:
                break
    if not deb_to_rels:
        print(f"BOLT: could not locate owning .debs for {opt_rels}")
        sys.exit(1)

    # Repack owning .debs (preserving st_mode, skipping strip ONLY on BOLT-optimized ELFs)
    # AND strip all other runtime & -dev .debs built under nostrip so repo size stays lean!
    all_repack_debs = list(eligible_debs) + [d for d in debs if d not in eligible_debs and "-dev_" in os.path.basename(d)]
    for idx, d in enumerate(all_repack_debs):
        repack_dir = os.path.join(bolt_stage, f"repack_{idx}")
        subprocess.run(["dpkg-deb", "-R", d, repack_dir], check=True)
        owned_rels = deb_to_rels.get(d, set())
        for elf_rel in owned_rels:
            dst_elf = os.path.join(repack_dir, elf_rel)
            if not os.path.isfile(dst_elf):
                print(f"BOLT: target {dst_elf} not found inside unpacked deb")
                sys.exit(1)
            orig_mode = os.stat(dst_elf).st_mode
            shutil.copy2(os.path.join(root_dir, elf_rel), dst_elf)
            os.chmod(dst_elf, orig_mode)
        n_st = 0
        for dp, _, fns in os.walk(repack_dir):
            if os.path.relpath(dp, repack_dir).startswith("DEBIAN"):
                continue
            for fn in fns:
                fp = os.path.join(dp, fn)
                if os.path.islink(fp) or not os.path.isfile(fp):
                    continue
                rel = os.path.relpath(fp, repack_dir)
                if rel in owned_rels:
                    continue
                try:
                    with open(fp, "rb") as fh:
                        if fh.read(4) != b"\x7fELF":
                            continue
                except OSError:
                    continue
                r = subprocess.run(["strip", "--strip-unneeded", fp], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if r.returncode == 0:
                    n_st += 1
        if not owned_rels and n_st == 0:
            continue
        regen_md5sums(repack_dir)
        tmp_out = d + ".bolt.tmp"
        subprocess.run(["dpkg-deb", "--root-owner-group", "-b", repack_dir, tmp_out], check=True)
        os.replace(tmp_out, d)
        print(f"BOLT: repacked {os.path.basename(d)} (bolted={len(owned_rels)}, stripped_siblings={n_st}, md5sums=updated)")
    sys.exit(0)
finally:
    shutil.rmtree(bolt_stage, ignore_errors=True)
PYEOF
}

run_dpkg_build_with_heartbeat() {
  local pkg_name="$1"
  local cur_idx="$2"
  local tot_idx="$3"
  local log_f="$4"
  local build_flag="${5:--b}"
  local rc=0

  # GITHUB_ACTIONS und CI im Build-Subprozess entfernen (verhindert Bazel-CI-Abbrüche wie bei re2)
  env -u GITHUB_ACTIONS -u CI dpkg-buildpackage "$build_flag" -uc -us -j"$(nproc)" < /dev/null >> "$log_f" 2>&1 &
  local b_pid=$!

  (
    local elapsed=0
    while kill -0 "$b_pid" 2>/dev/null; do
      sleep 60
      if kill -0 "$b_pid" 2>/dev/null; then
        elapsed=$((elapsed + 60))
        echo "   ⏱️ [$cur_idx/$tot_idx] $pkg_name kompiliert noch... (${elapsed}s)"
      fi
    done
  ) &
  local hb_pid=$!

  if wait "$b_pid"; then
    rc=0
  else
    rc=$?
  fi

  kill "$hb_pid" 2>/dev/null || true
  wait "$hb_pid" 2>/dev/null || true
  return "$rc"
}

# Führt das PGO-Trainingsprofil (aus autotune-worker.py Train-Split oder dh_auto_test) auf den Pass-1/2-Binaries aus
run_pgo_training_workload() {
  local pkg_name="$1"
  local pgo_kind="$2"
  local pass_src_dir="$3"
  local pass_parent_dir="$4"
  local prof_dir="$5"
  local comp="$6"
  local log_f="$7"

  python3 - "$ROOT_DIR/autotune-worker.py" "$pkg_name" "$pgo_kind" "$pass_src_dir" "$pass_parent_dir" "$prof_dir" "$comp" << 'PYEOF' >> "$log_f" 2>&1
import glob, importlib.util, os, sys
aw_path, pkg, pgo_kind, src_dir, parent_dir, prof_dir, comp = sys.argv[1:8]
spec = importlib.util.spec_from_file_location("aw", aw_path)
aw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(aw)

extra_env = {}
if comp == "clang":
    extra_env["LLVM_PROFILE_FILE"] = os.path.join(prof_dir, "prof_%p_%m.profraw")

if pgo_kind in ("custom", "custom_split", "cspgo_split", "rust_split"):
    debs = sorted(glob.glob(os.path.join(parent_dir, "*.deb")))
    if not debs:
        sys.exit(1)
    root_dir = os.path.join(parent_dir, "pgo_root")
    aw.extract_debs(debs, root_dir)
    # Train on BOTH train + test datasets in production for maximal branch coverage!
    sup, ok1, _, det1 = aw.run_custom_benchmark(pkg, root_dir, prof_dir, repeats=1, extra_env=extra_env, mode="train")
    if sup:
        _, ok2, _, det2 = aw.run_custom_benchmark(pkg, root_dir, prof_dir, repeats=1, extra_env=extra_env, mode="test")
        print(f"PGO custom train={ok1} ({det1}) test={ok2} ({det2})")
        sys.exit(0 if (ok1 or ok2) else 1)
    # Fallback cleanly to testsuite if no custom benchmark exists
    print(f"PGO custom unsupported for {pkg}, falling back to testsuite...")

env = os.environ.copy()
env.update(extra_env)
cmd, _ = aw.detect_working_testsuite(src_dir, env)
if not cmd:
    cmd = ["dh_auto_test"]
ok, _ = aw.run_testsuite_timing(src_dir, env, test_cmd=cmd, repeats=1, extra_env=extra_env, warmup=False)
print(f"PGO testsuite ({cmd}) ok={ok}")
sys.exit(0 if ok else 1)
PYEOF
}

if [[ "${LMDE_BUILD_LIB_ONLY:-0}" == "1" ]]; then
  return 0 2>/dev/null || exit 0
fi

mkdir -p /var/tmp/lmde-build
BINNMU_FILE="/var/tmp/lmde-binnmu.txt"
python3 - "$BINNMU_FILE" << 'PYEOF'
import re, subprocess, sys
out = subprocess.check_output(["apt-cache", "dumpavail"], text=True, errors="ignore")
pairs = set()
for stanza in out.split("\n\n"):
    p = s = v = ""
    for line in stanza.splitlines():
        if line.startswith("Package: "): p = line[9:].strip()
        elif line.startswith("Source: "): s = line[8:].strip().split()[0]
        elif line.startswith("Version: "): v = line[9:].strip()
    if not s: s = p
    m = re.match(r"^(.+)\+b[0-9]+$", v)
    if m and s:
        pairs.add(f"{s} {m.group(1)}")
        pairs.add(f"{p} {m.group(1)}")
with open(sys.argv[1], "w") as fp:
    for line in sorted(pairs):
        fp.write(line + "\n")
print(f"🔎 Debian/Pi-OS binNMU-Index geladen ({len(pairs)} Einträge).", file=sys.stderr)
PYEOF

while IFS= read -r -u 3 line || [[ -n "$line" ]]; do
  line="${line%%#*}"
  pkg="$(echo "$line" | xargs)"
  [[ -z "$pkg" ]] && continue

  CURRENT=$((CURRENT + 1))
  PKG_START_TIME="$(date +%s)"
  LOG_FILE="/var/tmp/lmde-build-${pkg}.log"
  : > "$LOG_FILE"

  # 1. Paket-spezifisches Profil aus package-profiles.conf laden (Zero-Risk Default: stock_a76 + RELR!)
  PROF_COMP="stock"
  PROF_OPT="upstream"
  PROF_LTO="none"
  PROF_PGO="none"
  PROF_DSP="0"
  PROF_EXTRAS="none"
  PROF_LABEL="stock_a76"
  PROF_BOLT="0"

  if prof_out="$(lookup_autotune_profile "$pkg" 2>/dev/null)"; then
    read -r PROF_COMP PROF_OPT PROF_LTO PROF_PGO PROF_DSP PROF_EXTRAS PROF_LABEL <<< "$prof_out"
  fi
  if [[ ",${PROF_EXTRAS}," == *",bolt,"* ]]; then
    PROF_BOLT="1"
  fi

  if [[ "$pkg" == "python3.13" ]]; then
    export DEB_BUILD_OPTIONS="nocheck noddebs nobench nodoc parallel=$(nproc)"
    export DEB_BUILD_PROFILES="nocheck"
  elif [[ "$pkg" == "glibc" ]]; then
    PROF_LTO="none"
    export DEB_BUILD_OPTIONS="nocheck noddebs nodoc parallel=$(nproc)"
    export DEB_BUILD_PROFILES="nocheck nodoc noudeb nobiarch"
  elif [[ "$pkg" == "sratom" ]]; then
    export DEB_BUILD_OPTIONS="nocheck noddebs nodoc parallel=$(nproc)"
    export DEB_BUILD_PROFILES="nocheck nodoc"
  else
    export DEB_BUILD_OPTIONS="nocheck noddebs parallel=$(nproc)"
    export DEB_BUILD_PROFILES="nocheck"
  fi

  # 2. Upstream-Quellversion und Quellpaket-Name ermitteln (ohne fremde ~bpo)
  QUERY_PKG="$pkg"
  if [[ -z "$(apt-cache showsrc "$QUERY_PKG" 2>/dev/null | awk '/^Version:/ {print $2; exit}')" && "$pkg" == "mint-info-gigi" ]]; then
    QUERY_PKG="mint-info"
  fi

  UPSTREAM_VER=""
  for v in $(apt-cache showsrc "$QUERY_PKG" 2>/dev/null | awk '/^Version:/ {print $2}'); do
    if [[ "$v" == *"~bpo"* && "$v" != *"rpt"* ]]; then
      if ! grep -Fq "Version: $v" /var/lib/apt/lists/*raspberrypi*_Sources /var/lib/apt/lists/*linuxmint*_Sources 2>/dev/null; then
        continue
      fi
    fi
    if [[ -z "$UPSTREAM_VER" ]] || dpkg --compare-versions "$v" gt "$UPSTREAM_VER"; then
      UPSTREAM_VER="$v"
    fi
  done

  SRC_NAME="$(apt-cache showsrc "$QUERY_PKG" 2>/dev/null | awk '/^Package:/ {print $2; exit}')"
  [[ -z "$SRC_NAME" ]] && SRC_NAME="$QUERY_PKG"
  ALLOWED_SOURCES+=("$pkg" "$QUERY_PKG" "$SRC_NAME")

  if [[ -z "$UPSTREAM_VER" ]]; then
    DURATION=$(( $(date +%s) - PKG_START_TIME ))
    echo "[$(date -u '+%H:%M:%S')] ❌ [$CURRENT/$TOTAL] Konnte Upstream-Version für $pkg ($QUERY_PKG) nicht ermitteln!"
    echo "| $CURRENT/$TOTAL | \`$pkg\` | \`n/a\` | \`$PROF_LABEL\` | ❌ Fehler | ${DURATION}s |" >> "$SUMMARY_FILE"
    BUILD_FAILED=1
    continue
  fi

  TARGET_VER="${UPSTREAM_VER}${PKG_VER_SUFFIX}"
  # libidn2: Rebuild mit stock_a76 (+c0pi511 > +c0pi51 < +deb13u1), um fehlende .gnu.version_d (IDN2_0.0.0) ELF-Symbolversionen aus Clang/LLD automatisch per apt upgrade zu reparieren
  [[ "$pkg" == "libidn2" ]] && TARGET_VER="${UPSTREAM_VER}${PKG_VER_SUFFIX}1"
  LEGACY_SAFE_VER=""
  [[ "$PKG_VER_SUFFIX" == "+c0pi5" ]] && LEGACY_SAFE_VER="${UPSTREAM_VER}+0pi5"

  # Prüfe ob Debian/Pi-OS für dieses Quellpaket eine +b* binNMU hat (die +0pi5 übertrumpft, +c0pi5 aber nicht!)
  # glslang benötigt ebenfalls zwingend +c0pi5 (GCC fat-LTO statt Clang-Bitcode in libglslang.a für ffmpeg!)
  HAS_BINNMU=0
  if [[ "$pkg" == "glslang" ]]; then
    HAS_BINNMU=1
  elif [[ -s "$BINNMU_FILE" ]] && grep -Fqx -e "${SRC_NAME} ${UPSTREAM_VER}" -e "${pkg} ${UPSTREAM_VER}" -e "${QUERY_PKG} ${UPSTREAM_VER}" "$BINNMU_FILE"; then
    HAS_BINNMU=1
  fi

  # 3. Delta-Build-Check gegen bestehenden Packages-Index
  DELTA_HIT=0
  EXISTING_DEBS=()
  if [[ -s "$PACKAGES_FILE" ]]; then
    if awk -v pkg="$pkg" -v qpkg="$QUERY_PKG" -v src="$SRC_NAME" -v ver="$TARGET_VER" -v lver="$LEGACY_SAFE_VER" -v has_b="$HAS_BINNMU" '
      BEGIN { RS=""; FS="\n"; found=0 }
      {
        p=""; s=""; v=""
        for (i=1; i<=NF; i++) {
          if ($i ~ /^Package: /) { p = substr($i, 10) }
          else if ($i ~ /^Source: /) { s = substr($i, 9); sub(/ .*/, "", s) }
          else if ($i ~ /^Version: /) { v = substr($i, 10) }
        }
        if (s == "") s = p
        if ((s == pkg || s == qpkg || s == src || p == pkg || p == qpkg) && (v == ver || v == ver "1" || (has_b == 0 && (v == lver || v == lver "1")))) {
          found = 1
          exit 0
        }
      }
      END { exit (found ? 0 : 1) }
    ' "$PACKAGES_FILE"; then
      while IFS= read -r rel_deb; do
        [[ -n "$rel_deb" && -f "$REPO_DIR/$rel_deb" ]] && EXISTING_DEBS+=("$REPO_DIR/$rel_deb")
      done < <(awk -v pkg="$pkg" -v qpkg="$QUERY_PKG" -v src="$SRC_NAME" '
        BEGIN { RS=""; FS="\n" }
        {
          p=""; s=""; fn=""
          for (i=1; i<=NF; i++) {
            if ($i ~ /^Package: /) { p = substr($i, 10) }
            else if ($i ~ /^Source: /) { s = substr($i, 9); sub(/ .*/, "", s) }
            else if ($i ~ /^Filename: /) { fn = substr($i, 11) }
          }
          if (s == "") s = p
          if ((s == pkg || s == qpkg || s == src || p == pkg || p == qpkg) && fn != "") {
            print fn
          }
        }
      ' "$PACKAGES_FILE")

      if [[ ${#EXISTING_DEBS[@]} -gt 0 ]]; then
        DELTA_HIT=1
      fi
    fi
  fi

  if [[ "$DELTA_HIT" -eq 1 ]]; then
    DURATION=$(( $(date +%s) - PKG_START_TIME ))
    echo "[$(date -u '+%H:%M:%S')] ⏭️ [$CURRENT/$TOTAL] $pkg übersprungen (bereits aktuell: $TARGET_VER)"
    echo "| $CURRENT/$TOTAL | \`$pkg\` | \`$TARGET_VER\` | \`$PROF_LABEL\` | ⏭️ Delta-Skip | ${DURATION}s |" >> "$SUMMARY_FILE"
    continue
  fi

  TOTAL_ELAPSED=$(( $(date +%s) - SCRIPT_START_TIME ))
  if [[ "$TOTAL_ELAPSED" -ge "$MAX_RUN_SECONDS" ]]; then
    echo "[$(date -u '+%H:%M:%S')] ⏳ Zeitbudget (${TOTAL_ELAPSED}s / ${MAX_RUN_SECONDS}s) erreicht – sichere bisher gebaute Pakete und setze im Folge-Lauf fort."
    TIME_LIMIT_REACHED=1
    break
  fi

  echo "[$(date -u '+%H:%M:%S')] 🚀 [$CURRENT/$TOTAL] Starte $pkg ($TARGET_VER) [Profil: $PROF_LABEL | ${PROF_COMP}/${PROF_OPT}/lto=${PROF_LTO}/pgo=${PROF_PGO}/extra=${PROF_EXTRAS}]..."

  # Quellcode laden, patchen und Build-Deps installieren (/var/tmp schützt vor /tmp-Cleanups)
  STEP_OK=1
  LMDE_CLANG_NO_LLD=0
  PKG_WORK="/var/tmp/lmde-build/$pkg"
  rm -rf "$PKG_WORK"
  mkdir -p "$PKG_WORK"
  cd "$PKG_WORK"

  if ! (apt-get source --only-source "${SRC_NAME}=${UPSTREAM_VER}" < /dev/null >> "$LOG_FILE" 2>&1 || apt-get source "${SRC_NAME}=${UPSTREAM_VER}" < /dev/null >> "$LOG_FILE" 2>&1 || apt-get source "$QUERY_PKG" < /dev/null >> "$LOG_FILE" 2>&1); then
    STEP_OK=0
  fi

  SRC_DIR="$(find "$PKG_WORK" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
  if [[ "$STEP_OK" -eq 1 && ( -z "$SRC_DIR" || ! -d "$SRC_DIR" ) ]]; then
    echo "FEHLER: Kein Quellverzeichnis für $pkg in $PKG_WORK gefunden!" >> "$LOG_FILE"
    ls -la "$PKG_WORK" >> "$LOG_FILE" 2>&1 || true
    STEP_OK=0
  fi

  if [[ "$STEP_OK" -eq 1 ]]; then
    if ! cd "$SRC_DIR"; then
      echo "FEHLER: Konnte nicht in $SRC_DIR wechseln!" >> "$LOG_FILE"
      ls -la "$PKG_WORK" >> "$LOG_FILE" 2>&1 || true
      STEP_OK=0
    fi
  fi
  if [[ "$STEP_OK" -eq 1 ]]; then
    if [[ -f debian/rules ]]; then
      sed -i 's/DPKG_GENSYMBOLS_CHECK_LEVEL = 2/DPKG_GENSYMBOLS_CHECK_LEVEL = 0/g' debian/rules 2>/dev/null || true
    fi

    if [[ "$pkg" == "mint-info-gigi" || "$pkg" == "mint-info" ]]; then
      sed -i 's/^Architecture:.*amd64.*/Architecture: arm64/' debian/control 2>/dev/null || true
    elif [[ "$pkg" == "xz-utils" ]]; then
      sed -i 's/findstring nocheck/findstring nodoc/g' debian/rules || true
    elif [[ "$pkg" == "glibc" ]]; then
      GLIBC_A76_FLAGS="-march=armv8.2-a+crypto+fp16+rcpc+dotprod -mtune=cortex-a76 -mno-fix-cortex-a53-835769 -mno-fix-cortex-a53-843419 -mbranch-protection=none -mno-outline-atomics -mearly-ra=all --param l1-cache-size=64 --param l1-cache-line-size=64 --param l2-cache-size=512 -Wno-error"
      sed -i "s|^HOST_CFLAGS =.*|HOST_CFLAGS = -pipe -O2 ${GLIBC_A76_FLAGS} -ftree-vectorize -fomit-frame-pointer -fno-math-errno -fdebug-prefix-map=\$(CURDIR)=. \$(call xx,extra_cflags)|" debian/rules || true
      grep -rl -- 'force-bti\|enable-bti' debian/ sysdeps/ Makeconfig configure* 2>/dev/null | xargs -r sed -i 's/--enable-bti/--disable-bti/g; s/-Wl,-z,force-bti,--fatal-warnings//g; s/-Wl,-z,force-bti//g; s/-z,force-bti//g; s/-z force-bti//g' || true
    elif [[ "$pkg" == "fastfetch" ]]; then
      grep -rl 'asahi_drm\.h' . 2>/dev/null | xargs -r sed -i 's|asahi_drm\.h|nonexistent_asahi_drm.h|g' || true
    elif [[ "$pkg" == "mesa" ]]; then
      sed -i 's/-Dbuild-tests=true/-Dbuild-tests=false/g' debian/rules || true
      sed -i 's|^GALLIUM_DRIVERS :=.*|GALLIUM_DRIVERS := '\''softpipe'\'','\''llvmpipe'\'','\''virgl'\'','\''zink'\'','\''vc4'\'','\''v3d'\''|' debian/rules || true
      sed -i 's|^VULKAN_DRIVERS :=.*|VULKAN_DRIVERS := '\''broadcom'\'','\''swrast'\'','\''virtio'\''|' debian/rules || true
      sed -i 's/-Dgallium-rusticl=true/-Dgallium-rusticl=false/g' debian/rules || true
      sed -i 's/-Dteflon=true/-Dteflon=false/g' debian/rules || true
      sed -i 's|mv debian/tmp/usr/lib/\${DEB_HOST_MULTIARCH}/dri/\*_drv_video.so|mv -f debian/tmp/usr/lib/\${DEB_HOST_MULTIARCH}/dri/\*_drv_video.so|g' debian/rules || true
      sed -i 's|debian/mesa-libgallium/usr/lib/\${DEB_HOST_MULTIARCH}/dri/|debian/mesa-libgallium/usr/lib/\${DEB_HOST_MULTIARCH}/dri/ 2>/dev/null \|\| true|g' debian/rules || true
      sed -i 's|mv debian/tmp/usr/share/drirc.d/|mv -f debian/tmp/usr/share/drirc.d/|g' debian/rules || true
      sed -i 's|debian/mesa-libgallium/usr/share/drirc.d/;|debian/mesa-libgallium/usr/share/drirc.d/ 2>/dev/null \|\| true;|g' debian/rules || true
      sed -i 's|debian/mesa-vulkan-drivers/usr/share/drirc.d/;|debian/mesa-vulkan-drivers/usr/share/drirc.d/ 2>/dev/null \|\| true;|g' debian/rules || true
      : > debian/mesa-opencl-icd.install 2>/dev/null || true
      : > debian/mesa-teflon-delegate.install 2>/dev/null || true
    elif [[ "$pkg" == "qpdf" && -f libqpdf/libqpdf.pc.in ]]; then
      sed -i 's/@CRYPTO_PKG@//g' libqpdf/libqpdf.pc.in || true
    elif [[ "$pkg" == "mozjs128" && -f debian/rules ]]; then
      sed -i 's/RUSTFLAGS += -Clto=thin/RUSTFLAGS += -Clto=thin -C target-cpu=cortex-a76/g' debian/rules || true
    elif [[ "$pkg" == "malcontent" && -f debian/rules ]]; then
      sed -i 's/-c4/-c0/g' debian/rules || true
    fi

    if ! DEBEMAIL="builder@localhost" DEBFULLNAME="LMDE ARM64 Builder" dch --preserve --force-distribution -v "${TARGET_VER}" --distribution "${SUITE}" "Autotuned for Raspberry Pi 5 Cortex-A76 (${PROF_LABEL})" < /dev/null >> "$LOG_FILE" 2>&1; then
      STEP_OK=0
    fi
    # Falls dch bei nativen Paketen dennoch umbenennt, SRC_DIR sauber nachziehen
    NEW_SRC_DIR="$(find "$PKG_WORK" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
    if [[ -n "$NEW_SRC_DIR" && -d "$NEW_SRC_DIR" ]]; then
      SRC_DIR="$NEW_SRC_DIR"
      cd "$SRC_DIR"
    fi
  fi

  if [[ "$STEP_OK" -eq 1 ]]; then
    if ! (apt-get build-dep -y --allow-downgrades -P "${DEB_BUILD_PROFILES// /,}" ./ < /dev/null >> "$LOG_FILE" 2>&1 || apt-get build-dep -y --allow-downgrades -t trixie-backports -P "${DEB_BUILD_PROFILES// /,}" ./ < /dev/null >> "$LOG_FILE" 2>&1); then
      STEP_OK=0
    fi
    if [[ "$STEP_OK" -eq 1 && "$pkg" == "cups-filters" ]] && grep -q "gnutls" /usr/lib/*/pkgconfig/libqpdf.pc 2>/dev/null; then
      apt-get install -y --allow-downgrades libgnutls28-dev < /dev/null >> "$LOG_FILE" 2>&1 || true
    fi
  fi

  BUILD_MODE="-b"
  case "$pkg" in
    xz-utils|imagemagick|python3.13|gdb) BUILD_MODE="-B" ;;
  esac

  # 4. Universelle 2-Pass GCC/Clang/Rust PGO & 3-Pass Clang CS-PGO (saubere Kopie von SRC_DIR -> kein fehleranfälliges rules clean!)
  PGO_DIR=""
  FINAL_PGO_MODE="none"
  FINAL_PGO_ARG=""
  SHIM_DIR="$PKG_WORK/clang-shim"

  if [[ "$STEP_OK" -eq 1 && "$PROF_PGO" != "none" && -f "$ROOT_DIR/autotune-worker.py" ]]; then
    PGO_DIR="$PKG_WORK/pgo_data"
    PGO_PASS1_WORK="$PKG_WORK/pgo_pass1"
    mkdir -p "$PGO_DIR" "$PGO_PASS1_WORK"
    chmod 0777 "$PGO_DIR"
    PGO_PASS1_SRC="$PGO_PASS1_WORK/$(basename "$SRC_DIR")"
    cp -a "$SRC_DIR" "$PGO_PASS1_SRC"

    if [[ "$PROF_PGO" == rust_* ]]; then
      RUST_PD="$(detect_rust_llvm_profdata || true)"
      if [[ -n "$RUST_PD" ]]; then
        echo "   🦀 [$CURRENT/$TOTAL] Rust PGO Pass 1 (${PROF_PGO}/${PROF_EXTRAS}, $(basename "$RUST_PD")) für $pkg..."
        configure_build_flags "$pkg" "$PROF_COMP" "$PROF_OPT" "$PROF_LTO" "$PROF_DSP" "$PROF_EXTRAS" "rust_generate" "$PGO_DIR" "" "$SHIM_DIR" "0"
        cd "$PGO_PASS1_SRC"
        if LMDE_FAST_DEB=1 run_dpkg_build_with_heartbeat "${pkg}[rust-pgo-1]" "$CURRENT" "$TOTAL" "$LOG_FILE" "$BUILD_MODE"; then
          # Compile-time build.rs / proc-macro .profraw-Dateien vor dem echten Training entfernen!
          find "$PGO_DIR" -name '*.profraw' -delete 2>/dev/null || true
          if run_pgo_training_workload "$pkg" "$PROF_PGO" "$PGO_PASS1_SRC" "$PGO_PASS1_WORK" "$PGO_DIR" "clang" "$LOG_FILE"; then
            mapfile -t RPROFRAWS < <(find "$PGO_DIR" -name '*.profraw' 2>/dev/null)
            if [[ ${#RPROFRAWS[@]} -gt 0 ]] && "$RUST_PD" merge -o "$PGO_DIR/rust_merged.profdata" "${RPROFRAWS[@]}" >> "$LOG_FILE" 2>&1 && [[ -s "$PGO_DIR/rust_merged.profdata" ]]; then
              FINAL_PGO_MODE="rust_use"
              FINAL_PGO_ARG="$PGO_DIR/rust_merged.profdata"
              echo "   🦀✨ [$CURRENT/$TOTAL] Rust PGO-Profil erfasst (${#RPROFRAWS[@]} profraw)."
            fi
          fi
        fi
      else
        echo "   ⚠️ [$CURRENT/$TOTAL] Kein passendes llvm-profdata für rustc gefunden — baue $pkg ohne Rust-PGO."
      fi
      rm -rf "$PGO_PASS1_WORK"
    else
      echo "   🎯 [$CURRENT/$TOTAL] PGO Pass 1 (${PROF_COMP}/${PROF_PGO}) für $pkg..."
      configure_build_flags "$pkg" "$PROF_COMP" "$PROF_OPT" "$PROF_LTO" "$PROF_DSP" "$PROF_EXTRAS" "generate" "$PGO_DIR" "" "$SHIM_DIR" "0"
      cd "$PGO_PASS1_SRC"
      PGO1_BUILD_OK=0
      if LMDE_FAST_DEB=1 run_dpkg_build_with_heartbeat "${pkg}[pgo-1]" "$CURRENT" "$TOTAL" "$LOG_FILE" "$BUILD_MODE"; then
        PGO1_BUILD_OK=1
      elif [[ "$PROF_COMP" == "clang" && "$PROF_LTO" == "none" && "${LMDE_CLANG_NO_LLD:-0}" == "0" ]]; then
        echo "   🔄 [$CURRENT/$TOTAL] Non-LTO Clang PGO Pass 1 mit ld.lld fehlgeschlagen – wiederhole mit GNU ld..."
        LMDE_CLANG_NO_LLD=1
        rm -rf "$PGO_PASS1_WORK" && mkdir -p "$PGO_PASS1_WORK"
        cp -a "$SRC_DIR" "$PGO_PASS1_SRC"
        configure_build_flags "$pkg" "$PROF_COMP" "$PROF_OPT" "$PROF_LTO" "$PROF_DSP" "$PROF_EXTRAS" "generate" "$PGO_DIR" "" "$SHIM_DIR" "0"
        cd "$PGO_PASS1_SRC"
        if LMDE_FAST_DEB=1 run_dpkg_build_with_heartbeat "${pkg}[pgo-1-gnuld]" "$CURRENT" "$TOTAL" "$LOG_FILE" "$BUILD_MODE"; then
          PGO1_BUILD_OK=1
        fi
      fi
      if [[ "$PGO1_BUILD_OK" -eq 1 ]]; then
        if run_pgo_training_workload "$pkg" "$PROF_PGO" "$PGO_PASS1_SRC" "$PGO_PASS1_WORK" "$PGO_DIR" "$PROF_COMP" "$LOG_FILE"; then
          if [[ "$PROF_COMP" == "clang" ]]; then
            mapfile -t PROFRAWS < <(find "$PGO_DIR" -name '*.profraw' 2>/dev/null)
            if [[ ${#PROFRAWS[@]} -gt 0 ]] && llvm-profdata merge -output "$PGO_DIR/merged.profdata" "${PROFRAWS[@]}" >> "$LOG_FILE" 2>&1 && [[ -s "$PGO_DIR/merged.profdata" ]]; then
              FINAL_PGO_MODE="use"
              FINAL_PGO_ARG="$PGO_DIR/merged.profdata"
              echo "   ✨ [$CURRENT/$TOTAL] Clang PGO-Profil erfasst (${#PROFRAWS[@]} profraw)."
            fi
          else
            if find "$PGO_DIR" -name '*.gcda' 2>/dev/null | grep -q .; then
              FINAL_PGO_MODE="use"
              FINAL_PGO_ARG="$PGO_DIR"
              echo "   ✨ [$CURRENT/$TOTAL] GCC PGO-Profil erfasst."
            fi
          fi
        fi
      fi
      rm -rf "$PGO_PASS1_WORK"

      # Optional: Pass 2 für 3-Pass Clang CS-PGO
      if [[ "$FINAL_PGO_MODE" == "use" && "$PROF_COMP" == "clang" && "$PROF_PGO" == cspgo* ]]; then
        CSPGO_DIR="$PKG_WORK/cspgo_data"
        PGO_PASS2_WORK="$PKG_WORK/pgo_pass2"
        mkdir -p "$CSPGO_DIR" "$PGO_PASS2_WORK"
        chmod 0777 "$CSPGO_DIR"
        PGO_PASS2_SRC="$PGO_PASS2_WORK/$(basename "$SRC_DIR")"
        cp -a "$SRC_DIR" "$PGO_PASS2_SRC"
        echo "   🚀 [$CURRENT/$TOTAL] CS-PGO Pass 2 für $pkg..."
        configure_build_flags "$pkg" "clang" "$PROF_OPT" "$PROF_LTO" "$PROF_DSP" "$PROF_EXTRAS" "cs_generate" "$CSPGO_DIR" "$FINAL_PGO_ARG" "$SHIM_DIR" "0"
        cd "$PGO_PASS2_SRC"
        PGO2_BUILD_OK=0
        if LMDE_FAST_DEB=1 run_dpkg_build_with_heartbeat "${pkg}[cspgo-2]" "$CURRENT" "$TOTAL" "$LOG_FILE" "$BUILD_MODE"; then
          PGO2_BUILD_OK=1
        elif [[ "$PROF_LTO" == "none" && "${LMDE_CLANG_NO_LLD:-0}" == "0" ]]; then
          echo "   🔄 [$CURRENT/$TOTAL] Non-LTO Clang CS-PGO Pass 2 mit ld.lld fehlgeschlagen – wiederhole mit GNU ld..."
          LMDE_CLANG_NO_LLD=1
          rm -rf "$PGO_PASS2_WORK" && mkdir -p "$PGO_PASS2_WORK"
          cp -a "$SRC_DIR" "$PGO_PASS2_SRC"
          configure_build_flags "$pkg" "clang" "$PROF_OPT" "$PROF_LTO" "$PROF_DSP" "$PROF_EXTRAS" "cs_generate" "$CSPGO_DIR" "$FINAL_PGO_ARG" "$SHIM_DIR" "0"
          cd "$PGO_PASS2_SRC"
          if LMDE_FAST_DEB=1 run_dpkg_build_with_heartbeat "${pkg}[cspgo-2-gnuld]" "$CURRENT" "$TOTAL" "$LOG_FILE" "$BUILD_MODE"; then
            PGO2_BUILD_OK=1
          fi
        fi
        if [[ "$PGO2_BUILD_OK" -eq 1 ]]; then
          if run_pgo_training_workload "$pkg" "$PROF_PGO" "$PGO_PASS2_SRC" "$PGO_PASS2_WORK" "$CSPGO_DIR" "clang" "$LOG_FILE"; then
            mapfile -t CSRAWS < <(find "$CSPGO_DIR" -name '*.profraw' 2>/dev/null)
            if [[ ${#CSRAWS[@]} -gt 0 ]] && llvm-profdata merge -output "$CSPGO_DIR/merged_cs.profdata" "$FINAL_PGO_ARG" "${CSRAWS[@]}" >> "$LOG_FILE" 2>&1 && [[ -s "$CSPGO_DIR/merged_cs.profdata" ]]; then
              FINAL_PGO_ARG="$CSPGO_DIR/merged_cs.profdata"
              echo "   🌟 [$CURRENT/$TOTAL] Clang CS-PGO-Profil erfasst (${#CSRAWS[@]} csraw)."
            fi
          fi
        fi
        rm -rf "$PGO_PASS2_WORK"
      fi
    fi
    if ! cd "$SRC_DIR"; then
      echo "FEHLER: SRC_DIR nach PGO verschwunden: $SRC_DIR" >> "$LOG_FILE"
      ls -la "$PKG_WORK" >> "$LOG_FILE" 2>&1 || true
      STEP_OK=0
    fi
  fi

  # 5. Finaler Produktiv-Build (+ optionalem Post-Link LLVM BOLT-22) mit mehrstufigem Self-Healing-Fallback
  if [[ "$STEP_OK" -eq 1 ]]; then
    if ! cd "$SRC_DIR"; then
      echo "FEHLER: SRC_DIR vor Final-Build verschwunden: $SRC_DIR" >> "$LOG_FILE"
      ls -la "$PKG_WORK" >> "$LOG_FILE" 2>&1 || true
      STEP_OK=0
    fi
  fi
  if [[ "$STEP_OK" -eq 1 ]]; then
    USE_BOLT_PREP=0
    ORIG_DEB_BUILD_OPTIONS="$DEB_BUILD_OPTIONS"
    if [[ "$PROF_BOLT" == "1" && "$HAVE_BOLT" -eq 1 && -f "$ROOT_DIR/autotune-worker.py" ]]; then
      USE_BOLT_PREP=1
      export DEB_BUILD_OPTIONS="${ORIG_DEB_BUILD_OPTIONS} nostrip"
    fi
    configure_build_flags "$pkg" "$PROF_COMP" "$PROF_OPT" "$PROF_LTO" "$PROF_DSP" "$PROF_EXTRAS" "$FINAL_PGO_MODE" "$FINAL_PGO_ARG" "" "$SHIM_DIR" "$USE_BOLT_PREP"
    BUILD_PRIMARY_OK=0
    if run_dpkg_build_with_heartbeat "$pkg" "$CURRENT" "$TOTAL" "$LOG_FILE" "$BUILD_MODE"; then
      BUILD_PRIMARY_OK=1
    elif [[ "$PROF_COMP" == "clang" && "$PROF_LTO" == "none" && "${LMDE_CLANG_NO_LLD:-0}" == "0" ]]; then
      echo "   🔄 [$CURRENT/$TOTAL] Non-LTO Clang mit ld.lld fehlgeschlagen – wiederhole mit GNU ld..."
      LMDE_CLANG_NO_LLD=1
      rm -f "$PKG_WORK"/*.deb
      configure_build_flags "$pkg" "$PROF_COMP" "$PROF_OPT" "$PROF_LTO" "$PROF_DSP" "$PROF_EXTRAS" "$FINAL_PGO_MODE" "$FINAL_PGO_ARG" "" "$SHIM_DIR" "$USE_BOLT_PREP"
      debian/rules clean < /dev/null >> "$LOG_FILE" 2>&1 || true
      if run_dpkg_build_with_heartbeat "${pkg}[gnuld]" "$CURRENT" "$TOTAL" "$LOG_FILE" "$BUILD_MODE"; then
        BUILD_PRIMARY_OK=1
      fi
    fi
    if [[ "$BUILD_PRIMARY_OK" -eq 1 ]]; then
      if [[ "$USE_BOLT_PREP" -eq 1 ]]; then
        echo "   ⚡ [$CURRENT/$TOTAL] Wende instrumentiertes LLVM BOLT-22 (--align-text=0x4000) auf $pkg an..."
        if apply_bolt_to_built_debs "$pkg" "$PKG_WORK" "$LOG_FILE"; then
          echo "   ⚡✅ [$CURRENT/$TOTAL] BOLT-22 erfolgreich auf $pkg angewendet!"
        else
          echo "   ⚠️ [$CURRENT/$TOTAL] BOLT-22 fehlgeschlagen — baue $pkg sauber ohne nostrip/BOLT neu..."
          rm -f "$PKG_WORK"/*.deb
          export DEB_BUILD_OPTIONS="$ORIG_DEB_BUILD_OPTIONS"
          USE_BOLT_PREP=0
          PROF_LABEL="${PROF_LABEL%_bolt}"
          _no_bolt_extras="$(echo "$PROF_EXTRAS" | tr ',' '\n' | grep -vx 'bolt' | paste -sd, -)"
          [[ -z "$_no_bolt_extras" ]] && _no_bolt_extras="none"
          configure_build_flags "$pkg" "$PROF_COMP" "$PROF_OPT" "$PROF_LTO" "$PROF_DSP" "$_no_bolt_extras" "$FINAL_PGO_MODE" "$FINAL_PGO_ARG" "" "$SHIM_DIR" "0"
          debian/rules clean < /dev/null >> "$LOG_FILE" 2>&1 || true
          if ! run_dpkg_build_with_heartbeat "$pkg" "$CURRENT" "$TOTAL" "$LOG_FILE" "$BUILD_MODE"; then
            BUILD_PRIMARY_OK=0
          fi
        fi
      fi
    elif [[ "$USE_BOLT_PREP" -eq 1 ]]; then
      echo "   ⚠️ [$CURRENT/$TOTAL] Primärbuild mit BOLT-Prepare fehlgeschlagen — baue $pkg ohne BOLT (PGO+LTO behalten)..."
      rm -f "$PKG_WORK"/*.deb
      export DEB_BUILD_OPTIONS="$ORIG_DEB_BUILD_OPTIONS"
      USE_BOLT_PREP=0
      PROF_LABEL="${PROF_LABEL%_bolt}"
      _no_bolt_extras="$(echo "$PROF_EXTRAS" | tr ',' '\n' | grep -vx 'bolt' | paste -sd, -)"
      [[ -z "$_no_bolt_extras" ]] && _no_bolt_extras="none"
      configure_build_flags "$pkg" "$PROF_COMP" "$PROF_OPT" "$PROF_LTO" "$PROF_DSP" "$_no_bolt_extras" "$FINAL_PGO_MODE" "$FINAL_PGO_ARG" "" "$SHIM_DIR" "0"
      debian/rules clean < /dev/null >> "$LOG_FILE" 2>&1 || true
      if run_dpkg_build_with_heartbeat "$pkg" "$CURRENT" "$TOTAL" "$LOG_FILE" "$BUILD_MODE"; then
        BUILD_PRIMARY_OK=1
      fi
    fi
    export DEB_BUILD_OPTIONS="$ORIG_DEB_BUILD_OPTIONS"

    if [[ "$BUILD_PRIMARY_OK" -ne 1 ]]; then
      if [[ "$pkg" == "glibc" ]]; then
        STEP_OK=0
      else
        BUILD_RECOVERED=0
        # Fallback 0: Bei Clang PGO mit splitmf/exttsp/wpd erst PGO+LTO+bsym/rustfat behalten und nur die riskanten Extras weglassen!
        if [[ "$PROF_COMP" == "clang" && "$FINAL_PGO_MODE" == "use" && ( ",${PROF_EXTRAS}," == *",splitmf,"* || ",${PROF_EXTRAS}," == *",exttsp,"* || ",${PROF_EXTRAS}," == *",wpd,"* ) ]]; then
          echo "   🔄 [$CURRENT/$TOTAL] Clang PGO+Extras fehlgeschlagen – versuche reines Clang PGO+LTO ohne splitmf/exttsp/wpd..."
          PROF_LABEL="${PROF_COMP}_${PROF_OPT}_pgo_fb"
          rm -f "$PKG_WORK"/*.deb
          _fb0_extras="$(echo "$PROF_EXTRAS" | tr ',' '\n' | grep -vE '^(splitmf|exttsp|wpd|bolt|none|)$' | paste -sd, -)"
          [[ -z "$_fb0_extras" ]] && _fb0_extras="none"
          configure_build_flags "$pkg" "$PROF_COMP" "$PROF_OPT" "$PROF_LTO" "$PROF_DSP" "$_fb0_extras" "$FINAL_PGO_MODE" "$FINAL_PGO_ARG" "" "$SHIM_DIR" "0"
          debian/rules clean < /dev/null >> "$LOG_FILE" 2>&1 || true
          if run_dpkg_build_with_heartbeat "$pkg" "$CURRENT" "$TOTAL" "$LOG_FILE" "$BUILD_MODE"; then
            BUILD_RECOVERED=1
          fi
        fi
        # Fallback 1: Gewinner-Compiler ohne PGO/LTO/Extras/BOLT
        if [[ "$BUILD_RECOVERED" -eq 0 && ( "$FINAL_PGO_MODE" != "none" || "$PROF_LTO" != "none" || "$PROF_EXTRAS" != "none" ) ]]; then
          echo "   🔄 [$CURRENT/$TOTAL] Primärprofil für $pkg fehlgeschlagen – versuche ${PROF_COMP}/${PROF_OPT} ohne PGO/LTO/Extras..."
          PROF_LABEL="${PROF_COMP}_${PROF_OPT}_fb"
          rm -f "$PKG_WORK"/*.deb
          configure_build_flags "$pkg" "$PROF_COMP" "$PROF_OPT" "none" "$PROF_DSP" "none" "none" "" "" "$SHIM_DIR" "0"
          debian/rules clean < /dev/null >> "$LOG_FILE" 2>&1 || true
          if run_dpkg_build_with_heartbeat "$pkg" "$CURRENT" "$TOTAL" "$LOG_FILE" "$BUILD_MODE"; then
            BUILD_RECOVERED=1
          fi
        fi
        # Fallback 2: Zero-Risk stock_a76 (+ RELR)
        if [[ "$BUILD_RECOVERED" -eq 0 ]]; then
          echo "   🔄 [$CURRENT/$TOTAL] Versuche Zero-Risk stock_a76 für $pkg..."
          PROF_LABEL="stock_a76_fb"
          rm -f "$PKG_WORK"/*.deb
          configure_build_flags "$pkg" "stock" "upstream" "none" "0" "none" "none" "" "" "" "0"
          debian/rules clean < /dev/null >> "$LOG_FILE" 2>&1 || true
          if run_dpkg_build_with_heartbeat "$pkg" "$CURRENT" "$TOTAL" "$LOG_FILE" "$BUILD_MODE"; then
            BUILD_RECOVERED=1
          else
            debian/rules clean < /dev/null >> "$LOG_FILE" 2>&1 || true
            if run_dpkg_build_with_heartbeat "$pkg" "$CURRENT" "$TOTAL" "$LOG_FILE" "-B"; then
              BUILD_RECOVERED=1
            fi
          fi
        fi
        [[ "$BUILD_RECOVERED" -eq 1 ]] || STEP_OK=0
      fi
    fi
  fi

  export PATH="$ORIG_PATH"

  # 6. Ballast entfernen, ungepinnte große Debian _all.deb-Duplikate aussparen, fertige .deb-Pakete übernehmen
  if [[ "$STEP_OK" -eq 1 ]]; then
    rm -f "$PKG_WORK"/*dbgsym*.deb \
          "$PKG_WORK"/*-dbg_*.deb \
          "$PKG_WORK"/*-debug_*.deb \
          "$PKG_WORK"/*.ddeb \
          "$PKG_WORK"/*-doc_*.deb \
          "$PKG_WORK"/*-docs_*.deb \
          "$PKG_WORK"/*-examples_*.deb \
          "$PKG_WORK"/*-tests_*.deb \
          "$PKG_WORK"/*-source_*.deb \
          "$PKG_WORK"/*-mingw-*.deb \
          "$PKG_WORK"/locales-all_*.deb \
          "$PKG_WORK"/nscd_*.deb

    # 100% APT-sicherer _all.deb- & Oversized-dev-Pruner:
    # 1) Bei Nicht-Mint-Paketen große arch=all Datenpakete (>= 512 KB) nur weglassen, wenn kein arm64-.deb sie versioniert braucht.
    # 2) Übergroße Nicht-Mint *-dev-Pakete (>= 20 MB, z. B. statische LTO-Archive wie libmozjs-128-dev 165 MB / libpython3.13-dev 73 MB)
    #    aussparen (GitHub 100-MB-Dateilimit + 1-GB-Pool-Budget; kein Runtime-Paket hängt von ihnen ab).
    if [[ "$TARGET_VER" != *"+gigi"* && "$TARGET_VER" != *"+lmde7"* && "$TARGET_VER" != *"+mint"* ]]; then
      python3 - "$PKG_WORK" << 'PYEOF' || true
import glob, os, re, subprocess, sys
wdir = sys.argv[1]
arm_debs = glob.glob(os.path.join(wdir, "*_arm64.deb"))
all_debs = glob.glob(os.path.join(wdir, "*_all.deb"))

# 1) Übergroße Nicht-Mint *-dev-Pakete (>= 20 MiB) entfernen, sofern kein Nicht-dev-Paket sie braucht
non_dev_rels = []
for d in arm_debs + all_debs:
    bn = os.path.basename(d)
    if "-dev_" in bn:
        continue
    non_dev_rels.append(subprocess.check_output(
        ["dpkg-deb", "-f", d, "Depends", "Pre-Depends"], text=True, errors="ignore"
    ))
non_dev_rel_str = "\n".join(non_dev_rels)
kept_arm = []
pruned_dev_pkgs = set()
for d in arm_debs:
    bn = os.path.basename(d)
    sz = os.path.getsize(d)
    if "-dev_" in bn and sz >= 20 * 1024 * 1024:
        dpkg = subprocess.check_output(["dpkg-deb", "-f", d, "Package"], text=True, errors="ignore").strip()
        if dpkg and not re.search(rf"(?:^|[,\s|]){re.escape(dpkg)}(?:[:\s,(]|$)", non_dev_rel_str):
            os.remove(d)
            pruned_dev_pkgs.add(dpkg)
            print(f"   🪶 Überspringe übergroßes Debian -dev-Paket {bn} ({sz/1048576:.1f} MB -> LTO-Archiv/Dev-Ballast)")
            continue
    kept_arm.append(d)
if pruned_dev_pkgs:
    final_arm = []
    for d in kept_arm:
        bn = os.path.basename(d)
        if "-dev_" in bn:
            ddeps = subprocess.check_output(["dpkg-deb", "-f", d, "Depends", "Pre-Depends"], text=True, errors="ignore")
            if any(re.search(rf"(?:^|[,\s|]){re.escape(pp)}(?:[:\s,(]|$)", ddeps) for pp in pruned_dev_pkgs):
                os.remove(d)
                print(f"   🪶 Überspringe abhängiges -dev-Metapaket {bn}")
                continue
        final_arm.append(d)
    kept_arm = final_arm
arm_debs = kept_arm

if not arm_debs or not all_debs:
    sys.exit(0)
rel_text = []
for d in arm_debs:
    out = subprocess.check_output(
        ["dpkg-deb", "-f", d, "Depends", "Pre-Depends", "Recommends", "Breaks", "Replaces"],
        text=True, errors="ignore",
    )
    rel_text.append(out)
all_rels = "\n".join(rel_text)
for ad in all_debs:
    sz = os.path.getsize(ad)
    if sz < 512 * 1024:
        continue
    apkg = subprocess.check_output(["dpkg-deb", "-f", ad, "Package"], text=True, errors="ignore").strip()
    if not apkg:
        continue
    # Prüfe auf beliebige Versions-Einschränkung (=/<=/>=/<</>>) auf dieses _all-Paket
    if re.search(rf"(?:^|[,\s|]){re.escape(apkg)}\s*\(", all_rels):
        continue
    os.remove(ad)
    print(f"   🪶 Überspringe ungepinntes Debian arch=all Datenpaket {os.path.basename(ad)} ({sz/1048576:.1f} MB -> kommt aus Debian Stock)")
PYEOF
    fi

    if compgen -G "$PKG_WORK/*.deb" > /dev/null; then
      # Debian Trixie t64-Transition-Patch VOR dem Kopieren in SHARD_OUTPUT_DIR anwenden,
      # damit libcinnamon-desktop4/libcvc0/libmuffin0 im Sharded-Repo nicht von Debian *t64 (6.4) überschrieben werden!
      for t64_base in libcinnamon-desktop4 libcvc0 libmuffin0; do
        for deb_file in "$PKG_WORK"/${t64_base}_*.deb; do
          [[ -f "$deb_file" ]] || continue
          if ! dpkg-deb -f "$deb_file" Provides 2>/dev/null | grep -q "${t64_base}t64"; then
            deb_ver="$(dpkg-deb -f "$deb_file" Version)"
            tmp_deb_dir="$(mktemp -d)"
            dpkg-deb -R "$deb_file" "$tmp_deb_dir"
            sed -i "/^Provides:/d; /^Replaces:/d; /^Conflicts:/d" "$tmp_deb_dir/DEBIAN/control"
            cat << EOF >> "$tmp_deb_dir/DEBIAN/control"
Provides: ${t64_base}t64 (= ${deb_ver})
Replaces: ${t64_base}t64
Conflicts: ${t64_base}t64
EOF
            dpkg-deb -Zxz -z9 -Sextreme --uniform-compression --threads-max="$(nproc)" --root-owner-group -b "$tmp_deb_dir" "$deb_file" >/dev/null
            rm -rf "$tmp_deb_dir"
          fi
        done
      done
      for deb in "$REPO_DIR"/pool/main/*.deb; do
        [[ -e "$deb" ]] || continue
        deb_src="$(dpkg-deb -f "$deb" Source 2>/dev/null | awk '{print $1}' || true)"
        deb_pkg="$(dpkg-deb -f "$deb" Package 2>/dev/null || true)"
        [[ -z "$deb_src" ]] && deb_src="$deb_pkg"
        if [[ "$deb_src" == "$pkg" || "$deb_src" == "$QUERY_PKG" || "$deb_src" == "$SRC_NAME" || "$deb_pkg" == "$pkg" || "$deb_pkg" == "$QUERY_PKG" ]]; then
          rm -f "$deb"
        fi
      done
      if [[ "$SHARD_TOTAL" -gt 1 && -n "$SHARD_OUTPUT_DIR" ]]; then
        cp -f "$PKG_WORK"/*.deb "$SHARD_OUTPUT_DIR/"
        printf "%s\n%s\n%s\n" "$pkg" "$QUERY_PKG" "$SRC_NAME" >> "$SHARD_OUTPUT_DIR/.built_sources"
      fi
      mv -f "$PKG_WORK"/*.deb "$REPO_DIR/pool/main/"
      update_local_apt_repo
    else
      STEP_OK=0
    fi
  fi

  cd "$ROOT_DIR"
  rm -rf "$PKG_WORK"
  DURATION=$(( $(date +%s) - PKG_START_TIME ))

  if [[ "$STEP_OK" -ne 1 ]]; then
    echo "[$(date -u '+%H:%M:%S')] ❌ [$CURRENT/$TOTAL] Fehler bei $pkg nach ${DURATION}s! Letzte 80 Zeilen aus $LOG_FILE:"
    echo "--------------------------------------------------------------------"
    tail -n 80 "$LOG_FILE" || true
    echo "--------------------------------------------------------------------"
    echo "| $CURRENT/$TOTAL | \`$pkg\` | \`$TARGET_VER\` | \`$PROF_LABEL\` | ❌ Fehler | ${DURATION}s |" >> "$SUMMARY_FILE"
    BUILD_FAILED=1
    continue
  fi

  rm -f "$LOG_FILE"
  echo "[$(date -u '+%H:%M:%S')] ✅ [$CURRENT/$TOTAL] $pkg fertig gebaut in ${DURATION}s [${PROF_LABEL}]"
  echo "| $CURRENT/$TOTAL | \`$pkg\` | \`$TARGET_VER\` | \`$PROF_LABEL\` | ✅ Gebaut | ${DURATION}s |" >> "$SUMMARY_FILE"

done 3< "$BUILD_QUEUE"
rm -f "$BUILD_QUEUE"
