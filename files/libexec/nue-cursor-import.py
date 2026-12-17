"""import a user-supplied win-95-98.zip as Xcursor files without extracting the archive."""

import struct
import tempfile
from pathlib import Path
from zipfile import BadZipFile, ZipFile


WIN95 = {
    "arrow": "arrow.cur", "help": "help_win95.cur", "text": "Beam.cur",
    "wait": "Cursor_3.cur", "crosshair": "Cursor_4.cur", "center_ptr": "Cursor_5.cur",
    "nwse": "Cursor_6.cur", "nesw": "Cursor_7.cur", "ew": "Cursor_8.cur",
    "ns": "Cursor_9.cur", "move": "Cursor_10.cur", "no": "Cursor_11.cur",
    "pencil": "Cursor_14.cur", "hand": "Cursor_15.cur", "progress": "Cursor_17.cur",
}
MAX_ARCHIVE = 1024 * 1024


def decode_cur(data):
    """decode one paletted Windows cursor and preserve its original hotspot."""
    if len(data) < 62 or struct.unpack_from("<3H", data) != (0, 2, 1):
        raise ValueError("expected one Windows .cur image")
    width, height, _, _, hot_x, hot_y, length, offset = struct.unpack_from("<4BHHII", data, 6)
    end = offset + length
    if not (1 <= width <= 64 and 1 <= height <= 64 and hot_x < width and hot_y < height
            and 22 <= offset <= end - 40 and end <= len(data)):
        raise ValueError("invalid cursor dimensions, hotspot or offset")
    header, bmp_width, bmp_height, planes, bits, compression, _, _, _, used, _ = \
        struct.unpack_from("<IiiHHIIiiII", data, offset)
    if (header, bmp_width, bmp_height, planes, compression) != (40, width, height * 2, 1, 0) or bits not in (1, 4):
        raise ValueError("expected an uncompressed monochrome or 16-color cursor")
    colors = used or 1 << bits
    palette = offset + header
    xor = palette + 4 * colors
    stride = (width * bits + 31) // 32 * 4
    mask_stride = (width + 31) // 32 * 4
    mask = xor + height * stride
    if colors > 1 << bits or mask + height * mask_stride > end:
        raise ValueError("truncated cursor pixels")
    grid = [[0] * width for _ in range(height)]
    inverted = []
    for y, row in enumerate(grid):
        source_y = height - 1 - y
        for x in range(width):
            pixel = data[xor + source_y * stride + x * bits // 8]
            index = (pixel >> (8 - bits - x * bits % 8)) & ((1 << bits) - 1)
            if index >= colors:
                raise ValueError("cursor pixel uses a missing palette color")
            color = int.from_bytes(data[palette + index * 4:palette + index * 4 + 3], "little")
            masked = data[mask + source_y * mask_stride + x // 8] & (128 >> (x % 8))
            if not masked:
                row[x] = 0xff000000 | color
            elif color:
                # Xcursor has no invert operation. Use black with a white outline.
                row[x] = 0xff000000
                inverted.append((x, y))
    for x, y in inverted:
        for ny in range(max(0, y - 1), min(height, y + 2)):
            for nx in range(max(0, x - 1), min(width, x + 2)):
                if not grid[ny][nx]:
                    grid[ny][nx] = 0xffffffff
    return grid, hot_x, hot_y


def install_win95(archive, target, aliases, encode):
    """write a personal theme after validating every expected cursor."""
    if target.exists() or target.is_symlink():
        raise ValueError(f"cursor theme already exists: {target}")
    if not archive.is_file() or archive.stat().st_size > MAX_ARCHIVE:
        raise ValueError("expected a local win-95-98.zip under 1 MiB")
    try:
        with ZipFile(archive) as source:
            names = source.namelist()
            files = {}
            for role, name in WIN95.items():
                if names.count(name) != 1 or source.getinfo(name).file_size > 32768:
                    raise ValueError(f"expected one small {name} in the zip")
                files[role] = encode(*decode_cur(source.read(name)))
    except (BadZipFile, RuntimeError, NotImplementedError) as error:
        raise ValueError(f"cannot read cursor zip: {error}") from error
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".win95-", dir=target.parent) as scratch:
        theme = Path(scratch) / "theme"
        cursors = theme / "cursors"
        cursors.mkdir(parents=True)
        for role, image in files.items():
            (cursors / role).write_bytes(image)
            for alias in aliases.get(role, ()):
                if role != "wait" or alias not in ("progress", "left_ptr_watch"):
                    (cursors / alias).symlink_to(role)
        (cursors / "left_ptr_watch").symlink_to("progress")
        (theme / "index.theme").write_text("[Icon Theme]\nName=win95\nInherits=nue\n", encoding="utf-8")
        theme.rename(target)
