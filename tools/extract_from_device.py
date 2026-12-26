#!/usr/bin/env python3
"""Pull the four source APKs from a connected rooted Android phone via adb.

It finds GmsCore/Phonesky/GSF via `pm path` when registered, then falls back to typical
Xiaomi/HyperOS partitions (/product, /system_ext, /system). ExtShared is fetched from
/system/app/ExtShared/ExtShared.apk (or nearby candidates). Root (su) is used to copy
from protected paths into /data/local/tmp before `adb pull`.

Usage:
    python tools/extract_from_device.py --adb adb --inputs-dir inputs
    python tools/build_from_device.py --adb adb        # extract + build in one command
"""
from __future__ import annotations

import argparse
import hashlib
import os
import pathlib
import shlex
import shutil
import subprocess
import sys
import tempfile

PACKAGES = {
    "gmscore": "com.google.android.gms",
    "phonesky": "com.android.vending",
    "gsf": "com.google.android.gsf",
}
CANDIDATES = {
    "gmscore": [
        "/product/priv-app/GmsCore/GmsCore.apk",
        "/product/priv-app/PrebuiltGmsCore/PrebuiltGmsCore.apk",
        "/system/priv-app/GmsCore/GmsCore.apk",
        "/system/priv-app/PrebuiltGmsCore/PrebuiltGmsCore.apk",
    ],
    "phonesky": [
        "/product/priv-app/Phonesky/Phonesky.apk",
        "/system/priv-app/Phonesky/Phonesky.apk",
        "/product/priv-app/Vending/Vending.apk",
    ],
    "gsf": [
        "/system_ext/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk",
        "/system/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk",
        "/product/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk",
        "/system/app/GoogleServicesFramework/GoogleServicesFramework.apk",
    ],
    "extshared": [
        "/system/app/ExtShared/ExtShared.apk",
        "/system/priv-app/ExtShared/ExtShared.apk",
        "/product/app/ExtShared/ExtShared.apk",
    ],
}
OUTPUT_NAMES = {
    "gmscore": "GmsCore.apk",
    "phonesky": "Phonesky.apk",
    "gsf": "GoogleServicesFramework.apk",
    "extshared": "ExtShared.apk",
}


class AdbError(RuntimeError):
    pass


def _run(cmd: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout)
    except FileNotFoundError:
        raise AdbError(f"adb not found: {cmd[0]} (pass --adb /path/to/adb)")
    except subprocess.TimeoutExpired:
        raise AdbError(f"command timed out: {' '.join(cmd[:4])}")


class Device:
    def __init__(self, adb: str, serial: str | None = None):
        self.adb = adb
        self.prefix = [adb] + (["-s", serial] if serial else [])
        if not serial:
            devs = _run([adb, "devices"]).stdout.decode("utf-8", "replace")
            online = []
            for line in devs.splitlines()[1:]:
                parts = line.split()
                if len(parts) >= 2 and parts[1] == "device":
                    online.append(parts[0])
            if len(online) == 1:
                self.prefix = [adb, "-s", online[0]]
                self.serial = online[0]
            elif len(online) > 1:
                raise AdbError("more than one adb device online; pass --serial (" + ", ".join(online) + ")")
            else:
                raise AdbError("no online adb device; unlock phone, enable USB debugging, authorize this PC")
        else:
            self.serial = serial

    def shell(self, args: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
        return _run(self.prefix + ["shell"] + args, timeout=timeout)

    def root_shell(self, script: str, timeout: int = 120) -> subprocess.CompletedProcess:
        # Push a tiny shell script and invoke it via a single `su -c "sh ..."` command.
        # Passing separate argv elements to `adb shell` loses nested quoting on Windows.
        tmp_remote = "/data/local/tmp/gmsfix-extract-cmd.sh"
        tmp_local = pathlib.Path(tempfile.gettempdir()) / f"gmsfix-extract-cmd-{os.getpid()}.sh"
        tmp_local.write_bytes((script + "\n").encode("utf-8"))
        try:
            pushed = _run(self.prefix + ["push", str(tmp_local), tmp_remote], timeout=30)
            if pushed.returncode != 0:
                raise AdbError("adb push failed for extractor helper script: " + (pushed.stdout + pushed.stderr).decode("utf-8", "replace").strip())
            return _run(self.prefix + ["shell", 'su -c "sh ' + tmp_remote + '"'], timeout=timeout)
        finally:
            tmp_local.unlink(missing_ok=True)

    def pull(self, remote: str, local: pathlib.Path, timeout: int = 600) -> None:
        local.parent.mkdir(parents=True, exist_ok=True)
        r = _run(self.prefix + ["pull", remote, str(local)], timeout=timeout)
        if r.returncode != 0 or not local.exists() or local.stat().st_size == 0:
            msg = (r.stdout + r.stderr).decode("utf-8", "replace")
            raise AdbError(f"adb pull failed for {remote}: {msg.strip()}")


def pm_path(dev: Device, package: str) -> str | None:
    r = dev.shell(["pm", "path", package], timeout=30)
    lines = [ln[len("package:"):].strip() for ln in r.stdout.decode("utf-8", "replace").splitlines() if ln.startswith("package:")]
    if not lines:
        return None
    # Prefer base.apk if it is a split-ish set; otherwise first.
    for p in lines:
        if p.endswith("/base.apk"):
            return p
    return lines[0]


def first_existing(dev: Device, candidates: list[str]) -> str | None:
    quoted = " ".join(shlex.quote(p) for p in candidates)
    script = f"for p in {quoted}; do [ -f \"$p\" ] && echo \"$p\"; done"
    r = dev.root_shell(script, timeout=30)
    for ln in r.stdout.decode("utf-8", "replace").splitlines():
        ln = ln.strip()
        if ln.startswith("/"):
            return ln
    return None


def copy_from_device(dev: Device, remote: str, dest: pathlib.Path) -> None:
    """Copy via root staging + adb pull; removes its own staging file afterwards."""
    tmp = "/data/local/tmp/gmsfix-extract-" + dest.stem + ".apk"
    script = f"mkdir -p /data/local/tmp; cp {shlex.quote(remote)} {shlex.quote(tmp)} && chmod 0644 {shlex.quote(tmp)} && echo GMSFIX_COPY_OK"
    r = dev.root_shell(script, timeout=180)
    out = r.stdout.decode("utf-8", "replace")
    err = r.stderr.decode("utf-8", "replace")
    if "GMSFIX_COPY_OK" not in out:
        err = (out + err).strip()[:500]
        raise AdbError(f"root copy failed for {remote}: {err or 'su denied or path unreadable'}")
    try:
        dev.pull(tmp, dest)
    finally:
        try:
            dev.root_shell("rm -f " + shlex.quote(tmp), timeout=30)
        except AdbError:
            pass


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while c := f.read(4 * 1024 * 1024):
            h.update(c)
    return h.hexdigest()


def extract(adb: str, serial: str | None, inputs_dir: pathlib.Path, quiet: bool = False) -> dict[str, pathlib.Path]:
    dev = Device(adb, serial)
    inputs_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, pathlib.Path] = {}
    notes: dict[str, str] = {}
    for key, pkg in PACKAGES.items():
        remote = pm_path(dev, pkg)
        if remote:
            notes[key] = f"pm path {pkg} -> {remote}"
        else:
            remote = first_existing(dev, CANDIDATES[key])
            if remote:
                notes[key] = f"pm path empty; found on filesystem -> {remote}"
        if not remote:
            raise AdbError(f"cannot locate {key}: package {pkg} not registered and none of these exist: {CANDIDATES[key]}")
        dest = inputs_dir / OUTPUT_NAMES[key]
        if not quiet:
            print(f"[extract] {key}: {remote}")
        copy_from_device(dev, remote, dest)
        result[key] = dest
    remote = first_existing(dev, CANDIDATES["extshared"])
    if not remote:
        raise AdbError("cannot locate ExtShared.apk in " + ", ".join(CANDIDATES["extshared"]))
    if not quiet:
        print(f"[extract] extshared: {remote}")
    dest = inputs_dir / OUTPUT_NAMES["extshared"]
    copy_from_device(dev, remote, dest)
    result["extshared"] = dest
    if not quiet:
        print(f"[extract] device={dev.serial}; extracted to {inputs_dir.resolve()}")
        for k, p in result.items():
            print(f"  {p.name}: {p.stat().st_size} bytes sha256={sha256(p)[:16]}...  ({notes.get(k, 'filesystem')})")
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--adb", default=shutil.which("adb") or "adb", help="adb executable (default from PATH)")
    ap.add_argument("--serial", help="adb serial if several devices are connected")
    ap.add_argument("--inputs-dir", type=pathlib.Path, default=pathlib.Path("inputs"))
    args = ap.parse_args()
    try:
        extract(args.adb, args.serial, args.inputs_dir)
    except AdbError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
