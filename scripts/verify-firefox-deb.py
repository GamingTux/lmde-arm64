#!/usr/bin/env python3
"""
Strict Verification Gate for Pi 5 Cortex-A76 PGO+ThinLTO Firefox .deb.
Verifies:
  1. Debian version ordering & stock firefox-l10n-* compatibility (+c0pi5)
  2. Recommends metadata (libwidevinecdm0, rpi-firefox-mods)
  3. PT_LOAD >= 0x4000 on EVERY ELF file (Pi 5 16KB page kernel safety)
  4. DT_RELR present on libxul.so
  5. Cortex-A76 LSE atomics & dotprod/crypto present, and PAC/BTI eliminated (< 10k vs stock ~511k)
  6. Pure-Python omni.ja parser (works cleanly on Mozilla optimizejars.py jarlog layout!):
     - about:buildconfig MUST contain --enable-profile-use AND --enable-lto
     - usr/lib/firefox/omni.ja -> modules/addons/GMPProvider.sys.mjs contains /opt/WidevineCdm/gmp-widevinecdm/latest
     - usr/lib/firefox/browser/omni.ja -> defaults/preferences/firefox.js enables media.gmp-widevinecdm.visible & .enabled
"""
import argparse
import glob
import os
import re
import struct
import subprocess
import sys
import tempfile
import zlib


def read_omnijar_member(jar_path: str, target_member: str) -> bytes | None:
    """
    Read a member from either a standard ZIP or a Mozilla optimizejars.py omni.ja
    (where Central Directory sits at offset 4 before local file headers, which breaks Python zipfile!).
    """
    data = open(jar_path, "rb").read()
    eocd_pos = data.rfind(b"PK\x05\x06")
    if eocd_pos < 0 or eocd_pos + 22 > len(data):
        return None
    _, _, _, _, _, cd_size, cd_off, _ = struct.unpack("<4sHHHHIIH", data[eocd_pos:eocd_pos + 22])
    pos = cd_off
    end = cd_off + cd_size
    while pos + 46 <= end and pos + 46 <= len(data):
        if data[pos:pos + 4] != b"PK\x01\x02":
            break
        comp_method, _, _, _, comp_size, _, name_len, extra_len, comment_len, _, _, _, lfh_off = struct.unpack(
            "<HHHIIIHHHHHII", data[pos + 10:pos + 46]
        )
        name = data[pos + 46:pos + 46 + name_len].decode("utf-8", errors="replace")
        pos += 46 + name_len + extra_len + comment_len
        if name == target_member:
            if data[lfh_off:lfh_off + 4] != b"PK\x03\x04":
                return None
            lfh_nlen, lfh_elen = struct.unpack("<HH", data[lfh_off + 26:lfh_off + 30])
            payload_start = lfh_off + 30 + lfh_nlen + lfh_elen
            raw = data[payload_start:payload_start + comp_size]
            if comp_method == 0:
                return raw
            if comp_method == 8:
                return zlib.decompress(raw, -15)
            return None
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--deb-glob", default="/mnt/ff-work/out/firefox_*+c0pi5_arm64.deb")
    ap.add_argument("--report", default="/mnt/ff-work/out/verification-report.txt")
    args = ap.parse_args()

    matches = sorted(glob.glob(args.deb_glob))
    if not matches:
        sys.exit(f"ERROR: No .deb matched {args.deb_glob}")
    deb = matches[-1]
    ver = subprocess.check_output(["dpkg-deb", "-f", deb, "Version"], text=True).strip()
    recs = subprocess.check_output(["dpkg-deb", "-f", deb, "Recommends"], text=True).strip()
    base_ver = ver.removesuffix("+c0pi5")

    report = [
        "### Raspberry Pi 5 Cortex-A76 Firefox Verification Report",
        f"- **Package:** `{os.path.basename(deb)}` ({os.path.getsize(deb) / 1048576:.1f} MiB)",
        f"- **Version:** `{ver}` (upstream base `{base_ver}`)",
    ]
    errors = []

    # 1. Debian version ordering & stock firefox-l10n-* compatibility
    ver_ok = True
    for a, op, b, desc in [
        (base_ver, "lt", ver, "beats stock +rptN"),
        (f"{base_ver}+b1", "lt", ver, "beats Debian binNMU +b1"),
        (ver, "lt", f"{base_ver}.1~", "compatible with stock firefox-l10n-* (<< base.1~)"),
        (ver, "lt", f"{base_ver}+deb13u1", "yields to +deb13u1 security updates"),
    ]:
        if subprocess.run(["dpkg", "--compare-versions", a, op, b]).returncode != 0:
            errors.append(f"Version check failed ({desc}): {a} {op} {b}")
            ver_ok = False
    report.append(f"- **APT Version Order & `firefox-l10n-*` Compat:** {'OK' if ver_ok else 'FAILED'}")

    # 2. Control metadata (Widevine + rpi-firefox-mods Recommends)
    for dep in ("libwidevinecdm0", "rpi-firefox-mods"):
        if dep not in recs:
            errors.append(f"Missing Recommends: {dep} (got: {recs})")

    with tempfile.TemporaryDirectory(prefix="ff-verify-") as tmp:
        subprocess.check_call(["dpkg-deb", "-x", deb, tmp])

        # 3. PT_LOAD >= 0x4000 on EVERY ELF binary / .so
        elfs = []
        for root, _, files in os.walk(tmp):
            for fn in files:
                p = os.path.join(root, fn)
                if os.path.islink(p) or not os.path.isfile(p):
                    continue
                with open(p, "rb") as f:
                    if f.read(4) == b"\x7fELF":
                        elfs.append(p)
        bad_align = []
        for elf in elfs:
            out = subprocess.check_output(["readelf", "-lW", elf], text=True)
            for line in out.splitlines():
                cols = line.split()
                if cols and cols[0] == "LOAD":
                    align = int(cols[-1], 16)
                    if align < 0x4000:
                        bad_align.append((os.path.relpath(elf, tmp), hex(align)))
        report.append(f"- **16 KB `PT_LOAD` Alignment:** `{len(elfs)}` ELFs checked, `{len(bad_align)}` failures")
        if bad_align:
            errors.append(f"PT_LOAD alignment < 0x4000: {bad_align[:10]}")

        libxul = os.path.join(tmp, "usr/lib/firefox/libxul.so")
        if not os.path.isfile(libxul):
            errors.append("usr/lib/firefox/libxul.so missing!")
        else:
            # 4. Inspect libxul.so sections (detect BOLT-22 vs SMF Hot/Cold layout) & PT_GNU_STACK (glibc 2.41 guard)
            shdr = subprocess.check_output(["readelf", "-SW", libxul], text=True)
            text_secs = []
            sec_sizes = {}
            for line in shdr.splitlines():
                m_sec = re.search(r"\[\s*\d+\]\s+((?:\.bolt\.org)?\.text\S*)\s+PROGBITS\s+[0-9a-f]+\s+[0-9a-f]+\s+([0-9a-f]+)", line)
                if m_sec:
                    sname = m_sec.group(1)
                    ssz = int(m_sec.group(2), 16)
                    text_secs.append(sname)
                    sec_sizes[sname] = ssz
            if not text_secs:
                text_secs = [".text"]
            is_bolted = ".bolt.org.text" in sec_sizes

            # Verify PT_GNU_STACK is RW (non-executable) on libxul.so (critical for glibc 2.41 dlopen!)
            xul_phdr = subprocess.check_output(["readelf", "-lW", libxul], text=True)
            gnu_stack_ok = False
            for line in xul_phdr.splitlines():
                cols = line.split()
                if cols and cols[0] == "GNU_STACK":
                    flags = cols[-2] if len(cols) >= 3 else ""
                    if "E" not in flags and "R" in flags and "W" in flags:
                        gnu_stack_ok = True
            report.append(f"- **`libxul.so` `PT_GNU_STACK` (`glibc 2.41` safe):** {'OK (RW)' if gnu_stack_ok else 'FAILED'}")
            if not gnu_stack_ok:
                errors.append("libxul.so missing non-executable RW PT_GNU_STACK (would fail dlopen on glibc 2.41)!")

            # RELR (DT_RELR): required on non-BOLT builds; optional/skipped when BOLT-22 rewrote libxul.so
            dyn = subprocess.check_output(["readelf", "-dW", libxul], text=True)
            has_relr = "(RELR)" in dyn and "(RELRSZ)" in dyn
            report.append(f"- **`libxul.so` LLVM BOLT-22:** {'ACTIVE (.bolt.org.text present!)' if is_bolted else 'NO (SMF+Ext-TSP layout)'}")
            if has_relr:
                relr_status = "OK"
            elif is_bolted:
                relr_status = "SKIPPED (BOLT-22 active)"
            else:
                relr_status = "MISSING"
                errors.append("libxul.so missing DT_RELR (-Wl,-z,pack-relative-relocs)")
            report.append(f"- **`libxul.so` `DT_RELR`:** {relr_status} ({os.path.getsize(libxul) / 1048576:.1f} MiB)")

            # 5. Fast chunked single-regex bytes disassembly scan across ALL (.bolt.org).text* sections

            isa_re = re.compile(
                rb"(?P<pac>\t(?:paciasp|autiasp|pacibsp|autibsp|paciza|autiza|pacizb|autizb|"
                rb"pacia|autia|pacib|autib|pacda|autda|pacdb|autdb|xpaclri|xpaci|xpacd|"
                rb"bti|retaa|retab|braa|brab|blraa|blrab)\b|"
                rb"\thint\t#(?:25|27|29|31|32|34|36|38|0x19|0x1b|0x1d|0x1f|0x20|0x22|0x24|0x26)\b)"
                rb"|(?P<lse>\t(?:casal|casa|casl|cas|swpal|swpa|swpl|swp|ldaddal|ldadda|ldaddl|ldadd|ldclral|ldsetal|staddl)\b)"
                rb"|(?P<a76>\t(?:udot|sdot|aese|aesd|sha256h)\b)"
            )
            pac_hits = lse_hits = a76_hits = 0
            objdump_cmd = ["objdump", "-d", "--no-show-raw-insn"]
            for sname in text_secs:
                objdump_cmd.extend(["-j", sname])
            objdump_cmd.append(libxul)
            proc = subprocess.Popen(
                objdump_cmd,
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
                if nl >= 0:
                    scan, rem = buf[:nl + 1], buf[nl + 1:]
                else:
                    scan, rem = b"", buf
                for m in isa_re.finditer(scan):
                    g = m.lastgroup
                    if g == "pac":
                        pac_hits += 1
                    elif g == "lse":
                        lse_hits += 1
                    elif g == "a76":
                        a76_hits += 1
            if rem:
                for m in isa_re.finditer(rem):
                    g = m.lastgroup
                    if g == "pac": pac_hits += 1
                    elif g == "lse": lse_hits += 1
                    elif g == "a76": a76_hits += 1
            rc = proc.wait()
            if rc != 0:
                errors.append(f"objdump -d libxul.so failed with rc={rc}")
            sec_summary = ", ".join(f"`{s}`={sec_sizes[s]/1048576:.1f} MiB" for s in text_secs if s in sec_sizes)
            if sec_summary:
                report.append(f"- **`libxul.so` Text Layout (Hot/Cold Split):** {sec_summary}")
            report.append(
                f"- **`libxul.so` ISA Scan:** LSE atomics=`{lse_hits}`, A76 dotprod/crypto=`{a76_hits}`, "
                f"PAC/BTI=`{pac_hits}` *(stock RPi OS had 27 LSE & ~511k PAC/BTI)*"
            )
            # Prebuilt Debian libgcc.a (1,074 stubs) + hand-written asm may emit a small residual;
            # 10,000 is <2% of stock's 510,700 while still catching any -mbranch-protection=standard leak!
            if pac_hits > 10000:
                errors.append(f"Excessive PAC/BTI instructions in libxul.so: {pac_hits} (> 10000)")
            if lse_hits < 500:
                errors.append(f"Too few inline LSE atomics in libxul.so: {lse_hits} (< 500)")
            if a76_hits < 10:
                errors.append(f"Too few Cortex-A76 dotprod/crypto instructions in libxul.so: {a76_hits} (< 10)")

        # 6. Pure-Python omni.ja verification (buildconfig PGO/LTO + both RPi Widevine patches!)
        root_omni = os.path.join(tmp, "usr/lib/firefox/omni.ja")
        browser_omni = os.path.join(tmp, "usr/lib/firefox/browser/omni.ja")

        bc_raw = read_omnijar_member(root_omni, "chrome/toolkit/content/global/buildconfig.html") if os.path.isfile(root_omni) else None
        if not bc_raw:
            errors.append("Failed to read chrome/toolkit/content/global/buildconfig.html from usr/lib/firefox/omni.ja!")
            report.append("- **`about:buildconfig`:** UNREADABLE")
        else:
            bc_txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", bc_raw.decode("utf-8", errors="ignore")))
            has_pgo = "--enable-profile-use" in bc_txt
            has_lto = "--enable-lto" in bc_txt
            has_o3 = "-O3" in bc_txt
            report.append(f"- **`about:buildconfig`:** PGO=`{has_pgo}`, LTO=`{has_lto}`, `-O3`=`{has_o3}`")
            if not has_pgo:
                errors.append("about:buildconfig missing --enable-profile-use!")
            if not has_lto:
                errors.append("about:buildconfig missing --enable-lto!")

        gmp_raw = read_omnijar_member(root_omni, "modules/addons/GMPProvider.sys.mjs") if os.path.isfile(root_omni) else None
        wv_sys_found = bool(gmp_raw and b"/opt/WidevineCdm/gmp-widevinecdm/latest" in gmp_raw)

        ffjs_raw = read_omnijar_member(browser_omni, "defaults/preferences/firefox.js") if os.path.isfile(browser_omni) else None
        wv_eme_found = bool(
            ffjs_raw
            and b'pref("media.gmp-widevinecdm.visible", true)' in ffjs_raw
            and b'pref("media.gmp-widevinecdm.enabled", true)' in ffjs_raw
        )

        report.append(
            f"- **Raspberry Pi Widevine DRM Patches:** `/opt/WidevineCdm`=`{'OK' if wv_sys_found else 'MISSING'}`, "
            f"EME prefs=`{'OK' if wv_eme_found else 'MISSING'}`"
        )
        if not wv_sys_found:
            errors.append("RPi Patch 0002 missing: /opt/WidevineCdm/gmp-widevinecdm/latest not found in modules/addons/GMPProvider.sys.mjs")
        if not wv_eme_found:
            errors.append("RPi Patch 0001 missing: media.gmp-widevinecdm prefs not enabled in browser/omni.ja defaults/preferences/firefox.js")

    os.makedirs(os.path.dirname(os.path.abspath(args.report)), exist_ok=True)
    with open(args.report, "w", encoding="utf-8") as f:
        f.write("\n".join(report) + "\n")
    print("\n".join(report))

    if errors:
        print("\nVERIFICATION FAILED:\n- " + "\n- ".join(errors), file=sys.stderr)
        sys.exit(1)
    print("\nALL FIREFOX PI 5 VERIFICATION GATES PASSED!")


if __name__ == "__main__":
    main()
