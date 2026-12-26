#!/usr/bin/env python3
"""Add missing privileged permissions to a module template from a boot logcat.

Different GMS/Phonesky builds request different signature|privileged permissions.
Instead of hardcoding v6's five permissions, boot the candidate module once, pull logcat,
then run this tool and repack. It parses lines like:

  W PermissionManager: Privileged permission android.permission.FOO for package
      com.google.android.gms (/product/priv-app/GmsCore) not in privapp-permissions allowlist

Usage:
    adb logcat -d > boot.log
    python tools/patch_privapp_allowlist.py --module build/gmsfix-custom-module --logcat boot.log
    python tools/build_module.py ... --module-dir build/gmsfix-custom-module --repack dist/gmsfix-custom.zip
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys
import xml.etree.ElementTree as ET

WARN = re.compile(r"Privileged permission (\S+) for package (\S+) \([^)]*\) not in privapp-permissions allowlist")
BLOCK = re.compile(r'(<privapp-permissions\s+package="([^"]+)">)(.*?)(</privapp-permissions>)', re.S)


def collect(logfiles: list[pathlib.Path]) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for lf in logfiles:
        text = sys.stdin.read() if str(lf) == "-" else lf.read_text(encoding="utf-8", errors="replace")
        for line in text.splitlines():
            m = WARN.search(line)
            if m:
                perm, pkg = m.groups()
                found.setdefault(pkg, set()).add(perm)
    return found


def patch_module(module_dir: pathlib.Path, found: dict[str, set[str]], dry_run: bool = False) -> int:
    added_total = 0
    missing_packages = set(found)
    for xml_path in sorted((module_dir / "system").rglob("privapp-permissions*.xml")):
        text = xml_path.read_bytes().decode("utf-8")
        changed = False

        def repl(m):
            nonlocal changed
            head, pkg, body, tail = m.groups()
            if pkg not in found:
                return m.group(0)
            inner = []
            for perm in sorted(found[pkg]):
                needle = f'<permission name="{perm}"/>'
                if needle not in body:
                    inner.append(f'        <permission name="{perm}"/>\n')
            if not inner:
                return m.group(0)
            changed = True
            missing_packages.discard(pkg)
            print(f"{xml_path}: +{len(inner)} permissions for {pkg}: " + ", ".join(p.rsplit('.', 1)[-1] for p in sorted(found[pkg])))
            return head + body + "".join(inner) + tail

        new_text = BLOCK.sub(repl, text)
        if changed:
            ET.fromstring(new_text)  # fail loudly on malformed XML
            added_total += sum(1 for pkg in found if f'package="{pkg}"' in new_text)
            if not dry_run:
                xml_path.write_bytes(new_text.encode("utf-8"))
    for pkg in missing_packages:
        if any(f'package="{pkg}"' in p.read_text(encoding="utf-8") for p in (module_dir / "system").rglob("privapp-permissions*.xml")):
            # Package entry exists but already had all permissions.
            continue
        print(f"WARNING: no <privapp-permissions package=\"{pkg}\"> block found in module template; add this package's allowlist manually.", file=sys.stderr)
    return added_total


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--module", required=True, type=pathlib.Path, help="module template/work directory containing system/...")
    ap.add_argument("--logcat", required=True, action="append", type=pathlib.Path)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    found = collect(args.logcat)
    if not found:
        print("No 'Privileged permission ... not in privapp-permissions allowlist' warnings found in log.")
        return 0
    print("Missing permissions found:", {k: sorted(v) for k, v in found.items()})
    n = patch_module(args.module, found, args.dry_run)
    print("Patched XML files; permissions added to matching blocks. Run build_module.py --repack after editing.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
