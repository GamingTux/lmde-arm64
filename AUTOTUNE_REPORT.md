# LMDE 7 ARM64 (Pi 5) — Autotune Performance Report (v4 Split-PGO & Incremental)

- **Updated:** 2026-12-26 15:55:53 UTC
- **Toolchain:** GCC `gcc (Debian 14.2.0-19) 14.2.0` · Clang `Debian clang version 22.1.8 (1~deb13u5)`
- **Progress:** **8 / 762** packages tested (1.0%)
- **Dynamic Pool (10 workers):** `W1:0 · W2:0 · W3:1 · W4:1 · W5:1 · W6:1 · W7:1 · W8:1 · W9:2 · W10:0`
- **Currently Building (9 active):** `W1:warpinator · W2:mkvtoolnix · W3:python3.13 · W4:gtk4 · W6:jpeg-xl · W7:sqlite3 · W8:poppler · W9:vim · W10:ffmpeg`
- **Keep (provably faster than Stock ≥ +3%):** 0
- **Keep (mandatory Mint/LMDE ARM64):** 1
- **Stock by Security Policy (constant-time crypto / SUID-root):** 0
- **Drop → Debian Stock (equal or < +3%):** 0
- **Stock (no CPU benchmark yet):** 6
- **Failed:** 1

## 🌿 Mandatory Mint / LMDE ARM64 Packages

| Package | Best Profile | `.text` (KB) | Method |
| :--- | :--- | :---: | :--- |
| `transmission` | `gcc_o2_lto` | 10016.3 | build+size |

## 📦 Debian Stock (No Automated CPU Benchmark Yet)

6 packages have no automated CPU benchmark and stay cleanly on official Debian/Pi OS Stock unless a benchmark is added.

## ❌ Failed Packages

- `imagemagick`: 0_stock: bench-failed(rc=134): Aborted (core dumped)
