import hashlib
import pathlib
import re
import shutil
import zipfile
import xml.etree.ElementTree as ET

root = pathlib.Path(__file__).resolve().parent
src = root / "v5_module"
out = root / "v6_module"
out_zip = root / "gmsfix-v6.zip"

ADD = [
    "android.permission.INSTALL_LOCATION_PROVIDER",
    "android.permission.PACKET_KEEPALIVE_OFFLOAD",
    "android.permission.LOG_COMPAT_CHANGE",
    "android.permission.READ_COMPAT_CHANGE_CONFIG",
    "android.permission.SATELLITE_COMMUNICATION",
]

if out.exists():
    shutil.rmtree(out)
shutil.copytree(src, out)

xml_rel = "system/etc/permissions/privapp-permissions-gms-international-product.xml"
xml_rel2 = "system/product/etc/permissions/privapp-permissions-gms-international-product.xml"
pat = re.compile(r'(<privapp-permissions package="com\.google\.android\.gms">)(.*?)(</privapp-permissions>)', re.S)

def patch_xml(rel):
    p = out / rel
    txt = p.read_bytes().decode("utf-8")
    m = pat.search(txt)
    assert m, rel
    body = m.group(2)
    added = []
    for perm in ADD:
        needle = f'<permission name="{perm}"/>'
        if needle not in body:
            body += f'        <permission name="{perm}"/>\n'
            added.append(perm)
    new_txt = txt[:m.start()] + m.group(1) + body + m.group(3) + txt[m.end():]
    ET.fromstring(new_txt)
    p.write_bytes(new_txt.encode("utf-8"))
    print(rel, "added", len(added), "gms permission entries now", body.count("<permission "))
    return added

a = patch_xml(xml_rel)
b = patch_xml(xml_rel2)
assert a == ADD and b == ADD

module_prop = "\n".join([
    "id=gmsfix-v6",
    "name=GMS Core Clean Fix",
    "version=6.0",
    "versionCode=6",
    "author=dsh-local",
    "description=CN build; GmsCore + renamed ExtShared provider; GMS 26.50 privileged allowlist completed; patched GSF; system_file SELinux contexts; boot guard",
]) + "\n"
(out / "module.prop").write_bytes(module_prop.encode("utf-8"))

readme = """GMS Core Clean Fix (gmsfix-v6)

v6 = v5 + five missing privileged permissions for newer GMS 26.50.31.

Proof from v5 boot (v5-boot-log.txt):
- GSF was scanned from /system_ext/priv-app/GoogleServicesFramework (certs collected, no failure).
- android.ext.shared was skipped, but renamed provider com.miui.ext.shared.helper was scanned;
  no more "Missing required shared library:android.ext.shared".
- Only fatal left: Signature|privileged permissions not in privapp-permissions allowlist for
  com.google.android.gms (/product/priv-app/GmsCore):
  INSTALL_LOCATION_PROVIDER, PACKET_KEEPALIVE_OFFLOAD, LOG_COMPAT_CHANGE,
  READ_COMPAT_CHANGE_CONFIG, SATELLITE_COMMUNICATION.
Added exactly those five to the GMS entry in both product allowlist copies.

Kept from v5:
- No global spoof; ro.product.mod_device stays sunstone.
- ExtSharedHelper.apk = MIUI's ExtShared with package renamed to com.miui.ext.shared.helper,
  still declaring library android.ext.shared; original APK signing block preserved.
- GmsCore 26.50.31, Phonesky 54.2.12-31 clean from phone data apps.
- GSF 14 patched androidx -> androidX, Google cert/signing block preserved.
- Module's system tree must be SELinux-labeled u:object_r:system_file:s0.
- Boot guard: post-fs-data.sh disables module for next boot if a second attempt starts;
  service.sh clears count after boot_completed.
- HtmlViewer untouched; no bind mounts.
"""
(out / "README.txt").write_bytes(readme.encode("utf-8"))

for marker in ("disable", "remove"):
    if (out / marker).exists():
        raise SystemExit(f"unexpected marker: {marker}")
for apk in sorted(out.rglob("*.apk")):
    with zipfile.ZipFile(apk) as z:
        bad = z.testzip()
    if bad is not None:
        raise SystemExit(f"BAD APK: {apk} -> {bad}")
print((out / "system.prop").read_text(encoding="utf-8"))

if out_zip.exists():
    out_zip.unlink()
files = [p for p in sorted(out.rglob("*")) if p.is_file()]
with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as z:
    for p in files:
        rel = p.relative_to(out).as_posix()
        method = zipfile.ZIP_STORED if p.suffix in (".apk", ".png", ".jar") else zipfile.ZIP_DEFLATED
        z.write(p, rel, compress_type=method)
with zipfile.ZipFile(out_zip) as z:
    bad = z.testzip()
    if bad is not None:
        raise SystemExit(f"BAD module zip: {bad}")
    print("ZIP OK", out_zip.stat().st_size, "bytes", len(z.infolist()), "entries")
print("sha256", hashlib.sha256(out_zip.read_bytes()).hexdigest())
