#!/usr/bin/env python3
"""Create a renamed clone of MIUI's ExtShared that still provides android.ext.shared.

Background:
  HyperOS CN ignores the package named `android.ext.shared` once /product/priv-app/GmsCore
  exists, but Android 14 requires shared library `android.ext.shared`.
  This tool edits only the package attribute in ExtShared's binary AndroidManifest.xml,
  keeps <library android:name="android.ext.shared"> unchanged, and re-attaches the original
  APK Signing Block. The renamed package is not in MIUI's ignore list and still provides
  the required shared library.

Usage:
  python tools/make_extshared_clone.py \
      --input ExtShared.apk --output ExtSharedHelper.apk \
      --package com.miui.ext.shared.helper
  python tools/make_extshared_clone.py --check ExtSharedHelper.apk

Only for system-privileged module embedding; not signed by Xiaomi after modification.
"""
from __future__ import annotations

import argparse
import pathlib
import struct
import sys
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from apkpatch import check_zip, read_entry, rebuild_apk, sha256


def parse_pool(data: bytes):
    pos = 8
    ctype, hsize, csize = struct.unpack_from("<HHI", data, pos)
    if ctype != 1:
        raise ValueError("extshared manifest does not start with a string pool")
    scount, style_count, flags, strings_start, styles_start = struct.unpack_from("<IIIII", data, pos + 8)
    if flags & 0x100 or style_count != 0:
        raise ValueError("only UTF-16 ExtShared manifest pools are supported; inspect with axml_dump.py")
    offsets = [struct.unpack_from("<I", data, pos + hsize + i * 4)[0] for i in range(scount)]
    strings = []
    for o in offsets:
        p = pos + strings_start + o
        n = struct.unpack_from("<H", data, p)[0]
        p += 2
        strings.append(data[p:p + n * 2].decode("utf-16le"))
    return pos, hsize, csize, strings


def encode_utf16_pool_string(s: str) -> bytes:
    raw = s.encode("utf-16le")
    if len(s) > 0x7FFF:
        raise ValueError("unexpected long string")
    return struct.pack("<H", len(s)) + raw + b"\x00\x00"


def find_package_attr(data: bytes, strings: list[str]) -> int:
    pos = 8
    # skip string pool
    _, _, csize = struct.unpack_from("<HHI", data, pos)
    p = pos + csize
    while p < len(data):
        ctype, hs, cs = struct.unpack_from("<HHI", data, p)
        if ctype == 0x102:
            ns, name = struct.unpack_from("<II", data, p + 16)
            if strings[name] == "manifest":
                attr_start, attr_size, attr_count = struct.unpack_from("<HHH", data, p + 24)
                base = p + 16 + attr_start
                for i in range(attr_count):
                    a = base + i * attr_size
                    _, aname, _ = struct.unpack_from("<III", data, a)
                    if strings[aname] == "package":
                        return a
        p += cs
    raise ValueError("package attribute not found in ExtShared manifest")


def make_clone(input_apk: pathlib.Path, output_apk: pathlib.Path, package: str = "com.miui.ext.shared.helper", quiet: bool = False) -> pathlib.Path:
    input_apk, output_apk = pathlib.Path(input_apk), pathlib.Path(output_apk)
    check_zip(input_apk)
    manifest = read_entry(input_apk, "AndroidManifest.xml")
    pos, header_size, csize, strings = parse_pool(manifest)
    if package not in strings:
        new_strings = strings + [package]
        new_index = len(strings)
        strings_start = 28 + 4 * len(new_strings)
        data = b"".join(encode_utf16_pool_string(s) for s in new_strings)
        data_padded = data + b"\x00" * ((-len(data)) % 4)
        pool_size = strings_start + len(data_padded)
        offsets, cur = [], 0
        for s in new_strings:
            offsets.append(cur)
            cur += len(encode_utf16_pool_string(s))
        pool = struct.pack("<HHI", 1, 28, pool_size)
        pool += struct.pack("<IIIII", len(new_strings), 0, 0, strings_start, 0)
        pool += b"".join(struct.pack("<I", o) for o in offsets) + data_padded
        new_manifest = bytearray(manifest[:pos] + pool + manifest[pos + csize:])
        delta = pool_size - csize
        struct.pack_into("<I", new_manifest, 4, len(new_manifest))
        attr_old = find_package_attr(manifest, strings)
        attr_new = attr_old + delta
        old_idx = struct.unpack_from("<I", new_manifest, attr_new + 8)[0]
        if struct.unpack_from("<I", new_manifest, attr_new + 16)[0] != old_idx:
            raise ValueError("unexpected package attribute representation")
        struct.pack_into("<I", new_manifest, attr_new + 8, new_index)
        struct.pack_into("<I", new_manifest, attr_new + 16, new_index)
        if new_manifest[attr_new + 15] != 3:
            raise ValueError("package attribute is not a string typed value")
    else:
        # Already patched to this package name: keep bytes as-is.
        new_manifest = bytearray(manifest)
    rebuild_apk(input_apk, output_apk, {"AndroidManifest.xml": bytes(new_manifest)})
    if not quiet:
        print(f"ExtShared clone created: {output_apk} ({output_apk.stat().st_size} bytes, sha256={sha256(output_apk.read_bytes())[:16]}...)")
        print(f"package={package}; library declaration android.ext.shared preserved")
    return output_apk


def check_clone(apk: pathlib.Path, expect_package: str = "com.miui.ext.shared.helper") -> dict:
    manifest = read_entry(apk, "AndroidManifest.xml")
    # Simple byte-level checks are enough for a sanity check.
    return {
        "has_package": expect_package.encode("utf-16le") in manifest,
        "has_original_library": "android.ext.shared".encode("utf-16le") in manifest,
        "has_sig_block": b"APK Sig Block 42" in pathlib.Path(apk).read_bytes(),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", type=pathlib.Path)
    ap.add_argument("--output", type=pathlib.Path)
    ap.add_argument("--package", default="com.miui.ext.shared.helper")
    ap.add_argument("--check", type=pathlib.Path, metavar="APK")
    args = ap.parse_args()
    if args.check:
        print(check_clone(args.check))
        return 0
    if not args.input or not args.output:
        ap.error("--input and --output are required unless --check is used")
    try:
        if args.output.exists():
            args.output.unlink()
        make_clone(args.input, args.output, args.package)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
