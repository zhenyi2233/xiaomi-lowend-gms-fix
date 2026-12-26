"""Small helpers for repacking APKs while keeping their APK Signing Block.

These helpers are intended for modules mounted as privileged system apps on a rooted
device (Android's system-app scan skips full digest verification and only collects
the certificate chain). A modified APK produced here is NOT signed by Google/MIUI and
must NOT be installed as a normal user app.
"""
from __future__ import annotations

import io
import pathlib
import struct
import zipfile
import zlib


def sha256(data: bytes) -> str:
    import hashlib
    return hashlib.sha256(data).hexdigest()


def read_entry(apk: pathlib.Path | str, name: str) -> bytes:
    with zipfile.ZipFile(apk) as z:
        return z.read(name)


def check_zip(apk: pathlib.Path | str) -> None:
    """Raise if the outer ZIP or any entry fails CRC."""
    with zipfile.ZipFile(apk) as z:
        bad = z.testzip()
        if bad is not None:
            raise ValueError(f"bad ZIP entry {bad!r} in {apk}")


def check_dex_adler(apk: pathlib.Path | str) -> list[tuple[str, bool]]:
    """Return [(dex_name, adler_ok)] for root-level *.dex entries.

    A false value means the DEX header checksum does not match its payload; such an
    APK was usually modified after signing or copied incorrectly and must not be used
    as a system app without a clean copy.
    """
    result = []
    with zipfile.ZipFile(apk) as z:
        for name in z.namelist():
            if "/" in name or not name.endswith(".dex"):
                continue
            data = z.read(name)
            stored = struct.unpack_from("<I", data, 8)[0] if len(data) >= 12 else 0
            calc = zlib.adler32(data[12:]) & 0xFFFFFFFF if data[:4] == b"dex\n" else 0
            result.append((name, stored == calc))
    return result


def split_signing_block(data: bytes) -> tuple[bytes, bytes, int]:
    """Return (zip_without_signing_block, signing_block, original_cd_offset)."""
    eocd = data.rfind(b"PK\x05\x06")
    if eocd < 0:
        raise ValueError("EOCD not found")
    _, _, _, _, _, cd_size, cd_offset, _ = struct.unpack_from("<IHHHHIIH", data, eocd)
    magic = b"APK Sig Block 42"
    magic_pos = data.rfind(magic, 0, cd_offset)
    if magic_pos < 0:
        return data, b"", cd_offset
    footer_size = struct.unpack_from("<Q", data, magic_pos - 8)[0]
    block_size = footer_size + 8
    block_start = cd_offset - block_size
    if block_start < 0 or struct.unpack_from("<Q", data, block_start)[0] != footer_size:
        raise ValueError("malformed APK Signing Block")
    return data, data[block_start:cd_offset], cd_offset


def rebuild_apk(src: pathlib.Path | str, dst: pathlib.Path | str,
                replacements: dict[str, bytes]) -> None:
    """Rewrite APK entries with replacements and re-attach the original signing block.

    NOTE: Changing signed content invalidates v1/v2/v3 signatures. The block is kept
    only so platform/system-app scanning can still collect the original certificates.
    """
    src = pathlib.Path(src)
    dst = pathlib.Path(dst)
    original = src.read_bytes()
    check_zip(src)
    _, signing_block, _ = split_signing_block(original)

    out = io.BytesIO()
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(out, "w") as zout:
        zout.comment = zin.comment
        for info in zin.infolist():
            data = replacements.get(info.filename, b"" if info.is_dir() else zin.read(info.filename))
            zi = zipfile.ZipInfo(info.filename, info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zi.internal_attr = info.internal_attr
            zi.create_system = info.create_system
            zi.flag_bits = info.flag_bits & ~0x08
            zi.extra = b""
            zout.writestr(zi, data)

    rebuilt = bytearray(out.getvalue())
    eocd = rebuilt.rfind(b"PK\x05\x06")
    if eocd < 0:
        raise ValueError("rebuilt ZIP has no EOCD")
    cd_size, cd_offset = struct.unpack_from("<II", rebuilt, eocd + 12)
    if signing_block:
        rebuilt[cd_offset:cd_offset] = signing_block
        struct.pack_into("<I", rebuilt, eocd + len(signing_block) + 16, cd_offset + len(signing_block))
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(rebuilt)
    check_zip(dst)


def copy_if_unchanged(src: pathlib.Path | str, dst: pathlib.Path | str) -> None:
    dst = pathlib.Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(pathlib.Path(src).read_bytes())
