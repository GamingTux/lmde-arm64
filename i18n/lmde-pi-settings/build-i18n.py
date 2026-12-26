#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""
Build & verify all 8 languages for lmde-pi-settings:
  - Compiles i18n/lmde-pi-settings/po/*.po -> packages/lmde-pi-settings/usr/share/locale/<lang>/LC_MESSAGES/lmde-pi-settings.mo
  - Generates localized lmde-pi-settings.desktop and org.lmde.pi.settings.policy
  - Verifies 100% string coverage, format-specifier parity, and GNUTranslations loading
"""

import array
import ast
import gettext
import glob
import os
import re
import struct
import sys
import xml.sax.saxutils as saxutils

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PO_DIR = os.path.join(os.path.dirname(__file__), "po")
PKG_DIR = os.path.join(ROOT_DIR, "packages", "lmde-pi-settings")
LOCALE_OUT = os.path.join(PKG_DIR, "usr", "share", "locale")
DESKTOP_OUT = os.path.join(PKG_DIR, "usr", "share", "applications", "lmde-pi-settings.desktop")
POLICY_OUT = os.path.join(PKG_DIR, "usr", "share", "polkit-1", "actions", "org.lmde.pi.settings.policy")

DOMAIN = "lmde-pi-settings"
LANGS = ["de", "fr", "es", "it", "nl", "pl", "pt"]

DESKTOP_META = {
    "en": {
        "name": "Raspberry Pi Settings",
        "comment": "Configure Raspberry Pi hardware, cooling, power profiles, standby, and firmware",
        "keywords": "Raspberry Pi;Pi 5;Cooling;Fan;Power;Performance;Undervolt;Overclock;Standby;Suspend;NVMe;PCIe;ZRAM;Btrfs;EEPROM;GPIO;I2C;SPI;UART;Beta;",
    },
    "de": {
        "name": "Raspberry Pi-Einstellungen",
        "comment": "Raspberry Pi-Hardware, Kühlung, Energieprofile, Standby und Firmware konfigurieren",
        "keywords": "Raspberry Pi;Pi 5;Kühlung;Lüfter;Energie;Leistung;Undervolt;Overclock;Standby;Ruhezustand;NVMe;PCIe;ZRAM;Btrfs;EEPROM;GPIO;I2C;SPI;UART;Beta;",
    },
    "fr": {
        "name": "Paramètres Raspberry Pi",
        "comment": "Configurer le matériel Raspberry Pi, le refroidissement, les profils d’énergie, la veille et le micrologiciel",
        "keywords": "Raspberry Pi;Pi 5;Refroidissement;Ventilateur;Énergie;Performances;Undervolt;Overclock;Veille;Suspension;NVMe;PCIe;ZRAM;Btrfs;EEPROM;GPIO;I2C;SPI;UART;Bêta;",
    },
    "es": {
        "name": "Configuración de Raspberry Pi",
        "comment": "Configurar hardware, refrigeración, perfiles de energía, suspensión y firmware de Raspberry Pi",
        "keywords": "Raspberry Pi;Pi 5;Refrigeración;Ventilador;Energía;Rendimiento;Undervolt;Overclock;Suspensión;Reposo;NVMe;PCIe;ZRAM;Btrfs;EEPROM;GPIO;I2C;SPI;UART;Beta;",
    },
    "it": {
        "name": "Impostazioni Raspberry Pi",
        "comment": "Configura hardware, raffreddamento, profili energetici, standby e firmware di Raspberry Pi",
        "keywords": "Raspberry Pi;Pi 5;Raffreddamento;Ventola;Energia;Prestazioni;Undervolt;Overclock;Standby;Sospensione;NVMe;PCIe;ZRAM;Btrfs;EEPROM;GPIO;I2C;SPI;UART;Beta;",
    },
    "nl": {
        "name": "Raspberry Pi-instellingen",
        "comment": "Configureer Raspberry Pi-hardware, koeling, energieprofielen, stand-by en firmware",
        "keywords": "Raspberry Pi;Pi 5;Koeling;Ventilator;Energie;Prestaties;Undervolt;Overclock;Stand-by;Slaapstand;NVMe;PCIe;ZRAM;Btrfs;EEPROM;GPIO;I2C;SPI;UART;Bèta;",
    },
    "pl": {
        "name": "Ustawienia Raspberry Pi",
        "comment": "Konfiguruj sprzęt Raspberry Pi, chłodzenie, profile zasilania, tryb uśpienia i oprogramowanie układowe",
        "keywords": "Raspberry Pi;Pi 5;Chłodzenie;Wentylator;Zasilanie;Wydajność;Undervolt;Overclock;Uśpienie;Wstrzymanie;NVMe;PCIe;ZRAM;Btrfs;EEPROM;GPIO;I2C;SPI;UART;Beta;",
    },
    "pt": {
        "name": "Definições do Raspberry Pi",
        "comment": "Configurar hardware, arrefecimento, perfis de energia, suspensão e firmware do Raspberry Pi",
        "keywords": "Raspberry Pi;Pi 5;Arrefecimento;Ventoinha;Energia;Desempenho;Undervolt;Overclock;Suspensão;Espera;NVMe;PCIe;ZRAM;Btrfs;EEPROM;GPIO;I2C;SPI;UART;Beta;",
    },
}

POLICY_META = {
    "en": (
        "Configure Raspberry Pi hardware and firmware settings",
        "Authentication is required to change Raspberry Pi hardware, boot, or firmware settings",
    ),
    "de": (
        "Raspberry Pi-Hardware- und Firmware-Einstellungen ändern",
        "Zum Ändern von Raspberry Pi-Hardware-, Boot- oder Firmware-Einstellungen ist eine Legitimierung erforderlich",
    ),
    "fr": (
        "Configurer les paramètres matériels et micrologiciels du Raspberry Pi",
        "Une authentification est requise pour modifier les paramètres matériels, de démarrage ou du micrologiciel du Raspberry Pi",
    ),
    "es": (
        "Configurar ajustes de hardware y firmware de Raspberry Pi",
        "Se requiere autenticación para cambiar los ajustes de hardware, arranque o firmware de Raspberry Pi",
    ),
    "it": (
        "Configura le impostazioni hardware e firmware di Raspberry Pi",
        "È richiesta l’autenticazione per modificare le impostazioni hardware, di avvio o firmware di Raspberry Pi",
    ),
    "nl": (
        "Raspberry Pi-hardware- en firmware-instellingen configureren",
        "Authenticatie is vereist om hardware-, opstart- of firmware-instellingen van de Raspberry Pi te wijzigen",
    ),
    "pl": (
        "Konfiguruj ustawienia sprzętu i oprogramowania układowego Raspberry Pi",
        "Wymagane jest uwierzytelnienie, aby zmienić ustawienia sprzętu, rozruchu lub oprogramowania układowego Raspberry Pi",
    ),
    "pt": (
        "Configurar definições de hardware e firmware do Raspberry Pi",
        "É necessária autenticação para alterar as definições de hardware, arranque ou firmware do Raspberry Pi",
    ),
}


def unescape_po(raw):
    return ast.literal_eval(raw)


def parse_po(path):
    """Parse a standard GNU gettext .po file into {msgid_bytes: msgstr_bytes}."""
    messages = {}
    section = None
    msgid = ""
    msgid_plural = None
    msgstrs = {}
    cur_idx = 0

    def flush():
        nonlocal section, msgid, msgid_plural, msgstrs
        if section is not None:
            if msgid_plural is not None:
                key = (msgid + "\x00" + msgid_plural).encode("utf-8")
                vals = [msgstrs[i] for i in sorted(msgstrs)]
                val = "\x00".join(vals).encode("utf-8")
            else:
                key = msgid.encode("utf-8")
                val = msgstrs.get(0, "").encode("utf-8")
            messages[key] = val
        section = None
        msgid = ""
        msgid_plural = None
        msgstrs = {}

    with open(path, "r", encoding="utf-8") as fp:
        for lineno, raw_line in enumerate(fp, 1):
            line = raw_line.strip()
            if not line:
                flush()
                continue
            if line.startswith("#"):
                continue
            if line.startswith("msgid_plural "):
                section = "msgid_plural"
                msgid_plural = unescape_po(line[len("msgid_plural "):].strip())
            elif line.startswith("msgid "):
                flush()
                section = "msgid"
                msgid = unescape_po(line[len("msgid "):].strip())
            elif line.startswith("msgstr["):
                m = re.match(r"^msgstr\[(\d+)\]\s+(.*)$", line)
                if not m:
                    raise ValueError(f"{path}:{lineno}: invalid msgstr[]")
                section = "msgstr_plural"
                cur_idx = int(m.group(1))
                msgstrs[cur_idx] = unescape_po(m.group(2).strip())
            elif line.startswith("msgstr "):
                section = "msgstr"
                cur_idx = 0
                msgstrs[0] = unescape_po(line[len("msgstr "):].strip())
            elif line.startswith('"'):
                piece = unescape_po(line)
                if section == "msgid":
                    msgid += piece
                elif section == "msgid_plural":
                    msgid_plural += piece
                elif section in ("msgstr", "msgstr_plural"):
                    msgstrs[cur_idx] = msgstrs.get(cur_idx, "") + piece
            else:
                raise ValueError(f"{path}:{lineno}: unexpected PO syntax: {line}")
    flush()
    return messages


def write_mo(messages, out_path):
    """Write standard little-endian GNU .mo binary catalog (format revision 0)."""
    keys = sorted(messages.keys())
    offsets = []
    ids = b""
    strs = b""
    for k in keys:
        v = messages[k]
        offsets.append((len(ids), len(k), len(strs), len(v)))
        ids += k + b"\x00"
        strs += v + b"\x00"

    keystart = 7 * 4 + 16 * len(keys)
    valuestart = keystart + len(ids)
    koffsets = []
    voffsets = []
    for o1, l1, o2, l2 in offsets:
        koffsets += [l1, o1 + keystart]
        voffsets += [l2, o2 + valuestart]
    offsets_all = koffsets + voffsets

    output = struct.pack(
        "<Iiiiiii",
        0x950412DE,          # GNU MO magic
        0,                   # version 0
        len(keys),           # number of entries
        7 * 4,               # offset of key table
        7 * 4 + len(keys) * 8,  # offset of value table
        0,                   # hash table size
        0,                   # hash table offset
    )
    output += array.array("I", offsets_all).tobytes()
    output += ids
    output += strs

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "wb") as fp:
        fp.write(output)


def extract_python_strings():
    files = sorted(
        glob.glob(os.path.join(PKG_DIR, "usr", "lib", "lmde-pi-settings", "*.py"))
        + [os.path.join(PKG_DIR, "usr", "share", "cinnamon", "cinnamon-settings", "modules", "cs_raspberrypi.py")]
    )
    singulars = set()
    plurals = set()
    for path in files:
        tree = ast.parse(open(path, encoding="utf-8").read(), filename=path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id in ("_", "_pi") and len(node.args) == 1:
                    arg = node.args[0]
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        singulars.add(arg.value)
                elif node.func.id == "ngettext" and len(node.args) >= 2:
                    a0, a1 = node.args[0], node.args[1]
                    if isinstance(a0, ast.Constant) and isinstance(a1, ast.Constant):
                        plurals.add((a0.value, a1.value))
    return singulars, plurals


def format_placeholders(s):
    return set(re.findall(r"%\([a-zA-Z0-9_]+\)[sdfr]", s))


def generate_desktop():
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        f"Name={DESKTOP_META['en']['name']}",
    ]
    for lang in LANGS:
        lines.append(f"Name[{lang}]={DESKTOP_META[lang]['name']}")
    lines.append(f"Comment={DESKTOP_META['en']['comment']}")
    for lang in LANGS:
        lines.append(f"Comment[{lang}]={DESKTOP_META[lang]['comment']}")
    lines.append(f"Keywords={DESKTOP_META['en']['keywords']}")
    for lang in LANGS:
        lines.append(f"Keywords[{lang}]={DESKTOP_META[lang]['keywords']}")
    lines.extend([
        "Exec=/usr/bin/lmde-pi-settings",
        "Icon=lmde-pi-settings",
        "Terminal=false",
        "Categories=GTK;Settings;HardwareSettings;",
        "StartupNotify=true",
        "StartupWMClass=lmde-pi-settings",
    ])
    os.makedirs(os.path.dirname(DESKTOP_OUT), exist_ok=True)
    with open(DESKTOP_OUT, "w", encoding="utf-8", newline="\n") as fp:
        fp.write("\n".join(lines) + "\n")


def generate_policy():
    desc_lines = [f"    <description>{saxutils.escape(POLICY_META['en'][0])}</description>"]
    msg_lines = [f"    <message>{saxutils.escape(POLICY_META['en'][1])}</message>"]
    for lang in LANGS:
        desc_lines.append(f'    <description xml:lang="{lang}">{saxutils.escape(POLICY_META[lang][0])}</description>')
        msg_lines.append(f'    <message xml:lang="{lang}">{saxutils.escape(POLICY_META[lang][1])}</message>')

    xml = "\n".join([
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<!DOCTYPE policyconfig PUBLIC',
        ' "-//freedesktop//DTD PolicyKit Policy Configuration 1.0//EN"',
        ' "http://www.freedesktop.org/standards/PolicyKit/1/policyconfig.dtd">',
        '<policyconfig>',
        '  <vendor>LMDE ARM64 Project</vendor>',
        '  <vendor_url>https://github.com/GamingTux/lmde-arm64</vendor_url>',
        '  <icon_name>lmde-pi-settings</icon_name>',
        '',
        '  <action id="org.lmde.pi.settings.configure">',
        *desc_lines,
        *msg_lines,
        '    <defaults>',
        '      <allow_any>auth_admin</allow_any>',
        '      <allow_inactive>auth_admin</allow_inactive>',
        '      <allow_active>auth_admin_keep</allow_active>',
        '    </defaults>',
        '    <annotate key="org.freedesktop.policykit.exec.path">/usr/libexec/lmde-pi-settings-helper</annotate>',
        '  </action>',
        '</policyconfig>',
        '',
    ])
    os.makedirs(os.path.dirname(POLICY_OUT), exist_ok=True)
    with open(POLICY_OUT, "w", encoding="utf-8", newline="\n") as fp:
        fp.write(xml)


def main():
    singulars, plurals = extract_python_strings()
    print(f"Source audit: {len(singulars)} singular strings, {len(plurals)} plural pairs.")

    errors = []
    for lang in LANGS:
        po_path = os.path.join(PO_DIR, f"{lang}.po")
        if not os.path.isfile(po_path):
            errors.append(f"Missing PO file: {po_path}")
            continue
        msgs = parse_po(po_path)
        mo_path = os.path.join(LOCALE_OUT, lang, "LC_MESSAGES", f"{DOMAIN}.mo")
        write_mo(msgs, mo_path)

        # Verify compiled .mo using Python's stdlib GNUTranslations
        with open(mo_path, "rb") as fp:
            tr = gettext.GNUTranslations(fp)

        missing = []
        for s in sorted(singulars):
            if s.encode("utf-8") not in msgs or not msgs[s.encode("utf-8")]:
                missing.append(s)
            else:
                translated = tr.gettext(s)
                if format_placeholders(s) != format_placeholders(translated):
                    errors.append(f"[{lang}] Placeholder mismatch for {s!r} -> {translated!r}")

        for p0, p1 in sorted(plurals):
            pkey = (p0 + "\x00" + p1).encode("utf-8")
            if pkey not in msgs:
                missing.append(f"PLURAL:{p0}")
            else:
                for sample_n in (0, 1, 2, 5, 22, 60):
                    t = tr.ngettext(p0, p1, sample_n)
                    if format_placeholders(p0) != format_placeholders(t):
                        errors.append(f"[{lang}] Plural placeholder mismatch (n={sample_n}): {t!r}")

        if missing:
            errors.append(f"[{lang}] Missing {len(missing)} translations (first 5: {missing[:5]})")
        else:
            print(f"  ✓ {lang}: {len(msgs) - 1} entries compiled & verified -> {os.path.relpath(mo_path, ROOT_DIR)}")

    generate_desktop()
    generate_policy()
    print(f"  ✓ Generated {os.path.relpath(DESKTOP_OUT, ROOT_DIR)}")
    print(f"  ✓ Generated {os.path.relpath(POLICY_OUT, ROOT_DIR)}")

    if errors:
        print("\nERRORS:", file=sys.stderr)
        for e in errors:
            print("  -", e, file=sys.stderr)
        return 1
    print("\nAll 8 languages (en + 7 .mo catalogs) compiled and verified with 100% coverage!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
