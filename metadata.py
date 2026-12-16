"""Removing metadata (location, camera, dates, descriptions) from images without encoding them again."""
import zlib

from PIL import Image

ORIENTATION = 0x0112
# parts of a PNG that affect how it looks; everything else is dropped
PNG_KEPT = {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"iCCP", b"cICP", b"mDCV", b"cLLI",
            b"sBIT", b"bKGD", b"pHYs", b"acTL", b"fcTL", b"fdAT"}
WEBP_KEPT = {b"VP8 ", b"VP8L", b"VP8X", b"ALPH", b"ANIM", b"ANMF", b"ICCP"}
EMPTY_TIFF = b"II*\0\x08\0\0\0\0\0\0\0\0\0"  # valid Exif without a single tag


def clean(src, dst):
    """Returns False if the format is not supported."""
    with Image.open(src) as im:
        kind = im.format
        turn = im.getexif().get(ORIENTATION, 1)
    exif = b""
    if turn != 1:  # without it the photo would be shown on its side
        tags = Image.Exif()
        tags[ORIENTATION] = turn
        exif = tags.tobytes().removeprefix(b"Exif\0\0")
    data = src.read_bytes()
    if kind in ("JPEG", "MPO"):
        data = jpeg(data, exif)
    elif kind == "PNG":
        data = png(data, exif)
    elif kind == "WEBP":
        data = webp(data, exif)
    elif kind in ("HEIF", "AVIF"):
        data = heif(data)
    else:
        return False
    dst.write_bytes(data)
    with Image.open(dst) as im:  # nothing is promised without checking the result
        im.load()
        if set(im.getexif()) - {ORIENTATION} or (im.info.get("xmp") or b"").strip():
            raise ValueError("metadata left")
    return True


def jpeg(data, exif):
    out, i = [data[:2]], 2
    if exif:
        out.append(b"\xff\xe1" + (len(exif) + 8).to_bytes(2, "big") + b"Exif\0\0" + exif)
    while True:
        if data[i] != 0xFF:
            raise ValueError("damaged JPEG")
        marker = data[i + 1]
        if marker == 0xFF:  # padding
            i += 1
            continue
        if marker == 0xD9:  # what follows the end is another image, e.g. a preview with its own metadata
            return b"".join([*out, b"\xff\xd9"])
        end = i + 2 + int.from_bytes(data[i + 2:i + 4], "big")
        body = data[i + 4:end]
        if marker == 0xDA:  # the scan lasts until the next marker other than an escaped byte or a restart
            end = data.index(b"\xff", end)
            while data[end + 1] == 0 or 0xD0 <= data[end + 1] <= 0xD7:
                end = data.index(b"\xff", end + 2)
        # JFIF, color profile and Adobe's color transform affect the picture, other application data and comments do not
        if not (0xE0 <= marker <= 0xEF or marker == 0xFE) or body.startswith((b"JFIF\0", b"ICC_PROFILE\0", b"Adobe")):
            out.append(data[i:end])
        i = end


def png(data, exif):
    out, i = [data[:8]], 8
    while i < len(data):
        end = i + 12 + int.from_bytes(data[i:i + 4], "big")
        kind = data[i + 4:i + 8]
        if kind in PNG_KEPT:
            out.append(data[i:end])
        if kind == b"IHDR" and exif:
            out.append(len(exif).to_bytes(4, "big") + b"eXIf" + exif + zlib.crc32(b"eXIf" + exif).to_bytes(4, "big"))
        if kind == b"IEND":
            break
        i = end
    return b"".join(out)


def webp(data, exif):
    out, i = [], 12
    while i + 8 <= len(data):
        size = int.from_bytes(data[i + 4:i + 8], "little")
        end = i + 8 + size + size % 2
        kind, part = data[i:i + 4], data[i:end]
        if kind == b"VP8X":  # its flags say whether Exif (8) and XMP (4) follow
            part = part[:8] + bytes([part[8] & ~12 | (8 if exif else 0)]) + part[9:]
        if kind in WEBP_KEPT:
            out.append(part)
        i = end
    if exif:
        out.append(b"EXIF" + len(exif).to_bytes(4, "little") + exif + b"\0" * (len(exif) % 2))
    body = b"WEBP" + b"".join(out)
    return b"RIFF" + len(body).to_bytes(4, "little") + body


def boxes(data, start, end):
    """[(type, start of the contents, end)]"""
    found = []
    while start + 8 <= end:
        size, head = int.from_bytes(data[start:start + 4], "big"), 8
        if size == 1:
            size, head = int.from_bytes(data[start + 8:start + 16], "big"), 16
        size = size or end - start  # 0: up to the end
        if size < head:
            raise ValueError("damaged file")
        found.append((bytes(data[start + 4:start + 8]), start + head, start + size))
        start += size
    return found


def heif(data):
    """HEIC and AVIF refer to their contents by position, so metadata is blanked in place. Rotation is stored elsewhere."""
    data, i = bytearray(data), 0

    def number(size):
        nonlocal i
        i += size
        return int.from_bytes(data[i - size:i], "big")

    top = {kind: (start, end) for kind, start, end in boxes(data, 0, len(data))}
    start, end = top[b"meta"]
    meta = {kind: (start, end) for kind, start, end in boxes(data, start + 4, end)}
    start, end = meta[b"iinf"]
    private = {}
    for _, start, _ in boxes(data, start + (8 if data[start] else 6), end):
        i, wide = start + 4, data[start] == 3
        item = number(4 if wide else 2)
        private[item] = bytes(data[i + 2:i + 6])
    private = {item: kind for item, kind in private.items() if kind in (b"Exif", b"mime")}  # mime: XMP
    i = meta[b"iloc"][0]
    version = number(4) >> 24
    sizes = number(2)
    offset_size, length_size, base_size, index_size = (sizes >> shift & 15 for shift in (12, 8, 4, 0))
    for _ in range(number(4 if version == 2 else 2)):
        item = number(4 if version == 2 else 2)
        inside = number(2) & 15 if version else 0  # 1: the position counts from the start of "idat"
        number(2)
        base = number(base_size)
        for part in range(number(2)):
            if version:
                number(index_size)
            at, length = base + number(offset_size), number(length_size)
            if item not in private:
                continue
            if inside > 1 or not length:
                raise ValueError("unknown layout")
            at += meta[b"idat"][0] if inside else 0
            if at + length > len(data):
                raise ValueError("damaged file")
            blank = b" " * length if private[item] == b"mime" else b"\0" * length
            if private[item] == b"Exif" and not part and length >= 4 + len(EMPTY_TIFF):
                blank = (b"\0" * 4 + EMPTY_TIFF).ljust(length, b"\0")
            data[at:at + length] = blank
    return data
