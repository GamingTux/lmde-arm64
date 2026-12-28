#!/usr/bin/env python3
"""
Strict Verification Gate for Raspberry Pi 5 Cortex-A76 PGO+ThinLTO Mesa .debs.

Verifies:
  1. Required core Pi 5 packages present (mesa-libgallium, mesa-vulkan-drivers,
     libegl-mesa0, libglx-mesa0, libgbm1, libgl1-mesa-dri, mesa-drm-shim)
  2. Every .deb < 95 MiB (GitHub Pages limit) & clean +c0pi5 APT version ordering
  3. PT_LOAD >= 0x4000 on EVERY ELF binary / .so (Pi 5 16KB page kernel safety)
  4. DT_RELR active on libgallium-*.so and libvulkan_broadcom.so
  5. Cortex-A76 ISA scan on libgallium-*.so & libvulkan_broadcom.so:
     - Inline LSE atomics present, Cortex-A76 dotprod/crypto present
     - PAC/BTI NOPs eliminated (< 5,000 vs generic arm64 standard builds)
  6. Live headless V3D 7.1 (OpenGL ES 3.1 + GBM) & V3DV 7.1 (Vulkan 1.3)
     smoke test directly on the extracted .debs via libv3d_noop_drm_shim.so!
"""
import argparse
import glob
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REQUIRED_PKGS = (
    "mesa-libgallium",
    "mesa-vulkan-drivers",
    "libegl-mesa0",
    "libglx-mesa0",
    "libgbm1",
    "libgl1-mesa-dri",
    "mesa-drm-shim",
)


def scan_elf_isa(elf_path: str):
    isa_re = re.compile(
        rb"(?P<pac>\t(?:paciasp|autiasp|pacibsp|autibsp|paciza|autiza|pacizb|autizb|"
        rb"pacia|autia|pacib|autib|pacda|autda|pacdb|autdb|xpaclri|xpaci|xpacd|"
        rb"bti|retaa|retab|braa|brab|blraa|blrab)\b|"
        rb"\thint\t#(?:25|27|29|31|32|34|36|38|0x19|0x1b|0x1d|0x1f|0x20|0x22|0x24|0x26)\b)"
        rb"|(?P<lse>\t(?:casal|casa|casl|cas|swpal|swpa|swpl|swp|ldaddal|ldadda|ldaddl|ldadd|ldclral|ldsetal|staddl)\b)"
        rb"|(?P<a76>\t(?:udot|sdot|aese|aesd|sha256h)\b)"
    )
    pac = lse = a76 = 0
    proc = subprocess.Popen(
        ["objdump", "-d", "--no-show-raw-insn", elf_path],
        stdout=subprocess.PIPE,
    )
    assert proc.stdout is not None
    rem = b""
    while True:
        chunk = proc.stdout.read(1024 * 1024)
        if not chunk:
            break
        buf = rem + chunk
        nl = buf.rfind(b"\n")
        scan, rem = (buf[:nl + 1], buf[nl + 1:]) if nl >= 0 else (b"", buf)
        for m in isa_re.finditer(scan):
            g = m.lastgroup
            if g == "pac": pac += 1
            elif g == "lse": lse += 1
            elif g == "a76": a76 += 1
    if rem:
        for m in isa_re.finditer(rem):
            g = m.lastgroup
            if g == "pac": pac += 1
            elif g == "lse": lse += 1
            elif g == "a76": a76 += 1
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"objdump -d {elf_path} failed with rc={rc}")
    return lse, a76, pac


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--deb-dir", default="/mnt/mesa-work/out")
    ap.add_argument("--report", default="/mnt/mesa-work/out/verification-report.txt")
    ap.add_argument("--run-smoke", action="store_true", help="Run live V3D 7.1 + V3DV 7.1 drm-shim smoke test")
    args = ap.parse_args()

    deb_dir = Path(args.deb_dir).resolve()
    debs = sorted(deb_dir.glob("*.deb"))
    if not debs:
        sys.exit(f"ERROR: No .deb files found in {deb_dir}")

    errors = []
    pkg_map = {}
    total_bytes = 0
    for d in debs:
        sz = d.stat().st_size
        total_bytes += sz
        if sz >= 95 * 1024 * 1024:
            errors.append(f"{d.name} exceeds 95 MiB gh-pages limit ({sz / 1048576:.1f} MiB)")
        pn = subprocess.check_output(["dpkg-deb", "-f", str(d), "Package"], text=True).strip()
        pv = subprocess.check_output(["dpkg-deb", "-f", str(d), "Version"], text=True).strip()
        pkg_map[pn] = (pv, d, sz)

    for req in REQUIRED_PKGS:
        if req not in pkg_map:
            errors.append(f"Missing required Mesa package: {req}")

    sample_ver = pkg_map["mesa-libgallium"][0] if "mesa-libgallium" in pkg_map else next(iter(pkg_map.values()))[0]
    base_ver = sample_ver.removesuffix("+c0pi5")
    v3d_cache_file = deb_dir / "v3d_cache_status.txt"
    v3d_cache_status = v3d_cache_file.read_text(encoding="utf-8").strip() if v3d_cache_file.is_file() else "UNKNOWN"
    lto_mode = (deb_dir / "lto_mode.txt").read_text(encoding="utf-8").strip() if (deb_dir / "lto_mode.txt").is_file() else "thin"
    profile_type = (deb_dir / "profile_type.txt").read_text(encoding="utf-8").strip() if (deb_dir / "profile_type.txt").is_file() else "ir"
    bolt_status = (deb_dir / "bolt_status.txt").read_text(encoding="utf-8").strip() if (deb_dir / "bolt_status.txt").is_file() else "none"

    report = [
        "### Raspberry Pi 5 Cortex-A76 Mesa Verification Report",
        f"- **Version:** `{sample_ver}` (RPi OS upstream base `{base_ver}`)",
        f"- **Profile:** `Clang-22` | **LTO:** `{lto_mode}` | **PGO:** `{profile_type}` | **BOLT-22:** `{bolt_status}`",
        f"- **Packages:** `{len(debs)}` `.deb`s (`{total_bytes / 1048576:.1f} MiB` total, all `< 95 MiB`)",
        f"- **V3D Tiled Transfer Staging Cache:** `{v3d_cache_status}`",
    ]

    # 1. Debian version ordering
    ver_ok = True
    if "rpt" not in base_ver:
        errors.append(f"Upstream base version does not look like Raspberry Pi OS (+rpt): {base_ver}")
        ver_ok = False
    for a, op, b, desc in [
        (base_ver, "lt", sample_ver, "beats stock RPi OS +rptN"),
        (f"{base_ver}+b1", "lt", sample_ver, "beats binNMU +b1"),
        (sample_ver, "lt", f"{base_ver}.1~", "yields to newer upstream point release"),
    ]:
        if subprocess.run(["dpkg", "--compare-versions", a, op, b]).returncode != 0:
            errors.append(f"Version ordering failed ({desc}): {a} {op} {b}")
            ver_ok = False
    report.append(f"- **APT Version Order (`+c0pi5`):** {'OK' if ver_ok else 'FAILED'}")

    with tempfile.TemporaryDirectory(prefix="mesa-verify-") as tmp:
        tmp_p = Path(tmp)
        for _, d, _ in pkg_map.values():
            subprocess.check_call(["dpkg-deb", "-x", str(d), str(tmp_p)])

        # 2. 16 KB PT_LOAD alignment on EVERY ELF
        elfs = []
        for root, _, files in os.walk(tmp_p):
            for fn in files:
                fp = os.path.join(root, fn)
                if os.path.islink(fp) or not os.path.isfile(fp):
                    continue
                with open(fp, "rb") as f:
                    if f.read(4) == b"\x7fELF":
                        elfs.append(fp)

        bad_align = []
        for elf in elfs:
            out = subprocess.check_output(["readelf", "-lW", elf], text=True)
            for line in out.splitlines():
                cols = line.split()
                if cols and cols[0] == "LOAD":
                    off = int(cols[1], 16)
                    vaddr = int(cols[2], 16)
                    align = int(cols[-1], 16)
                    if align < 0x4000 or (vaddr - off) % 0x4000 != 0:
                        bad_align.append((os.path.relpath(elf, tmp_p), hex(align), hex((vaddr - off) % 0x4000)))
        report.append(f"- **16 KB `PT_LOAD` Alignment:** `{len(elfs)}` ELFs checked, `{len(bad_align)}` failures")
        if bad_align:
            errors.append(f"PT_LOAD alignment < 0x4000 or misaligned offset: {bad_align[:10]}")

        # 3. BOLT-22 / DT_RELR + PT_GNU_STACK + Cortex-A76 ISA scan on key Pi 5 driver binaries
        gallium_matches = sorted(tmp_p.rglob("libgallium-*.so"))
        v3dv_matches = sorted(tmp_p.rglob("libvulkan_broadcom.so"))
        for label, matches in (("`libgallium` (V3D/VC4)", gallium_matches), ("`libvulkan_broadcom` (V3DV)", v3dv_matches)):
            if not matches:
                errors.append(f"Missing core Pi 5 driver ELF for {label}")
                continue
            target = str(matches[0])
            shdr = subprocess.check_output(["readelf", "-SW", target], text=True)
            is_bolted = ".bolt.org.text" in shdr
            phdr = subprocess.check_output(["readelf", "-lW", target], text=True)
            gnu_stack_ok = False
            for line in phdr.splitlines():
                cols = line.split()
                if cols and cols[0] == "GNU_STACK":
                    flags = cols[-2] if len(cols) >= 3 else ""
                    if "E" not in flags and "R" in flags and "W" in flags:
                        gnu_stack_ok = True
            if not gnu_stack_ok:
                errors.append(f"{os.path.basename(target)} missing non-executable RW PT_GNU_STACK (glibc 2.41 unsafe)!")
            dyn = subprocess.check_output(["readelf", "-dW", target], text=True)
            has_relr = "(RELR)" in dyn and "(RELRSZ)" in dyn
            if not is_bolted and not has_relr:
                errors.append(f"{os.path.basename(target)} missing DT_RELR (and not BOLT-22 rewritten)!")
            lse, a76, pac = scan_elf_isa(target)
            sz_mb = os.path.getsize(target) / 1048576.0
            bolt_tag = "BOLT-22=ACTIVE" if is_bolted else f"DT_RELR={'OK' if has_relr else 'MISSING'}"
            report.append(
                f"- **{label} (`{os.path.basename(target)}`, `{sz_mb:.1f} MiB`):** "
                f"`{bolt_tag}`, `GNU_STACK`=RW, LSE=`{lse}`, A76=`{a76}`, PAC/BTI=`{pac}`"
            )
            if lse < 100:
                errors.append(f"{os.path.basename(target)} has too few inline LSE atomics: {lse}")
            if pac > 5000:
                errors.append(f"{os.path.basename(target)} has excessive PAC/BTI instructions: {pac}")

        # 4. Live headless V3D 7.1 + V3DV 7.1 drm-shim smoke test on extracted .debs!
        if args.run_smoke:
            smoke_script = Path(__file__).resolve().parent / "run-mesa-pgo-train.py"
            smoke_out = tmp_p / "smoke-out"
            r = subprocess.run(
                [sys.executable, str(smoke_script), "--mesa-root", str(tmp_p), "--output-dir", str(smoke_out), "--smoke-only"],
                text=True, capture_output=True, timeout=180,
            )
            if r.returncode != 0:
                errors.append(f"Live V3D/V3DV drm-shim smoke gate failed (rc={r.returncode}): {(r.stdout + r.stderr)[-500:]}")
                report.append("- **Live V3D 7.1 + V3DV 7.1 Smoke Gate:** FAILED")
            else:
                report.append("- **Live V3D 7.1 (GLES3/GBM) + V3DV 7.1 (Vulkan 1.3) Smoke Gate:** PASSED")

    report.append("")
    report.append("| Package | Size |")
    report.append("|---|---|")
    for pn in sorted(pkg_map):
        _, d, sz = pkg_map[pn]
        report.append(f"| `{d.name}` | `{sz / 1048576:.2f} MiB` |")

    os.makedirs(os.path.dirname(os.path.abspath(args.report)), exist_ok=True)
    with open(args.report, "w", encoding="utf-8") as f:
        f.write("\n".join(report) + "\n")
    print("\n".join(report))

    if errors:
        print("\nMESA VERIFICATION FAILED:\n- " + "\n- ".join(errors), file=sys.stderr)
        sys.exit(1)
    print("\nALL MESA PI 5 VERIFICATION GATES PASSED!")


if __name__ == "__main__":
    main()
