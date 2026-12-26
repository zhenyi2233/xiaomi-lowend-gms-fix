"""Build a renamed clone of MIUI's ExtShared that still provides android.ext.shared.

MIUI CN ignores the package named android.ext.shared whenever a GmsCore directory exists,
but Android 14 requires the android.ext.shared shared library. This clone keeps the
<library android:name="android.ext.shared"> declaration, changes only the APK's package
name, recompresses the APK and re-attaches the original APK Signing Block so system scan
can still collect the original certificates.
"""
import io
import pathlib
import struct
import zipfile

root = pathlib.Path(__file__).resolve().parent
src_apk = root / "ExtShared-original.apk"
out_apk = root / "ExtSharedRenamed.apk"
NEW_PACKAGE = "com.miui.ext.shared.helper"

orig = src_apk.read_bytes()
with zipfile.ZipFile(src_apk) as z:
    manifest = z.read("AndroidManifest.xml")


def parse_pool(data):
    pos = 8
    ctype, hsize, csize = struct.unpack_from("<HHI", data, pos)
    assert ctype == 1
    scount, style_count, flags, strings_start, styles_start = struct.unpack_from("<IIIII", data, pos + 8)
    assert style_count == 0 and flags == 0
    offsets = [struct.unpack_from("<I", data, pos + hsize + i * 4)[0] for i in range(scount)]
    strings = []
    for o in offsets:
        p = pos + strings_start + o
        n = struct.unpack_from("<H", data, p)[0]
        p += 2
        strings.append(data[p:p + n * 2].decode("utf-16le"))
    return pos, hsize, csize, scount, strings


def encode_utf16_pool_string(s):
    raw = s.encode("utf-16le")
    n = len(s)
    if n > 0x7FFF:
        raise ValueError("unexpected long string")
    return struct.pack("<H", n) + raw + b"\x00\x00"


pos, hsize, csize, scount, strings = parse_pool(manifest)
assert strings.count(NEW_PACKAGE) == 0
new_strings = strings + [NEW_PACKAGE]
new_index = len(strings)
pool_start = pos
header_size = 28
strings_start = header_size + 4 * len(new_strings)
data = b"".join(encode_utf16_pool_string(s) for s in new_strings)
padding = (-len(data)) % 4
data_padded = data + b"\x00" * padding
pool_size = strings_start + len(data_padded)
pool = struct.pack("<HHI", 1, header_size, pool_size)
pool += struct.pack("<IIIII", len(new_strings), 0, 0, strings_start, 0)
offsets = []
cur = 0
for s in new_strings:
    offsets.append(cur)
    cur += len(encode_utf16_pool_string(s))
assert cur == len(data)
pool += b"".join(struct.pack("<I", o) for o in offsets) + data_padded
assert len(pool) == pool_size
new_manifest = bytearray(manifest[:pool_start] + pool + manifest[pos + csize:])
delta = pool_size - csize
# header size field
struct.pack_into("<I", new_manifest, 4, len(new_manifest))

# Locate the manifest start element and its package attribute in the original manifest.
p = pos + csize
pkg_attr_old = None
while p < len(manifest):
    ctype, hs, cs = struct.unpack_from("<HHI", manifest, p)
    if ctype == 0x102:
        ns, name = struct.unpack_from("<II", manifest, p + 16)
        if strings[name] == "manifest":
            attr_start, attr_size, attr_count = struct.unpack_from("<HHH", manifest, p + 24)
            base = p + 16 + attr_start
            for i in range(attr_count):
                a = base + i * attr_size
                ans, aname, raw = struct.unpack_from("<III", manifest, a)
                if strings[aname] == "package":
                    pkg_attr_old = a
                    break
    p += cs
assert pkg_attr_old is not None
pkg_attr_new = pkg_attr_old + delta
assert struct.unpack_from("<I", new_manifest, pkg_attr_new + 8)[0] == 15
assert struct.unpack_from("<I", new_manifest, pkg_attr_new + 16)[0] == 15
assert new_manifest[pkg_attr_new + 15] == 3  # TYPE_STRING
struct.pack_into("<I", new_manifest, pkg_attr_new + 8, new_index)
struct.pack_into("<I", new_manifest, pkg_attr_new + 16, new_index)

# Find and save original signing block.
eocd = orig.rfind(b"PK\x05\x06")
assert eocd >= 0
_, _, _, _, _, cd_size, cd_offset, _ = struct.unpack_from("<IHHHHIIH", orig, eocd)
magic = b"APK Sig Block 42"
magic_pos = orig.rfind(magic, 0, cd_offset)
assert magic_pos > 0
footer_size = struct.unpack_from("<Q", orig, magic_pos - 8)[0]
block_size = footer_size + 8
block_start = cd_offset - block_size
assert block_start >= 0
assert struct.unpack_from("<Q", orig, block_start)[0] == footer_size
signing_block = orig[block_start:cd_offset]
print("orig manifest", len(manifest), "new manifest", len(new_manifest), "delta", delta)
print("orig pool", csize, "new pool", pool_size)
print("old package attr", pkg_attr_old, "new", pkg_attr_new, "new string index", new_index)
print("signing block", block_start, len(signing_block), "magic", signing_block[-16:])

# Rebuild zip entries with the modified manifest.
buf = io.BytesIO()
with zipfile.ZipFile(src_apk) as zin, zipfile.ZipFile(buf, "w") as zout:
    for info in zin.infolist():
        data = bytes(new_manifest) if info.filename == "AndroidManifest.xml" else zin.read(info.filename)
        zi = zipfile.ZipInfo(info.filename, info.date_time)
        zi.compress_type = info.compress_type
        zi.external_attr = info.external_attr
        zi.internal_attr = info.internal_attr
        zi.create_system = info.create_system
        zi.flag_bits = info.flag_bits & ~0x08
        zi.extra = b""
        zout.writestr(zi, data)
rebuilt = bytearray(buf.getvalue())
e2 = rebuilt.rfind(b"PK\x05\x06")
assert e2 >= 0
cd_size2, cd_offset2 = struct.unpack_from("<II", rebuilt, e2 + 12)
# Insert APK Signing Block immediately before central directory and fix EOCD offset.
rebuilt[cd_offset2:cd_offset2] = signing_block
struct.pack_into("<I", rebuilt, e2 + len(signing_block) + 16, cd_offset2 + len(signing_block))
out_apk.write_bytes(rebuilt)
print("wrote", out_apk, len(rebuilt))
with zipfile.ZipFile(out_apk) as z:
    assert z.testzip() is None
    assert z.read("AndroidManifest.xml") == bytes(new_manifest)
print("ZIP OK")
