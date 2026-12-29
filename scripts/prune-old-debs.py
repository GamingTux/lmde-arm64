#!/usr/bin/env python3
"""Prune strictly older duplicate .deb versions per (Package, Architecture) in pool/main."""
import glob
import os
import subprocess
import sys


def main():
    if len(sys.argv) < 2 or not os.path.isdir(sys.argv[1]):
        sys.exit(0)
    pool = sys.argv[1]
    groups = {}
    for deb in sorted(glob.glob(os.path.join(pool, "*.deb"))):
        try:
            out = subprocess.check_output(
                ["dpkg-deb", "-W", "--showformat=${Package}\t${Architecture}\t${Version}\n", deb],
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
        except subprocess.CalledProcessError:
            continue
        parts = out.split("\t")
        if len(parts) != 3:
            continue
        pkg, arch, ver = parts
        groups.setdefault((pkg, arch), []).append((ver, os.path.getmtime(deb), deb))

    removed = 0
    freed_bytes = 0
    for (pkg, arch), entries in groups.items():
        if len(entries) <= 1:
            continue
        best = entries[0]
        for cand in entries[1:]:
            if cand[0] == best[0]:
                if cand[1] > best[1]:
                    best = cand
            else:
                rc = subprocess.run(
                    ["dpkg", "--compare-versions", cand[0], "gt", best[0]],
                    stderr=subprocess.DEVNULL,
                ).returncode
                if rc == 0:
                    best = cand
        for entry in entries:
            if entry[2] != best[2]:
                try:
                    freed_bytes += os.path.getsize(entry[2])
                    os.remove(entry[2])
                    removed += 1
                except OSError:
                    pass

    print(f"🧹 Duplicate-Version-Cleaner: {removed} veraltete .deb-Duplikate entfernt ({freed_bytes / 1048576:.1f} MB gespart).")


if __name__ == "__main__":
    main()
