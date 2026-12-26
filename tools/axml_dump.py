import pathlib
import struct
import sys
import zipfile

path = pathlib.Path(sys.argv[1])
with zipfile.ZipFile(path) as z:
    data = z.read("AndroidManifest.xml")

print("size", len(data), "magic", hex(struct.unpack_from("<H", data, 0)[0]), "headerSize", struct.unpack_from("<H", data, 2)[0])

pos = struct.unpack_from("<H", data, 2)[0]
strings = []
while pos < len(data):
    ctype, hsize, csize = struct.unpack_from("<HHI", data, pos)
    extra = ""
    if ctype == 1:
        scount, styleCount, flags, stringsStart, stylesStart = struct.unpack_from("<IIIII", data, pos + 8)
        utf8 = bool(flags & 0x100)
        extra = f" stringCount={scount} styleCount={styleCount} flags={hex(flags)} utf8={utf8} stringsStart={stringsStart} stylesStart={stylesStart}"
        offsets_pos = pos + hsize
        raw_offsets = [struct.unpack_from("<I", data, offsets_pos + i * 4)[0] for i in range(scount)]
        for o in raw_offsets:
            p = pos + stringsStart + o
            if utf8:
                # utf16 len
                n = data[p]; p += 1
                if n & 0x80:
                    n = ((n & 0x7f) << 8) | data[p]; p += 1
                m = data[p]; p += 1
                if m & 0x80:
                    m = ((m & 0x7f) << 8) | data[p]; p += 1
                s = data[p:p+m].decode("utf-8", "replace")
            else:
                n = struct.unpack_from("<H", data, p)[0]; p += 2
                if n & 0x8000:
                    n = ((n & 0x7fff) << 16) | struct.unpack_from("<H", data, p)[0]; p += 2
                s = data[p:p+n*2].decode("utf-16le", "replace")
            strings.append(s)
    print(f"chunk @{pos} type={hex(ctype)} header={hsize} size={csize}{extra}")
    if ctype == 0x102:
        ns, name = struct.unpack_from("<II", data, pos + 16)
        attr_start, attr_size, attr_count, id_index, class_index, style_index = struct.unpack_from("<HHHHHH", data, pos + 24)
        print(f"  START ns={strings[ns] if ns != 0xffffffff else ''} name={strings[name] if name != 0xffffffff else ''} attrs@{attr_start} size={attr_size} count={attr_count}")
        base = pos + 16 + attr_start
        for i in range(attr_count):
            a = base + i * attr_size
            ans, aname, raw, vsize, res0, dtype, vdata = struct.unpack_from("<IIIHBBI", data, a)
            print(f"    attr ns={strings[ans] if ans != 0xffffffff else ''} name={strings[aname]} raw={raw}:{strings[raw] if raw != 0xffffffff else ''} type={hex(dtype)} data={vdata} -> {strings[vdata] if dtype == 3 and vdata < len(strings) else ''}")
    elif ctype == 0x100:
        print("  STYLE?")
    pos += csize
print("STRINGS:")
for i, s in enumerate(strings):
    print(i, repr(s))
