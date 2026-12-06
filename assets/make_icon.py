"""Generate assets/apc40sonar.ico: an 8x5 pad grid in APC40 clip-launch colors."""
import struct
import zlib
from pathlib import Path

BG = (18, 20, 26, 255)
FRAME = (44, 48, 60, 255)
PADS = {
    "off": (40, 44, 54, 255),
    "green": (46, 190, 96, 255),
    "amber": (232, 168, 34, 255),
    "red": (214, 60, 60, 255),
    "blue": (58, 120, 220, 255),
}
PATTERN = [
    ["green", "off", "amber", "off", "green", "off", "red", "off"],
    ["off", "green", "off", "amber", "off", "green", "off", "red"],
    ["green", "green", "amber", "off", "green", "blue", "blue", "off"],
    ["green", "off", "amber", "green", "off", "green", "off", "red"],
    ["off", "green", "off", "off", "amber", "off", "green", "off"],
]

SIZES = (16, 24, 32, 48, 64, 128, 256)


def render(size: int) -> list[list[tuple[int, int, int, int]]]:
    px = [[BG for _ in range(size)] for _ in range(size)]
    s = size - 1
    radius = max(1, size // 8)
    for i in range(size):
        for j in range(size):
            edge = i < 2 or j < 2 or i > s - 2 or j > s - 2
            corner = (min(i, s - i) < radius and min(j, s - j) < radius)
            if corner:
                cx = radius - 0.5
                cy = radius - 0.5
                dx = cx - min(i, s - i) if min(i, s - i) < radius else 0
                dy = cy - min(j, s - j) if min(j, s - j) < radius else 0
                if dx * dx + dy * dy > radius * radius:
                    px[i][j] = (0, 0, 0, 0)
                    continue
            if edge:
                px[i][j] = FRAME

    rows, cols = len(PATTERN), len(PATTERN[0])
    margin = max(2, round(size * 0.11))
    pad_gap = max(1, round(size * 0.03))
    area = size - 2 * margin
    cell = max(1, area // cols)
    grid_w = cell * cols
    grid_h = cell * rows
    left = (size - grid_w) // 2
    top = (size - grid_h) // 2
    pad = max(1, cell - pad_gap)
    pad_r = max(0, pad // 4)
    for r in range(rows):
        for c in range(cols):
            color = PADS[PATTERN[r][c]]
            x0 = left + c * cell
            y0 = top + r * cell
            for yy in range(pad):
                for xx in range(pad):
                    gx, gy = x0 + xx, y0 + yy
                    if gx >= size or gy >= size:
                        continue
                    if pad_r:
                        edx = min(xx, pad - 1 - xx)
                        edy = min(yy, pad - 1 - yy)
                        if edx < pad_r and edy < pad_r:
                            ddx = pad_r - 0.5 - edx
                            ddy = pad_r - 0.5 - edy
                            if ddx * ddx + ddy * ddy > pad_r * pad_r:
                                continue
                    # simple top-light shading
                    shade = 0.85 + 0.15 * (1 - yy / max(1, pad - 1))
                    px[gy][gx] = (int(color[0] * shade), int(color[1] * shade), int(color[2] * shade), 255)
    return px


def png_bytes(px) -> bytes:
    size = len(px)
    raw = bytearray()
    for row in px:
        raw.append(0)
        for r, g, b, a in row:
            raw += bytes((r, g, b, a))

    def chunk(tag, data):
        c = tag + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def main():
    out = Path(__file__).resolve().parent.parent / "assets" / "apc40sonar.ico"
    out.parent.mkdir(parents=True, exist_ok=True)
    pngs = [(s, png_bytes(render(s))) for s in SIZES]
    header = struct.pack("<HHH", 0, 1, len(pngs))
    entries = b""
    offset = 6 + 16 * len(pngs)
    body = b""
    for s, data in pngs:
        dim = 0 if s >= 256 else s
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        body += data
    out.write_bytes(header + entries + body)
    print(f"wrote {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
