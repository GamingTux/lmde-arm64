#!/usr/bin/env python3
"""
LMDE 7 ARM64 — Bare-Metal Raspberry Pi 5 (Cortex-A76) Final Verification Gate
==============================================================================
Verifies pre-built autotuned LMDE .deb packages directly against official
Debian Trixie / Pi OS Stock .deb packages on REAL Cortex-A76 hardware!

- Zero local compiling on the Pi 5 (downloads & extracts .debs into /tmp only;
  never touches installed system packages).
- Uses interleaved A/B/A/B/... runs (5 repeats) to cancel thermal/boost drift.
- Evaluates strictly on the held-out `mode="test"` dataset from autotune-worker.py
  (strict Train != Test PGO validation!).
- Outputs PI5_VERIFICATION_REPORT.md + pi5-verified.json with clear
  CONFIRMED_PI5 (>= threshold), DEMOTE_STOCK_A76 (-0.5% .. threshold),
  and DROP_TO_STOCK (< -0.5%) verdicts for direct `--import-pi5-verify` ingestion.

Usage on Raspberry Pi 5 / CM5:
  python3 ./verify-pi5-bench.py --profiles ./package-profiles.conf --threshold 4.0
  python3 ./verify-pi5-bench.py --packages libzstd,sqlite3,bash,icu,ffmpeg
"""

import argparse
import datetime
import glob
import importlib.util
import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.parse


def load_worker_module(script_dir):
    aw_path = os.path.join(script_dir, "autotune-worker.py")
    if not os.path.isfile(aw_path):
        raise FileNotFoundError(f"autotune-worker.py not found next to verify-pi5-bench.py ({aw_path})")
    spec = importlib.util.spec_from_file_location("aw", aw_path)
    aw = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(aw)
    return aw


def detect_cpu_info():
    model = ""
    try:
        with open("/proc/device-tree/model", "rb") as f:
            model = f.read().replace(b"\x00", b"").decode("utf-8", errors="ignore").strip()
    except OSError:
        pass
    cpu = platform.machine()
    try:
        for line in open("/proc/cpuinfo", encoding="utf-8", errors="ignore"):
            if line.lower().startswith("cpu part"):
                part = line.split(":", 1)[1].strip().lower()
                if part == "0xd0b":
                    cpu = "ARM Cortex-A76 (0xd0b)"
                elif part == "0xd49":
                    cpu = "ARM Neoverse N2 (0xd49)"
                break
    except OSError:
        pass
    return model or "Unknown Board", cpu


def parse_keep_faster_profiles(profiles_file):
    pkgs = []
    cloud_map = {}
    with open(profiles_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) < 5:
                continue
            pkg, rec, wid = parts[0], parts[1], parts[2]
            if rec != "keep_faster":
                continue
            vs_stock = None
            for tok in parts[5:]:
                if tok.startswith("vs_stock="):
                    val = tok.split("=", 1)[1].rstrip("%")
                    try:
                        vs_stock = float(val)
                    except ValueError:
                        pass
            pkgs.append(pkg)
            cloud_map[pkg] = {"winner": wid, "cloud_vs_stock_pct": vs_stock}
    return pkgs, cloud_map


def build_dumpavail_source_map():
    """Map source package -> (upstream_base_ver, sorted binary packages) without needing deb-src."""
    src_bins = {}
    src_vers = {}
    try:
        out = subprocess.check_output(["apt-cache", "dumpavail"], text=True, errors="ignore", timeout=30)
    except Exception:
        return {}, {}
    for stanza in out.split("\n\n"):
        pkg = src = ver = arch = ""
        for line in stanza.splitlines():
            if line.startswith("Package: "):
                pkg = line[9:].strip()
            elif line.startswith("Source: "):
                src = line[8:].strip().split()[0]
            elif line.startswith("Version: "):
                ver = line[9:].strip()
            elif line.startswith("Architecture: "):
                arch = line[14:].strip()
        if not pkg or arch not in ("arm64", "all"):
            continue
        s = src or pkg
        src_bins.setdefault(s, set()).add(pkg)
        if ver and not any(t in ver for t in ("+pi5", "+0pi5", "+c0pi5")) and ("~bpo" not in ver or "rpt" in ver):
            # Strip +bN binNMU suffix and pick highest version via dpkg --compare-versions (fast-path skip when equal!)
            base_ver = re.sub(r"\+b[0-9]+$", "", ver)
            if s not in src_vers or (base_ver != src_vers[s] and subprocess.run(["dpkg", "--compare-versions", base_ver, "gt", src_vers[s]]).returncode == 0):
                src_vers[s] = base_ver
        elif ver and s not in src_vers:
            # Fallback if only our +c0pi5/+pi5 stanza exists in dumpavail
            src_vers[s] = re.sub(r"(\+c0pi5|\+0pi5|\+pi5|\+b[0-9]+).*$", "", ver)
    return {k: sorted(v) for k, v in src_bins.items()}, src_vers


def find_local_repo_debs(local_repo, binary_pkgs, work_dir):
    pool_dir = os.path.join(local_repo, "pool", "main")
    if not os.path.isdir(pool_dir):
        return None, 0.0, ""
    debs = []
    for bp in binary_pkgs:
        if any(bp.endswith(suf) for suf in ("-dev", "-doc", "-docs", "-dbg", "-dbgsym", "-examples", "-udeb", "-common", "-data", "-l10n", "-nopie")):
            continue
        matches = sorted(glob.glob(os.path.join(pool_dir, f"{bp}_*.deb")))
        if matches:
            debs.append(matches[-1])
    if not debs:
        return None, 0.0, ""
    dest = os.path.join(work_dir, "local_lmde_root")
    raw_ver = os.path.basename(debs[0]).split("_")[1] if "_" in os.path.basename(debs[0]) else "local"
    return dest, debs, urllib.parse.unquote(raw_ver)


def interleaved_ab_bench(aw, pkg, stock_root, lmde_root, work_dir, repeats=5):
    """Run interleaved Stock / LMDE test-split benchmarks to cancel thermal/frequency drift."""
    # Warmup once each
    sup_s, ok_s, _, det_s = aw.run_custom_benchmark(pkg, stock_root, work_dir, repeats=1, mode="test")
    if not sup_s:
        return False, False, None, None, "no-custom-bench"
    if not ok_s:
        return True, False, None, None, f"stock-failed: {det_s}"
    _, ok_l, _, det_l = aw.run_custom_benchmark(pkg, lmde_root, work_dir, repeats=1, mode="test")
    if not ok_l:
        return True, False, None, None, f"lmde-failed: {det_l}"

    stock_times = []
    lmde_times = []
    for r in range(repeats):
        order = ("stock", "lmde") if (r % 2 == 0) else ("lmde", "stock")
        for tag in order:
            root = stock_root if tag == "stock" else lmde_root
            _, ok, med, det = aw.run_custom_benchmark(pkg, root, work_dir, repeats=1, mode="test")
            if not ok or med is None:
                return True, False, None, None, f"{tag}-failed(rep={r}): {det}"
            if tag == "stock":
                stock_times.append(med)
            else:
                lmde_times.append(med)

    s_med = round(statistics.median(stock_times), 4)
    l_med = round(statistics.median(lmde_times), 4)
    detail = f"stock={[round(x,3) for x in stock_times]} lmde={[round(x,3) for x in lmde_times]}"
    return True, True, s_med, l_med, detail


def main():
    parser = argparse.ArgumentParser(description="Bare-Metal Raspberry Pi 5 (Cortex-A76) Autotune Verifier")
    parser.add_argument("--profiles", default="package-profiles.conf", help="Path to autotune package-profiles.conf")
    parser.add_argument("--packages", default="", help="Optional comma-separated package override")
    parser.add_argument("--local-repo", default="", help="Optional local ./repo dir instead of APT gamingtux.github.io")
    parser.add_argument("--repeats", type=int, default=5, help="Interleaved A/B repeats per package (default: 5)")
    parser.add_argument("--threshold", type=float, default=4.0, help="Min real Pi 5 speedup %% to confirm (default: 4.0)")
    parser.add_argument("--out-json", default="pi5-verified.json")
    parser.add_argument("--out-md", default="PI5_VERIFICATION_REPORT.md")
    args = parser.parse_args()

    script_dir = os.path.dirname(os.path.abspath(__file__))
    aw = load_worker_module(script_dir)
    board, cpu = detect_cpu_info()
    print(f"🍓 Pi 5 Verifier | Hardware: {board} | CPU: {cpu} | Repeats: {args.repeats}x | Threshold: +{args.threshold}%")

    cloud_map = {}
    if args.packages:
        pkgs = [p.strip() for p in args.packages.split(",") if p.strip()]
    elif os.path.isfile(args.profiles):
        pkgs, cloud_map = parse_keep_faster_profiles(args.profiles)
    else:
        print(f"❌ Provide --packages or a valid --profiles file ({args.profiles} not found).")
        return 2

    if not pkgs:
        print("ℹ️ No packages to verify.")
        return 0

    dump_bins, dump_vers = build_dumpavail_source_map()
    work_root = tempfile.mkdtemp(prefix="lmde-pi5-verify-")
    results = {}
    try:
        for idx, pkg in enumerate(pkgs, 1):
            print(f"\n[{idx}/{len(pkgs)}] 🔎 Verifying {pkg} on {cpu}...")
            work_dir = os.path.join(work_root, pkg)
            os.makedirs(work_dir, exist_ok=True)

            if pkg in aw.SECURITY_STOCK_BLACKLIST:
                results[pkg] = {"verdict": "STOCK_SECURITY_POLICY", "pi5_speedup_pct": None}
                print(f"  🔒 {pkg}: security policy -> Debian Stock")
                continue

            src_name, up_ver, is_mint, bin_pkgs = aw.get_source_info(pkg)
            if not bin_pkgs and pkg in dump_bins:
                bin_pkgs = dump_bins[pkg]
                up_ver = dump_vers.get(pkg, "")
                is_mint = pkg in aw.MINT_MANDATORY
            if is_mint:
                results[pkg] = {"verdict": "MANDATORY_MINT", "pi5_speedup_pct": None}
                print(f"  🌿 {pkg}: mandatory Mint ARM64 package")
                continue
            if not bin_pkgs:
                results[pkg] = {"verdict": "SKIP_NO_BINS", "pi5_speedup_pct": None}
                print(f"  ⚠️ {pkg}: could not resolve binary packages via apt-cache showsrc")
                continue

            stock_root, stock_kb = aw.download_stock_binaries(bin_pkgs, work_dir, target_ver=up_ver)
            if args.local_repo:
                lmde_root, debs, lmde_ver = find_local_repo_debs(args.local_repo, bin_pkgs, work_dir)
                lmde_kb = 0.0
                if lmde_root and debs:
                    aw.extract_debs(debs, lmde_root)
                    lmde_kb = aw.measure_elf_text_kb(lmde_root)
                else:
                    lmde_root = None
            else:
                lmde_root, lmde_kb, lmde_ver = aw.download_current_lmde_binaries(bin_pkgs, work_dir)

            if not stock_root or not lmde_root:
                results[pkg] = {"verdict": "SKIP_MISSING_DEB", "pi5_speedup_pct": None}
                print(f"  ⚠️ {pkg}: missing stock ({bool(stock_root)}) or lmde ({bool(lmde_root)}) .debs")
                shutil.rmtree(work_dir, ignore_errors=True)
                continue

            sup, ok, s_med, l_med, det = interleaved_ab_bench(aw, pkg, stock_root, lmde_root, work_dir, repeats=args.repeats)
            if not sup:
                results[pkg] = {
                    "verdict": "NO_CUSTOM_BENCH",
                    "stock_text_kb": stock_kb,
                    "lmde_text_kb": lmde_kb,
                    "lmde_ver": lmde_ver,
                    "cloud_vs_stock_pct": (cloud_map.get(pkg) or {}).get("cloud_vs_stock_pct"),
                    "pi5_speedup_pct": None,
                }
                print(f"  ℹ️ {pkg}: no standalone custom benchmark (testsuite-only package)")
            elif not ok:
                results[pkg] = {"verdict": "BENCH_FAILED", "detail": det, "pi5_speedup_pct": None}
                print(f"  ❌ {pkg}: benchmark failed ({det})")
            else:
                sp = round(((s_med - l_med) / s_med) * 100.0, 2) if s_med > 0 else 0.0
                if sp >= args.threshold:
                    verdict = "CONFIRMED_PI5"
                elif sp >= -0.5:
                    verdict = "DEMOTE_STOCK_A76"
                else:
                    verdict = "DROP_TO_STOCK"
                c_sp = (cloud_map.get(pkg) or {}).get("cloud_vs_stock_pct")
                results[pkg] = {
                    "verdict": verdict,
                    "upstream_ver": up_ver,
                    "lmde_ver": lmde_ver,
                    "winner": (cloud_map.get(pkg) or {}).get("winner", ""),
                    "stock_s": s_med,
                    "lmde_s": l_med,
                    "pi5_speedup_pct": sp,
                    "cloud_vs_stock_pct": c_sp,
                    "stock_text_kb": stock_kb,
                    "lmde_text_kb": lmde_kb,
                    "detail": det,
                }
                icon = "✅" if verdict == "CONFIRMED_PI5" else ("🧱" if verdict == "DEMOTE_STOCK_A76" else "🧹")
                c_txt = f" (Cloud war {c_sp:+.1f}%)" if isinstance(c_sp, (int, float)) else ""
                print(f"  {icon} {pkg}: Pi 5 = {sp:+.2f}%{c_txt} | Stock={s_med}s vs LMDE={l_med}s -> {verdict}")

            shutil.rmtree(work_dir, ignore_errors=True)
    finally:
        shutil.rmtree(work_root, ignore_errors=True)

    payload = {
        "updated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "board": board,
        "cpu": cpu,
        "repeats": args.repeats,
        "threshold_pct": args.threshold,
        "packages": results,
    }
    with open(args.out_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, sort_keys=True)

    confirmed = sorted(
        [(v["pi5_speedup_pct"], k, v) for k, v in results.items() if v.get("verdict") == "CONFIRMED_PI5"],
        reverse=True,
    )
    demoted = sorted(
        [(v["pi5_speedup_pct"], k, v) for k, v in results.items() if v.get("verdict") == "DEMOTE_STOCK_A76"],
        reverse=True,
    )
    dropped = sorted(
        [(v["pi5_speedup_pct"], k, v) for k, v in results.items() if v.get("verdict") == "DROP_TO_STOCK"],
        reverse=True,
    )
    unbench = [k for k, v in results.items() if v.get("verdict") == "NO_CUSTOM_BENCH"]

    md = [
        "# LMDE 7 ARM64 — Bare-Metal Raspberry Pi 5 Verification Report",
        "",
        f"- **Date:** {payload['updated_utc']}",
        f"- **Hardware:** `{board}` · `{cpu}`",
        f"- **Protocol:** {args.repeats}× interleaved A/B (`mode=test`, strict PGO Train ≠ Test) · Gate: **≥ +{args.threshold}%**",
        f"- **Confirmed on Real Pi 5:** {len(confirmed)} · **Demote to `stock_a76`:** {len(demoted)} · **Drop to Stock:** {len(dropped)} · **Testsuite-only:** {len(unbench)}",
        "",
        "## ✅ Confirmed Real Cortex-A76 Winners",
        "",
        "| Package | Profile | Real Pi 5 | Cloud Est. | Stock (s) | LMDE (s) |",
        "| :--- | :--- | :---: | :---: | :---: | :---: |",
    ]
    for sp, k, v in confirmed:
        cs = f"{v['cloud_vs_stock_pct']:+.1f}%" if isinstance(v.get("cloud_vs_stock_pct"), (int, float)) else "-"
        md.append(f"| `{k}` | `{v.get('winner', '-')}` | **{sp:+.1f}%** | {cs} | {v['stock_s']} | {v['lmde_s']} |")
    if demoted:
        md += ["", "## 🧱 Demote to Zero-Risk `stock_a76` (-0.5% .. Gate)", "", "| Package | Profile | Real Pi 5 | Cloud Est. | Stock (s) | LMDE (s) |", "| :--- | :--- | :---: | :---: | :---: | :---: |"]
        for sp, k, v in demoted:
            cs = f"{v['cloud_vs_stock_pct']:+.1f}%" if isinstance(v.get("cloud_vs_stock_pct"), (int, float)) else "-"
            md.append(f"| `{k}` | `{v.get('winner', '-')}` | {sp:+.1f}% | {cs} | {v['stock_s']} | {v['lmde_s']} |")
    md += ["", "## 🧹 Drop to Debian Stock (Regression < -0.5%)", "", "| Package | Real Pi 5 | Cloud Est. | Stock (s) | LMDE (s) |", "| :--- | :---: | :---: | :---: | :---: |"]
    for sp, k, v in dropped:
        cs = f"{v['cloud_vs_stock_pct']:+.1f}%" if isinstance(v.get("cloud_vs_stock_pct"), (int, float)) else "-"
        md.append(f"| `{k}` | {sp:+.1f}% | {cs} | {v['stock_s']} | {v['lmde_s']} |")
    md.append("")
    with open(args.out_md, "w", encoding="utf-8") as f:
        f.write("\n".join(md))

    print(f"\n🏁 Verification complete! Confirmed: {len(confirmed)} | Demote stock_a76: {len(demoted)} | Dropped: {len(dropped)} | Report: {args.out_md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
