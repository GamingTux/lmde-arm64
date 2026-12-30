#!/usr/bin/env python3
"""Generate DEP-11 Components-arm64.yml(.gz) from local packages/*/usr/share/metainfo/*.metainfo.xml."""
import datetime
import gzip
import os
import sys
import xml.etree.ElementTree as ET

XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"


def yaml_quote(s: str) -> str:
    s = s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
    return f'"{s}"'


def collect_localized(parent, tag: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for el in parent.findall(tag):
        lang = el.attrib.get(XML_LANG, "C")
        txt = "".join(el.itertext()).strip()
        if txt:
            out[lang] = txt
    return out


def collect_description(parent) -> dict[str, str]:
    desc = parent.find("description")
    if desc is None:
        return {}
    by_lang: dict[str, list[str]] = {}
    for p in desc.findall("p"):
        lang = p.attrib.get(XML_LANG, "C")
        txt = "".join(p.itertext()).strip()
        if txt:
            by_lang.setdefault(lang, []).append(f"<p>{txt}</p>")
    return {lang: "\n".join(parts) for lang, parts in by_lang.items()}


def parse_package_name(control_path: str) -> str:
    if not os.path.isfile(control_path):
        return ""
    for line in open(control_path, encoding="utf-8", errors="ignore"):
        if line.startswith("Package:"):
            return line.split(":", 1)[1].strip()
    return ""


def main() -> int:
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <packages_dir> <out_dep11_dir>", file=sys.stderr)
        return 1

    pkgs_dir, out_dir = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)

    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S")
    docs = [
        "\n".join([
            "---",
            "File: DEP-11",
            "Version: '1.0'",
            "Origin: lmde-arm64-gigi-main",
            f"Time: {now}",
        ])
    ]

    count = 0
    if os.path.isdir(pkgs_dir):
        for entry in sorted(os.listdir(pkgs_dir)):
            pkg_root = os.path.join(pkgs_dir, entry)
            metainfo_dir = os.path.join(pkg_root, "usr", "share", "metainfo")
            if not os.path.isdir(metainfo_dir):
                continue
            pkg_name = parse_package_name(os.path.join(pkg_root, "DEBIAN", "control"))
            if not pkg_name:
                continue
            for fn in sorted(os.listdir(metainfo_dir)):
                if not fn.endswith(".metainfo.xml"):
                    continue
                tree = ET.parse(os.path.join(metainfo_dir, fn))
                root = tree.getroot()
                comp_type = root.attrib.get("type", "desktop-application")
                cid = (root.findtext("id") or "").strip()
                if not cid:
                    continue

                lines = [
                    "---",
                    f"Type: {comp_type}",
                    f"ID: {cid}",
                    f"Package: {pkg_name}",
                ]

                names = collect_localized(root, "name")
                if names:
                    lines.append("Name:")
                    for lang, val in names.items():
                        lines.append(f"  {lang}: {yaml_quote(val)}")

                summaries = collect_localized(root, "summary")
                if summaries:
                    lines.append("Summary:")
                    for lang, val in summaries.items():
                        lines.append(f"  {lang}: {yaml_quote(val)}")

                descs = collect_description(root)
                if descs:
                    lines.append("Description:")
                    for lang, val in descs.items():
                        lines.append(f"  {lang}: {yaml_quote(val)}")

                cats = [c.text.strip() for c in root.findall("./categories/category") if c.text and c.text.strip()]
                if cats:
                    lines.append("Categories:")
                    for c in cats:
                        lines.append(f"  - {c}")

                icons = root.findall("icon")
                stock_icons = [i.text.strip() for i in icons if i.attrib.get("type") == "stock" and i.text and i.text.strip()]
                if stock_icons:
                    lines.append("Icon:")
                    lines.append(f"  stock: {stock_icons[0]}")

                launchables = [l.text.strip() for l in root.findall("launchable") if l.attrib.get("type") == "desktop-id" and l.text and l.text.strip()]
                if launchables:
                    lines.append("Launchable:")
                    lines.append("  desktop-id:")
                    for l in launchables:
                        lines.append(f"    - {l}")

                urls = [(u.attrib.get("type", "homepage"), (u.text or "").strip()) for u in root.findall("url") if (u.text or "").strip()]
                if urls:
                    lines.append("Url:")
                    for utype, uval in urls:
                        lines.append(f"  {utype}: {uval}")

                docs.append("\n".join(lines))
                count += 1

    yml_text = "\n".join(docs) + "\n"
    yml_path = os.path.join(out_dir, "Components-arm64.yml")
    gz_path = yml_path + ".gz"
    with open(yml_path, "w", encoding="utf-8") as f:
        f.write(yml_text)
    with gzip.open(gz_path, "wt", encoding="utf-8") as f:
        f.write(yml_text)

    print(f"Generated DEP-11 metadata ({count} component(s)): {gz_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
