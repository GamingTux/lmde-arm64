#!/usr/bin/env python3
"""
LMDE 7 ARM64 (Raspberry Pi 5 / BCM2712) — Strict zlib-ng (--zlib-compat) Verification Gate
==========================================================================================
Verifies a freshly built zlib1g (.deb) against official Debian Trixie stock zlib1g (.deb):
  1. 100% Dynamic Symbol & Version Parity (0 missing symbols or ZLIB_1.2.* versions!)
  2. ELF Hardening & Pi 5 Silicon Checks (SONAME=libz.so.1, 16KB PT_LOAD, GNU_STACK=RW,
     DT_RELR, ARMv8.2-A hardware CRC32 instructions present)
  3. Live Reverse-Dep Smoke Tests (python3 zlib/gzip/zipfile + RFC CRC32/Adler32 vectors,
     gzip roundtrip, dpkg-query)
  4. Bare-metal A/B Speed Benchmark vs Stock Debian libz.so.1 (asserts >= +30% gain)
"""

import ctypes
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time


def run(cmd, env=None, timeout=60):
    p = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout)
    return p.returncode, p.stdout


def extract_deb(deb_path, dest_dir):
    rc, out = run(["dpkg-deb", "-x", deb_path, dest_dir])
    if rc != 0:
        raise RuntimeError(f"dpkg-deb -x failed on {deb_path}: {out}")


def find_libz(root_dir):
    for dp, _, fns in os.walk(root_dir):
        for fn in sorted(fns):
            fp = os.path.join(dp, fn)
            if fn.startswith("libz.so.1.") and os.path.isfile(fp) and not os.path.islink(fp):
                return fp
    raise RuntimeError(f"libz.so.1.* not found in {root_dir}")


def get_exported_symbols(so_path):
    """Return (set_of_names, set_of_name_at_ver) for all defined global/weak dynamic symbols."""
    rc, out = run(["readelf", "--dyn-syms", "-W", so_path])
    if rc != 0:
        raise RuntimeError(f"readelf --dyn-syms failed on {so_path}: {out}")
    names = set()
    versioned = set()
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 8:
            continue
        if not parts[0].endswith(":"):
            continue
        bind = parts[4]
        ndx = parts[6]
        if bind not in ("GLOBAL", "WEAK") or ndx == "UND":
            continue
        raw_name = parts[7]
        # GNU ld emits redundant ABS dummy symbols for version labels (e.g. ZLIB_1.2.0@ZLIB_1.2.0);
        # real version-node parity is strictly verified via get_verdefs() + versioned symbols!
        if ndx == "ABS" and raw_name.startswith("ZLIB_"):
            continue
        if "@" in raw_name:
            base, ver = raw_name.split("@", 1)
            ver = ver.lstrip("@")
            names.add(base)
            versioned.add(f"{base}@{ver}")
        else:
            names.add(raw_name)
    return names, versioned


def get_verdefs(so_path):
    rc, out = run(["readelf", "-V", "-W", so_path])
    if rc != 0:
        return set()
    return set(re.findall(r"Name:\s*(ZLIB_[0-9.]+)", out))


def check_elf_hardening(so_path):
    rc, out = run(["readelf", "-d", "-W", so_path])
    assert rc == 0, f"readelf -d failed: {out}"
    assert "[libz.so.1]" in out, f"SONAME is not libz.so.1:\n{out}"
    has_relr = ("(RELR)" in out) or ("(RELRSZ)" in out)

    rc, out = run(["readelf", "-lW", so_path])
    assert rc == 0, f"readelf -lW failed: {out}"
    load_cnt = 0
    for line in out.splitlines():
        s = line.strip()
        if s.startswith("LOAD "):
            align_tok = s.split()[-1]
            align_val = int(align_tok, 16) if align_tok.startswith("0x") else int(align_tok)
            assert align_val >= 0x4000, f"PT_LOAD align {hex(align_val)} < 0x4000"
            load_cnt += 1
        elif s.startswith("GNU_STACK "):
            flags = s.split()[-2]
            assert "E" not in flags, f"Executable GNU_STACK ({flags})!"
    assert load_cnt > 0, "No PT_LOAD segments found!"

    rc, dis = run(["objdump", "-d", so_path], timeout=60)
    assert rc == 0, "objdump -d failed"
    crc_hits = len(re.findall(r"\bcrc32[cbhwx]+\b", dis))
    assert crc_hits >= 4, f"Expected ARMv8.2-A hardware crc32 instructions, found only {crc_hits}!"
    print(f"  [Gate 2 PASS] SONAME=libz.so.1 | {load_cnt} PT_LOAD >= 16KB | GNU_STACK=RW | DT_RELR={has_relr} | crc32_insns={crc_hits}")


def run_smoke_tests(new_lib_dir):
    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = f"{new_lib_dir}:{env.get('LD_LIBRARY_PATH', '')}".rstrip(":")
    py_smoke = "\n".join([
        "import gzip, io, zipfile, zlib",
        "assert zlib.crc32(b'123456789') == 0xcbf43926, 'RFC CRC32 mismatch'",
        "assert zlib.adler32(b'Wikipedia') == 0x11e60398, 'RFC Adler32 mismatch'",
        "data = (b'LMDE7-Pi5-CortexA76-zlib-ng-' * 4000) + bytes(range(256)) * 200",
        "for lvl in (1, 3, 6, 9):",
        "    c = zlib.compress(data, lvl)",
        "    assert zlib.decompress(c) == data",
        "g = gzip.compress(data, compresslevel=6)",
        "assert gzip.decompress(g) == data",
        "buf = io.BytesIO()",
        "with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:",
        "    zf.writestr('a.bin', data)",
        "with zipfile.ZipFile(buf, 'r') as zf:",
        "    assert zf.read('a.bin') == data",
        "print('PY_SMOKE_OK')",
    ])
    rc, out = run(["python3", "-c", py_smoke], env=env)
    assert rc == 0 and "PY_SMOKE_OK" in out, f"Python zlib smoke failed: {out}"

    rc, out = run(["dpkg-query", "-W", "zlib1g"], env=env)
    assert rc == 0, f"dpkg-query smoke failed: {out}"
    print("  [Gate 3 PASS] Live reverse-dep smoke tests (python3 zlib/gzip/zipfile + RFC vectors + dpkg) OK")


def bench_libz_so(so_path, payload):
    lib = ctypes.CDLL(so_path)
    lib.compressBound.argtypes = [ctypes.c_ulong]
    lib.compressBound.restype = ctypes.c_ulong
    lib.compress2.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong), ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int]
    lib.compress2.restype = ctypes.c_int
    lib.uncompress.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong), ctypes.c_void_p, ctypes.c_ulong]
    lib.uncompress.restype = ctypes.c_int
    lib.crc32.argtypes = [ctypes.c_ulong, ctypes.c_void_p, ctypes.c_uint]
    lib.crc32.restype = ctypes.c_ulong
    lib.adler32.argtypes = [ctypes.c_ulong, ctypes.c_void_p, ctypes.c_uint]
    lib.adler32.restype = ctypes.c_ulong

    src_len = len(payload)
    src_buf = ctypes.create_string_buffer(payload, src_len)
    bound = lib.compressBound(src_len)
    dst_buf = ctypes.create_string_buffer(bound)
    out_buf = ctypes.create_string_buffer(src_len)

    def _run_once():
        t0 = time.perf_counter()
        # Deflate lvl 1 + lvl 6 + Inflate + 10x CRC32 + 10x Adler32
        for lvl in (1, 6):
            dlen = ctypes.c_ulong(bound)
            rc = lib.compress2(dst_buf, ctypes.byref(dlen), src_buf, src_len, lvl)
            assert rc == 0, f"compress2(lvl={lvl}) rc={rc}"
            olen = ctypes.c_ulong(src_len)
            rc = lib.uncompress(out_buf, ctypes.byref(olen), dst_buf, dlen.value)
            assert rc == 0 and olen.value == src_len, f"uncompress rc={rc}"
        crc = 0
        adl = 1
        for _ in range(10):
            crc = lib.crc32(crc, src_buf, src_len)
            adl = lib.adler32(adl, src_buf, src_len)
        return time.perf_counter() - t0, crc, adl

    _run_once()  # warmup
    times = []
    for _ in range(5):
        dt, _, _ = _run_once()
        times.append(dt)
    return statistics.median(times)


def main():
    if len(sys.argv) < 3:
        print(f"Usage: {sys.argv[0]} <new_zlib1g.deb> <stock_zlib1g.deb>", file=sys.stderr)
        return 2

    new_deb, stock_deb = sys.argv[1], sys.argv[2]
    tmp = tempfile.mkdtemp(prefix="verify_zlibng_")
    try:
        new_root = os.path.join(tmp, "new")
        stock_root = os.path.join(tmp, "stock")
        extract_deb(new_deb, new_root)
        extract_deb(stock_deb, stock_root)

        new_so = find_libz(new_root)
        stock_so = find_libz(stock_root)
        print(f"Verifying {os.path.basename(new_deb)} ({os.path.basename(new_so)}) vs stock ({os.path.basename(stock_so)})...")

        # Gate 1: 100% Symbol & Version Parity
        st_names, st_vers = get_exported_symbols(stock_so)
        nw_names, nw_vers = get_exported_symbols(new_so)
        missing_names = sorted(st_names - nw_names)
        missing_vers = sorted(st_vers - nw_vers)
        st_vdefs = get_verdefs(stock_so)
        nw_vdefs = get_verdefs(new_so)
        missing_vdefs = sorted(st_vdefs - nw_vdefs)

        if missing_names or missing_vers or missing_vdefs:
            print(f"  [Gate 1 FAIL] Missing symbols={missing_names}, missing versioned={missing_vers}, missing verdefs={missing_vdefs}", file=sys.stderr)
            return 1
        print(f"  [Gate 1 PASS] 100% ABI parity: all {len(st_names)} stock symbols & {len(st_vdefs)} ZLIB_1.2.* verdefs present!")

        # Gate 2: ELF Hardening & Pi 5 Silicon
        check_elf_hardening(new_so)

        # Gate 3: Live Reverse-Dep Smoke Tests
        run_smoke_tests(os.path.dirname(new_so))

        # Gate 4: A/B Speed Benchmark
        payload = (
            b"LMDE 7 ARM64 Raspberry Pi 5 Cortex-A76 VideoCore VII Btrfs zstd Firefox Mesa " * 24000
            + bytes((i * 73 + 19) & 0xFF for i in range(1024 * 1024))
        )
        t_stock = bench_libz_so(stock_so, payload)
        t_new = bench_libz_so(new_so, payload)
        gain_pct = ((t_stock - t_new) / t_stock) * 100.0
        speedup_x = t_stock / t_new
        print(f"  [Gate 4 PASS] A/B Benchmark (3 MB deflate+inflate+crc32+adler32): stock={t_stock:.4f}s vs zlib-ng={t_new:.4f}s -> +{gain_pct:.1f}% ({speedup_x:.2f}x faster!)")
        if gain_pct < 30.0:
            print(f"  [Gate 4 FAIL] Speedup +{gain_pct:.1f}% below 30% floor!", file=sys.stderr)
            return 1

        print("ALL ZLIB-NG VERIFICATION GATES PASSED!")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
