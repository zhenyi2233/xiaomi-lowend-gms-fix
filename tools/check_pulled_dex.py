import pathlib, struct, zipfile, zlib, hashlib
root = pathlib.Path(__file__).resolve().parent
for rel in ("device-apks/gms-data.apk", "device-apks/vending-data.apk", "device-apks/GSF_v14_patched.apk"):
    path = root / rel
    print("=====", rel, path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest()[:16])
    with zipfile.ZipFile(path) as z:
        dex_names = [n for n in z.namelist() if n.endswith(".dex") and "/" not in n]
        for n in dex_names:
            data = z.read(n)
            stored = struct.unpack_from("<I", data, 8)[0] if len(data) >= 12 else 0
            calc = zlib.adler32(data[12:]) & 0xffffffff if data[:4] == b"dex\n" else 0
            print("  ", n, len(data), "magic", data[:4], "adler_ok", stored == calc, hex(stored), hex(calc))
    with zipfile.ZipFile(path) as z:
        print("   first 6 entry offsets:", [(i.filename, i.header_offset, i.compress_type) for i in z.infolist()[:6]])
        print("   testzip", z.testzip())
        if "AndroidManifest.xml" in z.namelist():
            pass
