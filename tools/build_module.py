#!/usr/bin/env python3
"""Build a gmsfix-style APatch/Magisk module from APKs pulled from YOUR device.

No input APK is bundled in this repo. Provide your own GmsCore, Phonesky,
GoogleServicesFramework and ExtShared; this script validates them, patches GSF's
conflicting permission, builds a renamed ExtShared library provider, and zips the module.

Example (run from repository root):
    python tools/build_module.py \
      --gmscore   inputs/GmsCore.apk \
      --phonesky  inputs/Phonesky.apk \
      --gsf       inputs/GoogleServicesFramework.apk \
      --extshared inputs/ExtShared.apk \
      --module-dir build/gmsfix-custom-module \
      --output dist/gmsfix-custom.zip

If the first boot log has `Privileged permission ... not in privapp-permissions allowlist`:
    adb logcat -d > boot.log
    python tools/build_module.py --repack --module-dir build/gmsfix-custom-module \
      --logcat boot.log --output dist/gmsfix-custom.zip

The module is ONLY tested for the exact APK set/ROM documented in README. Read
docs/PORTING.md before flashing a custom build. Use a backup and know APatch recovery.
"""
from __future__ import annotations

import argparse
import hashlib
import pathlib
import shutil
import sys
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from apkpatch import check_dex_adler, check_zip, sha256
from patch_gsf import patch_gsf
from make_extshared_clone import make_clone
from patch_privapp_allowlist import collect as collect_missing, patch_module


def validate_apk(path: pathlib.Path, *, require_dex: bool = True) -> None:
    if not path.is_file():
        raise FileNotFoundError(path)
    check_zip(path)
    if require_dex:
        dex = check_dex_adler(path)
        bad = [name for name, ok in dex if not ok]
        if bad:
            raise ValueError(f"{path}: DEX internal checksum mismatch in {bad}; pulled APK is corrupt/patched. Get a clean copy from your ROM/device.")
        print(f"  ok {path.name}: {path.stat().st_size} bytes, {len(dex)} dex, sha256={sha256(path.read_bytes())[:16]}...")


def pack_module(module_dir: pathlib.Path, output: pathlib.Path) -> None:
    files = sorted(p for p in module_dir.rglob("*") if p.is_file())
    if not files:
        raise ValueError("module directory is empty")
    if not (module_dir / "module.prop").is_file():
        raise ValueError("module.prop missing; is --module-dir pointing at an extracted module?")
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        output.unlink()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for p in files:
            rel = p.relative_to(module_dir).as_posix()
            method = zipfile.ZIP_STORED if p.suffix.lower() in (".apk", ".jar", ".png") else zipfile.ZIP_DEFLATED
            z.write(p, rel, compress_type=method)
    check_zip(output)
    print(f"PACKED {output} size={output.stat().st_size} bytes entries={len(files)} sha256={hashlib.sha256(output.read_bytes()).hexdigest()}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gmscore", type=pathlib.Path)
    ap.add_argument("--phonesky", type=pathlib.Path)
    ap.add_argument("--gsf", type=pathlib.Path)
    ap.add_argument("--extshared", type=pathlib.Path)
    ap.add_argument("--template", type=pathlib.Path, default=HERE.parent / "module", help="text module template (default: repo module/)")
    ap.add_argument("--module-dir", type=pathlib.Path, default=pathlib.Path("build/gmsfix-custom-module"), help="writable module tree; kept so you can patch and repack")
    ap.add_argument("--output", type=pathlib.Path, default=pathlib.Path("dist/gmsfix-custom.zip"))
    ap.add_argument("--logcat", type=pathlib.Path, action="append", help="boot logcat(s) with missing privileged-permission warnings")
    ap.add_argument("--extshared-package", default="com.miui.ext.shared.helper")
    ap.add_argument("--repack", action="store_true", help="only patch logs (if any) and repack existing --module-dir")
    ap.add_argument("--force", action="store_true", help="replace existing --module-dir")
    args = ap.parse_args()

    if args.repack:
        if not args.module_dir.is_dir():
            ap.error("--repack requires an existing --module-dir")
        if args.logcat:
            patch_module(args.module_dir, collect_missing(args.logcat))
        pack_module(args.module_dir, args.output)
        return 0

    if not all((args.gmscore, args.phonesky, args.gsf, args.extshared)):
        ap.error("--gmscore --phonesky --gsf --extshared are all required (or use --repack)")
    if args.module_dir.exists():
        if not args.force:
            ap.error(f"{args.module_dir} exists; pass --force to replace, or --repack to rebuild it")
        shutil.rmtree(args.module_dir)
    args.module_dir.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(args.template, args.module_dir)
    # Never inherit stale markers into a new build.
    for marker in ("disable", "remove"):
        (args.module_dir / marker).unlink(missing_ok=True)

    print("Validating input APKs (ZIP CRC + DEX adler32)...")
    for p in (args.gmscore, args.phonesky, args.gsf, args.extshared):
        validate_apk(p)

    dst = args.module_dir / "system"
    targets = {
        args.gmscore: dst / "product/priv-app/GmsCore/GmsCore.apk",
        args.phonesky: dst / "product/priv-app/Phonesky/Phonesky.apk",
    }
    for src, target in targets.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, target)
        print(f"placed {src.name} -> {target.relative_to(args.module_dir)}")

    gsf_out = dst / "system_ext/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk"
    gsf_out.parent.mkdir(parents=True, exist_ok=True)
    result = patch_gsf(args.gsf, gsf_out)
    print("GSF patch:", result)

    ext_out = dst / "product/priv-app/ExtSharedHelper/ExtSharedHelper.apk"
    ext_out.parent.mkdir(parents=True, exist_ok=True)
    make_clone(args.extshared, ext_out, args.extshared_package, quiet=True)
    print(f"placed ExtShared clone -> {ext_out.relative_to(args.module_dir)}")

    if args.logcat:
        patch_module(args.module_dir, collect_missing(args.logcat))

    pack_module(args.module_dir, args.output)
    print("Next: read docs/PORTING.md for install / SELinux chcon / first-boot checks.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        raise SystemExit(1)
