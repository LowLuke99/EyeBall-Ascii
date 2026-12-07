"""Square-pixel framebuffer drawn with half blocks: two pixels per terminal cell.

Used by the painted scenes (sunset lake, spider). A frame is a list of pixel rows,
each a list of (r, g, b) tuples; ``PixelScreen`` turns it into canvas cells and
reuses the cells of any row pair that did not change since the last frame.
"""
from __future__ import annotations

import math
from typing import Dict, List, Sequence, Tuple

from .canvas import Canvas
from .color import Palette

RGB = Tuple[int, int, int]
Frame = List[List[RGB]]
HALF = "▀"


def mix(a: Sequence[float], b: Sequence[float], t: float) -> RGB:
    if t <= 0:
        return (int(a[0]), int(a[1]), int(a[2]))
    if t >= 1:
        return (int(b[0]), int(b[1]), int(b[2]))
    return (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t), int(a[2] + (b[2] - a[2]) * t))


def scale(c: Sequence[float], k: float) -> RGB:
    return (min(255, int(c[0] * k)), min(255, int(c[1] * k)), min(255, int(c[2] * k)))


def add(c: Sequence[float], d: Sequence[float], k: float = 1.0) -> RGB:
    return (min(255, int(c[0] + d[0] * k)), min(255, int(c[1] + d[1] * k)), min(255, int(c[2] + d[2] * k)))


def gradient(stops: Sequence[Tuple[float, RGB]], t: float) -> RGB:
    """Piecewise-linear colour ramp; ``stops`` sorted by position."""
    if t <= stops[0][0]:
        return stops[0][1]
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        if t <= p1:
            return mix(c0, c1, (t - p0) / (p1 - p0))
    return stops[-1][1]


def hash01(x: int, y: int, seed: int = 0) -> float:
    """Cheap deterministic per-pixel noise in [0, 1)."""
    n = (x * 374761393 + y * 668265263 + seed * 982451653) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65536.0


def ridge(x: float, seed: int, octaves: int = 4) -> float:
    """1-D fractal noise in roughly [0, 1] for skylines and shorelines."""
    total, amp, freq, norm = 0.0, 1.0, 1.0, 0.0
    for o in range(octaves):
        xi = x * freq
        i = math.floor(xi)
        f = xi - i
        f = f * f * (3 - 2 * f)
        a, b = hash01(i, o, seed), hash01(i + 1, o, seed)
        total += (a + (b - a) * f) * amp
        norm += amp
        amp *= 0.5
        freq *= 2.1
    return total / norm


def put(frame: Frame, x: float, y: float, c: RGB) -> None:
    xi, yi = int(x), int(y)
    if 0 <= yi < len(frame) and 0 <= xi < len(frame[yi]):
        frame[yi][xi] = c


def blend(frame: Frame, x: float, y: float, c: RGB, a: float) -> None:
    xi, yi = int(x), int(y)
    if 0 <= yi < len(frame) and 0 <= xi < len(frame[yi]):
        frame[yi][xi] = mix(frame[yi][xi], c, a)


def line(frame: Frame, x0: float, y0: float, x1: float, y1: float, c: RGB, a: float = 1.0) -> None:
    n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
    for i in range(n + 1):
        t = i / n
        x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
        if a >= 1.0:
            put(frame, x, y, c)
        else:
            blend(frame, x, y, c, a)


def disc(frame: Frame, cx: float, cy: float, r: float, c: RGB) -> None:
    for y in range(int(cy - r), int(cy + r) + 1):
        for x in range(int(cx - r), int(cx + r) + 1):
            if (x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2 <= r * r:
                put(frame, x, y, c)


class PixelScreen:
    """Presents a pixel frame on a canvas, caching unchanged row pairs."""

    def __init__(self) -> None:
        self._cache: Dict[int, tuple] = {}

    def present(self, canvas: Canvas, palette: Palette, frame: Frame) -> None:
        style = palette.style
        for r in range(min(canvas.h, len(frame) // 2)):
            top, bot = frame[2 * r], frame[2 * r + 1]
            hit = self._cache.get(r)
            if hit is not None and hit[2] is palette and hit[0] == top and hit[1] == bot:
                cells = hit[3]
            else:
                cells = [(HALF, style(t, b)) for t, b in zip(top, bot)]
                self._cache[r] = (top[:], bot[:], palette, cells)
            canvas.rows[r][:len(cells)] = cells
