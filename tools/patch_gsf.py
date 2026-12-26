#!/usr/bin/env python3
"""Patch a GoogleServicesFramework APK's conflicting AndroidX permission name.

Problem: some GSF builds declare androidx.core.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION,
which collides with the same permission declared by com.android.htmlviewer on MIUI CN.
The patch renames the permission string in the binary manifest (equal length, UTF-16LE
or UTF-8) while preserving the APK Signing Block and every other ZIP entry.

Usage:
    python tools/patch_gsf.py --input GoogleServicesFramework.apk --output GSF_patched.apk
    python tools/patch_gsf.py --check GSF_patched.apk

Only for system-privileged module embedding. The output no longer matches the original
signature digest and must NOT be installed as a normal user app.
"""
from __future__ import annotations

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from apkpatch import check_zip, copy_if_unchanged, read_entry, rebuild_apk, sha256

OLD = "androidx.core.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION"
NEW = "androidX.core.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION"


def inspect_manifest(manifest: bytes) -> dict[str, int]:
    return {
        "old_utf16": manifest.count(OLD.encode("utf-16le")),
        "new_utf16": manifest.count(NEW.encode("utf-16le")),
        "old_utf8": manifest.count(OLD.encode("utf-8")),
        "new_utf8": manifest.count(NEW.encode("utf-8")),
    }


def patch_gsf(input_apk: pathlib.Path, output_apk: pathlib.Path | None = None, quiet: bool = False) -> str:
    check_zip(input_apk)
    manifest = read_entry(input_apk, "AndroidManifest.xml")
    counts = inspect_manifest(manifest)
    old_total = counts["old_utf16"] + counts["old_utf8"]
    new_total = counts["new_utf16"] + counts["new_utf8"]
    if old_total == 0:
        if new_total:
            if output_apk and pathlib.Path(output_apk).resolve() != input_apk.resolve():
                copy_if_unchanged(input_apk, output_apk)
            if not quiet:
                print("already patched: androidX permission found, no androidx occurrence")
            return "already_patched"
        raise ValueError("target permission not found. The APK may be a different GSF build; inspect its manifest first.")
    # Replace whichever encoding the AXML string pool uses. Both names are same length.
    for enc in ("utf-16le", "utf-8"):
        old, new = OLD.encode(enc), NEW.encode(enc)
        if old in manifest:
            manifest = manifest.replace(old, new)
    assert OLD.encode("utf-16le") not in manifest and OLD.encode("utf-8") not in manifest
    out = pathlib.Path(output_apk) if output_apk else input_apk.with_name(input_apk.stem + "_patched.apk")
    if out.resolve() == pathlib.Path(input_apk).resolve():
        raise ValueError("output must differ from input")
    rebuild_apk(input_apk, out, {"AndroidManifest.xml": manifest})
    if not quiet:
        print(f"patched {OLD} -> {NEW}")
        print(f"input : {input_apk} ({sha256(pathlib.Path(input_apk).read_bytes())[:16]}...)")
        print(f"output: {out} ({out.stat().st_size} bytes, sha256={sha256(out.read_bytes())[:16]}...)")
        print("APK Signing Block preserved; digest is stale by design for system overlay use.")
    return "patched"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", type=pathlib.Path)
    ap.add_argument("--output", type=pathlib.Path)
    ap.add_argument("--check", type=pathlib.Path, metavar="APK", help="only print manifest permission counts")
    args = ap.parse_args()
    if args.check:
        counts = inspect_manifest(read_entry(args.check, "AndroidManifest.xml"))
        print(counts)
        return 0
    if not args.input:
        ap.error("--input is required unless --check is used")
    try:
        patch_gsf(args.input, args.output)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
