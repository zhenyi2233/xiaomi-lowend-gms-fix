#!/usr/bin/env python3
"""One command: pull system APKs from the connected phone, patch them, and build a module.

Requires:
  - adb working and one authorized device (pass --adb /path/to/adb and/or --serial)
  - root available (su) on the phone to copy APKs from /product, /system_ext, /system
  - Python 3.8+ on the PC, standard library only

Example:
    python tools/build_from_device.py --adb "C:/platform-tools/adb.exe" \
        --inputs-dir inputs --module-dir build/gmsfix-custom-module --output dist/gmsfix-custom.zip

It then does exactly what tools/build_module.py does (validate -> patch GSF/ExtShared -> zip).
First boot may reveal more GMS-specific privileged permissions; capture logcat and run:
    python tools/build_module.py --repack --module-dir build/gmsfix-custom-module --logcat boot.log --output dist/gmsfix-custom.zip
"""
from __future__ import annotations

import argparse
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--adb", default=shutil.which("adb") or "adb")
    ap.add_argument("--serial")
    ap.add_argument("--inputs-dir", type=pathlib.Path, default=pathlib.Path("inputs"))
    ap.add_argument("--module-dir", type=pathlib.Path, default=pathlib.Path("build/gmsfix-custom-module"))
    ap.add_argument("--output", type=pathlib.Path, default=pathlib.Path("dist/gmsfix-custom.zip"))
    ap.add_argument("--force", action="store_true", help="replace existing module-dir")
    ap.add_argument("--extshared-package", default="com.miui.ext.shared.helper")
    args = ap.parse_args()

    rc = subprocess.call([sys.executable, str(HERE / "extract_from_device.py"),
                          "--adb", args.adb, "--inputs-dir", str(args.inputs_dir)] +
                         (["--serial", args.serial] if args.serial else []))
    if rc != 0:
        print("ERROR: APK extraction failed; not building.", file=sys.stderr)
        return rc
    cmd = [sys.executable, str(HERE / "build_module.py"),
           "--gmscore", str(args.inputs_dir / "GmsCore.apk"),
           "--phonesky", str(args.inputs_dir / "Phonesky.apk"),
           "--gsf", str(args.inputs_dir / "GoogleServicesFramework.apk"),
           "--extshared", str(args.inputs_dir / "ExtShared.apk"),
           "--module-dir", str(args.module_dir),
           "--output", str(args.output),
           "--extshared-package", args.extshared_package]
    if args.force:
        cmd.append("--force")
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
