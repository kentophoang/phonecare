#!/usr/bin/env python3
"""Sinh icon PhoneCare (PNG + multi-size ICO) hoàn toàn bằng Python stdlib."""

from __future__ import annotations

import math
from pathlib import Path
import struct
import zlib


ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

# Màu logo PhoneCare (Blue badge + Emerald heartbeat pulse)
BADGE_COLOR = (37, 99, 235, 255)      # #2563EB
BADGE_TOP = (59, 130, 246, 255)       # #3B82F6 (subtle top gradient)
PULSE_COLOR = (110, 231, 183, 255)    # #6EE7B7

# Các đoạn thẳng của đường nhịp tim (tọa độ chuẩn hóa 0..1)
PULSE_POINTS: list[tuple[float, float]] = [
    (0.14, 0.56),
    (0.30, 0.56),
    (0.42, 0.27),
    (0.56, 0.74),
    (0.68, 0.44),
    (0.77, 0.56),
    (0.86, 0.56),
]


def _dist_to_segment(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    cx, cy = ax + t * dx, ay + t * dy
    return math.hypot(px - cx, py - cy)


def _rounded_rect_sdf(px: float, py: float, half: float, radius: float) -> float:
    qx = abs(px - 0.5) - (half - radius)
    qy = abs(py - 0.5) - (half - radius)
    return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - radius


def _blend(dst: tuple[int, int, int, int], src: tuple[int, int, int, int], cov: float) -> tuple[int, int, int, int]:
    a = max(0.0, min(1.0, cov)) * (src[3] / 255.0)
    da = dst[3] / 255.0
    out_a = a + da * (1.0 - a)
    if out_a <= 1e-6:
        return (0, 0, 0, 0)
    r = int(round((src[0] * a + dst[0] * da * (1.0 - a)) / out_a))
    g = int(round((src[1] * a + dst[1] * da * (1.0 - a)) / out_a))
    b = int(round((src[2] * a + dst[2] * da * (1.0 - a)) / out_a))
    return (r, g, b, int(round(out_a * 255)))


def render_png(size: int) -> bytes:
    """Render ảnh PNG RGBA vuông kích thước size x size có khử răng cưa."""
    raw = bytearray()
    aa = 1.4 / size
    line_half = 0.042
    for y in range(size):
        raw.append(0)  # PNG filter type None
        py = (y + 0.5) / size
        # Gradient dọc nhẹ cho nền xanh
        t = py
        bg_rgb = (
            int(round(BADGE_TOP[0] * (1 - t) + BADGE_COLOR[0] * t)),
            int(round(BADGE_TOP[1] * (1 - t) + BADGE_COLOR[1] * t)),
            int(round(BADGE_TOP[2] * (1 - t) + BADGE_COLOR[2] * t)),
            255,
        )
        for x in range(size):
            px = (x + 0.5) / size
            sdf = _rounded_rect_sdf(px, py, half=0.46, radius=0.19)
            badge_cov = max(0.0, min(1.0, 0.5 - sdf / aa))
            pix = _blend((0, 0, 0, 0), bg_rgb, badge_cov)

            if badge_cov > 0.0:
                min_d = 999.0
                for i in range(len(PULSE_POINTS) - 1):
                    ax, ay = PULSE_POINTS[i]
                    bx, by = PULSE_POINTS[i + 1]
                    d = _dist_to_segment(px, py, ax, ay, bx, by)
                    if d < min_d:
                        min_d = d
                pulse_cov = max(0.0, min(1.0, 0.5 - (min_d - line_half) / aa))
                if pulse_cov > 0.0:
                    pix = _blend(pix, PULSE_COLOR, pulse_cov * badge_cov)

            raw.extend(pix)

    def chunk(ctype: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def build_ico(sizes: tuple[int, ...] = (16, 32, 48, 64, 128, 256)) -> bytes:
    """Đóng gói nhiều ảnh PNG vào định dạng Windows .ico (hỗ trợ từ Windows Vista trở lên)."""
    pngs = [(s, render_png(s)) for s in sizes]
    header = struct.pack("<HHH", 0, 1, len(pngs))
    entries = bytearray()
    payload = bytearray()
    offset = 6 + 16 * len(pngs)
    for size, data in pngs:
        dim = 0 if size >= 256 else size
        entries.extend(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset))
        payload.extend(data)
        offset += len(data)
    return header + bytes(entries) + bytes(payload)


def main() -> int:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    png_path = ASSETS_DIR / "phonecare.png"
    ico_path = ASSETS_DIR / "phonecare.ico"
    png_path.write_bytes(render_png(256))
    ico_path.write_bytes(build_ico())
    print(f"Generated {png_path} ({png_path.stat().st_size} bytes)")
    print(f"Generated {ico_path} ({ico_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
