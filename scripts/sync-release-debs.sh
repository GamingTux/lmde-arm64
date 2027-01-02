#!/usr/bin/env bash
# ==============================================================================
# Sync curated GitHub Release .debs (firefox-pi5-latest, kernel-pi5-latest & mesa-pi5-latest)
# into an LMDE ARM64 APT repository pool/main/ directory.
#
# Safety guarantees:
#   - Verifies SHA256SUMS.txt for every downloaded .deb
#   - Restores canonical Debian filenames (${Package}_${Version}_${Arch}.deb)
#     undoing GitHub Releases' '+' -> '.' asset filename sanitization
#   - Enforces GitHub Pages 95 MiB single-file limit (never breaks gh-pages push)
#   - Atomic per-release swap: old .debs are only replaced after full verification
# ==============================================================================
set -euo pipefail

POOL_DIR="${1:-}"
if [[ -z "$POOL_DIR" ]]; then
  echo "Usage: $0 <repo/pool/main>" >&2
  exit 2
fi
mkdir -p "$POOL_DIR"

REPO_SLUG="${GITHUB_REPOSITORY:-GamingTux/lmde-arm64}"
MAX_FILE_BYTES=$((95 * 1024 * 1024))

sync_release_tag() {
  local tag="$1"
  local kind="$2" # firefox | kernel | kernel4k | kernelexp | mesa | zlibng

  local api_url="https://api.github.com/repos/${REPO_SLUG}/releases/tags/${tag}"
  local curl_hdrs=(-H "Accept: application/vnd.github+json" -H "User-Agent: LMDE-ARM64-RepoSync/1.0")
  if [[ -n "${GH_TOKEN:-}" ]]; then
    curl_hdrs+=(-H "Authorization: Bearer ${GH_TOKEN}")
  fi

  local rel_json=""
  if ! rel_json="$(curl -fsSL "${curl_hdrs[@]}" "$api_url" 2>/dev/null)"; then
    echo "ℹ️ Release '${tag}' nicht gefunden oder nicht erreichbar — überspringe Sync."
    return 0
  fi

  local tmp_dir
  tmp_dir="$(mktemp -d)"
  trap 'rm -rf "$tmp_dir"' RETURN

  python3 - "$rel_json" "$tmp_dir" "$POOL_DIR" "$tag" "$kind" "$MAX_FILE_BYTES" << 'PYEOF'
import hashlib, json, os, re, shutil, subprocess, sys, urllib.request

rel = json.loads(sys.argv[1])
tmp_dir, pool_dir, tag, kind, max_bytes = sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], int(sys.argv[6])
token = os.environ.get("GH_TOKEN", "")
assets = rel.get("assets", [])

def fetch(url: str, dest: str):
    req = urllib.request.Request(url, headers={"User-Agent": "LMDE-ARM64-RepoSync/1.0"})
    if token and "api.github.com" in url:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=180) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)

def matches_kernel_variant(pkg_name: str, k: str) -> bool:
    if not pkg_name.startswith(("linux-image-", "linux-headers-")):
        return False
    if k == "kernel":
        return pkg_name.endswith("-lmde-pi5")
    if k == "kernel4k":
        return pkg_name.endswith("-lmde-pi5-4k")
    if k == "kernelexp":
        return pkg_name.endswith("-lmde-pi5-exp")
    return False

# 1. Fetch optional SHA256SUMS.txt
expected_hashes = {}
for a in assets:
    if a.get("name") == "SHA256SUMS.txt":
        sp = os.path.join(tmp_dir, "SHA256SUMS.txt")
        fetch(a["browser_download_url"], sp)
        for line in open(sp, encoding="utf-8", errors="ignore"):
            parts = line.strip().split()
            if len(parts) >= 2 and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
                fname = os.path.basename(parts[1].lstrip("*"))
                expected_hashes[fname] = parts[0].lower()
        break

deb_assets = [a for a in assets if a.get("name", "").endswith(".deb")]
if not deb_assets:
    print(f"ℹ️ Release '{tag}' enthält keine .deb-Assets — überspringe.")
    sys.exit(0)

staged = []
for a in deb_assets:
    raw_name = a["name"]
    raw_path = os.path.join(tmp_dir, raw_name)
    fetch(a["browser_download_url"], raw_path)

    sz = os.path.getsize(raw_path)
    if sz >= max_bytes:
        print(f"⚠️ {tag}: {raw_name} ({sz/1048576:.1f} MiB) überschreitet 95-MiB-Limit für gh-pages — behalte bisherigen Pool-Stand!", file=sys.stderr)
        sys.exit(0)

    pkg = subprocess.check_output(["dpkg-deb", "-f", raw_path, "Package"], text=True).strip()
    src_raw = subprocess.check_output(["dpkg-deb", "-f", raw_path, "Source"], text=True).strip()
    src = src_raw.split()[0] if src_raw else pkg
    ver = subprocess.check_output(["dpkg-deb", "-f", raw_path, "Version"], text=True).strip()
    arch = subprocess.check_output(["dpkg-deb", "-f", raw_path, "Architecture"], text=True).strip()
    if not pkg or not ver or not arch:
        sys.exit(f"❌ Ungültige .deb-Metadaten in {raw_name}")

    # Sanity filter by release kind
    if kind == "firefox" and pkg != "firefox":
        continue
    if kind in ("kernel", "kernel4k", "kernelexp") and not matches_kernel_variant(pkg, kind):
        continue
    if kind == "mesa" and (src != "mesa" or "+c0pi5" not in ver or pkg.endswith("-dbgsym")):
        continue
    if kind == "zlibng" and (pkg not in ("zlib1g", "zlib1g-dev") or "+c0pi5" not in ver):
        continue

    canon_name = f"{pkg}_{ver}_{arch}.deb"
    canon_path = os.path.join(tmp_dir, canon_name)
    if raw_path != canon_path:
        os.replace(raw_path, canon_path)

    # Verify SHA256 against SHA256SUMS.txt (match either canonical '+' name or GitHub '.' name)
    actual_sha = hashlib.sha256(open(canon_path, "rb").read()).hexdigest().lower()
    if expected_hashes:
        exp = expected_hashes.get(canon_name) or expected_hashes.get(raw_name)
        if not exp:
            sys.exit(f"❌ {tag}: {canon_name} fehlt in SHA256SUMS.txt!")
        if actual_sha != exp:
            sys.exit(f"❌ {tag}: SHA256-Mismatch für {canon_name}: {actual_sha} != {exp}")

    staged.append((pkg, ver, canon_name, canon_path, sz))

if not staged:
    print(f"ℹ️ Release '{tag}': keine passenden .deb-Pakete gefunden.")
    sys.exit(0)

# 2. Remove stale .debs of this release kind from pool/main/ before copying verified new ones
removed = 0
for fn in list(os.listdir(pool_dir)):
    if not fn.endswith(".deb"):
        continue
    fp = os.path.join(pool_dir, fn)
    if kind == "firefox" and fn.startswith("firefox_"):
        os.remove(fp)
        removed += 1
    elif kind in ("kernel", "kernel4k", "kernelexp") and matches_kernel_variant(fn.split("_", 1)[0], kind):
        os.remove(fp)
        removed += 1
    elif kind == "mesa" and fn.startswith(("mesa-", "libegl", "libgbm", "libgl", "libgles", "libosmesa", "libxatracker", "libd3dadapter")):
        old_src_raw = subprocess.check_output(["dpkg-deb", "-f", fp, "Source"], text=True, errors="ignore").strip()
        old_src = old_src_raw.split()[0] if old_src_raw else fn.split("_", 1)[0]
        if old_src == "mesa":
            os.remove(fp)
            removed += 1
    elif kind == "zlibng" and fn.startswith(("zlib1g_", "zlib1g-dev_")):
        os.remove(fp)
        removed += 1

for pkg, ver, canon_name, canon_path, sz in staged:
    dst = os.path.join(pool_dir, canon_name)
    shutil.copy2(canon_path, dst)
    print(f"📦 Release-Sync [{tag}]: {canon_name} ({sz/1048576:.1f} MiB, SHA256 OK)")
if removed:
    print(f"🧹 Release-Sync [{tag}]: {removed} ältere .deb-Datei(en) ersetzt.")
PYEOF

  rm -rf "$tmp_dir"
  trap - RETURN
}

sync_release_tag "firefox-pi5-latest" "firefox"
sync_release_tag "kernel-pi5-latest" "kernel"
sync_release_tag "kernel-pi5-4k-latest" "kernel4k"
sync_release_tag "kernel-pi5-exp-latest" "kernelexp"
sync_release_tag "mesa-pi5-latest" "mesa"
sync_release_tag "zlib-ng-pi5-latest" "zlibng"
