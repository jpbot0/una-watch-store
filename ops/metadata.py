"""Discard artwork metadata without decoding or recompressing any pixels."""
import struct
import zlib


def orientation_only(exif):
    """Copy only the display orientation from TIFF IFD0, never other tags or pointers."""
    tiff = exif.removeprefix(b"Exif\0\0")
    endian = {b"II*\0": "<", b"MM\0*": ">"}.get(tiff[:4])
    if not endian or len(tiff) < 8:
        return b""
    start = struct.unpack_from(endian + "I", tiff, 4)[0]
    if start + 2 > len(tiff):
        return b""
    count = struct.unpack_from(endian + "H", tiff, start)[0]
    if start + 2 + count * 12 > len(tiff):
        return b""
    for i in range(count):
        tag, kind, size, value = struct.unpack_from(endian + "HHIH", tiff, start + 2 + i * 12)
        if (tag, kind, size) == (274, 3, 1) and 2 <= value <= 8:
            return b"II*\0" + struct.pack("<IHHHIHxxI", 8, 1, 274, 3, 1, value, 0)
    return b""


def clean_png(blob):
    out = bytearray(blob[:8])
    offset = 8
    while offset < len(blob):
        length, kind = struct.unpack_from(">I4s", blob, offset)
        end = offset + 12 + length
        if kind == b"eXIf":
            orientation = orientation_only(blob[offset+8:end-4])
            if orientation:
                out += struct.pack(">I", len(orientation)) + kind + orientation
                out += struct.pack(">I", zlib.crc32(kind + orientation))
        elif kind not in (b"tEXt", b"zTXt", b"iTXt"):
            out += blob[offset:end]
        offset = end
    return bytes(out)


def clean_jpeg(blob):
    out = bytearray(blob[:2])
    offset = 2
    while offset < len(blob):
        kind, size = struct.unpack_from(">HH", blob, offset)
        if kind == 0xffda:  # Start of scan. Keep the compressed stream intact.
            out += blob[offset:]
            break
        end = offset + size + 2
        if kind == 0xffe1:  # EXIF or XMP
            orientation = orientation_only(blob[offset+4:end])
            if orientation:
                out += struct.pack(">HH", kind, len(orientation) + 8) + b"Exif\0\0" + orientation
        elif kind not in (0xffed, 0xfffe):  # IPTC and comments
            out += blob[offset:end]
        offset = end
    return bytes(out)


def clean_webp(blob):
    out = bytearray(blob[:12])
    offset = 12
    has_exif = False
    while offset < len(blob):
        kind, size = struct.unpack_from("<4sI", blob, offset)
        end = offset + 8 + size + (size & 1)
        if end > len(blob):
            raise ValueError("Incomplete WebP chunk")
        if kind == b"EXIF":
            orientation = orientation_only(blob[offset+8:offset+8+size])
            if orientation:
                out += kind + struct.pack("<I", len(orientation)) + orientation
                has_exif = True
        elif kind != b"XMP ":
            out += blob[offset:end]
        offset = end
    if out[12:16] == b"VP8X":
        out[20] = (out[20] & ~0x0c) | (0x08 if has_exif else 0)
    struct.pack_into("<I", out, 4, len(out) - 8)
    return bytes(out)


CLEANERS = {"png": clean_png, "jpg": clean_jpeg, "webp": clean_webp}
