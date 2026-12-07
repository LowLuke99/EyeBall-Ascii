"""Dark-fantasy atmosphere: blood-red fog, rising embers, a rune circle and a heartbeat."""
from __future__ import annotations

import math
import random
from typing import List, Sequence, Tuple

from .canvas import Canvas
from .color import Palette

RUNES = "ΨΩΔΞΣΦЖЯБДЛ†‡§¤"
FOG_REFRESH = 0.12  # seconds between fog recomputations (it drifts slowly)
Zone = Tuple[float, float, float, float]  # cx, cy, rx, ry: fog is cleared inside these ellipses


def heartbeat(t: float, rage: float = 0.0) -> float:
    """Lub-dub pulse in 0..1; the heart races when the eye is enraged."""
    period = 1.25 - 0.55 * min(1.0, rage)
    ph = (t % period) / period
    return min(1.0, math.exp(-((ph - 0.05) / 0.045) ** 2) + 0.55 * math.exp(-((ph - 0.24) / 0.05) ** 2))


class Ember:
    __slots__ = ("x", "y", "vx", "vy", "age", "life")

    def __init__(self, x: float, y: float, rng: random.Random) -> None:
        self.x, self.y = x, y
        self.vx, self.vy = rng.uniform(-1.5, 1.5), -rng.uniform(2.5, 7.0)
        self.age, self.life = 0.0, rng.uniform(2.0, 5.5)


class Atmosphere:
    def __init__(self, seed: int = 7) -> None:
        self.rng = random.Random(seed)
        self.embers: List[Ember] = []
        self.fog_rgb: List[List[Tuple[int, int, int]]] = []
        self._fog_rows: List[list] = []
        self._fog_t = -1.0
        self._fog_key = None
        self.pulse = 0.0

    # -- simulation --------------------------------------------------------------
    def update(self, dt: float, t: float, cols: int, rows: int, rage: float) -> None:
        self.pulse = heartbeat(t, rage)
        want = max(8, cols // 3)
        if len(self.embers) < want and self.rng.random() < dt * want * 0.6:
            self.embers.append(Ember(self.rng.uniform(0, cols), rows + self.rng.uniform(0, 2), self.rng))
        for e in self.embers:
            e.age += dt
            e.x += (e.vx + math.sin(e.age * 2.3 + e.y * 0.2) * 1.8) * dt
            e.y += e.vy * dt
        self.embers = [e for e in self.embers if e.age < e.life and e.y > -1 and 0 <= e.x < cols]

    # -- drawing -----------------------------------------------------------------
    def fog_color(self, x: int, y: int) -> Tuple[int, int, int]:
        if 0 <= y < len(self.fog_rgb) and 0 <= x < len(self.fog_rgb[y]):
            return self.fog_rgb[y][x]
        return (0, 0, 0)

    def draw_fog(self, canvas: Canvas, palette: Palette, t: float, zones: Sequence[Zone] = ()) -> None:
        key = (canvas.w, canvas.h, tuple(zones), id(palette))
        if key != self._fog_key or t - self._fog_t >= FOG_REFRESH or t < self._fog_t:
            self._build_fog(canvas.w, canvas.h, palette, t, zones)
            self._fog_key, self._fog_t = key, t
        canvas.rows = [row[:] for row in self._fog_rows]

    def _build_fog(self, w: int, h: int, palette: Palette, t: float, zones: Sequence[Zone]) -> None:
        rows, rgbs = [], []
        beat = 0.85 + 0.3 * self.pulse
        for y in range(h):
            row, rrow = [], []
            ground = 0.35 + 0.65 * (y / max(1, h - 1))  # hellish glow from below
            for x in range(w):
                v = (0.5 + 0.25 * math.sin(x * 0.09 + t * 0.35 + 1.7 * math.sin(y * 0.21 - t * 0.23))
                     + 0.25 * math.sin(y * 0.17 - t * 0.3 + 1.3 * math.sin(x * 0.05 + t * 0.2)))
                v = v * v * ground * beat
                for cx, cy, rx, ry in zones:
                    e = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
                    if e < 1.6:
                        v *= max(0.0, (e - 0.85) / 0.75)
                rgb = (int(6 + 62 * v), int(4 * v), int(2 + 8 * v))
                n = math.sin(x * 12.9898 + y * 78.233) * 43758.5453
                n -= math.floor(n)
                if v > 0.35 and n < 0.06:
                    ch, fg = ("." if n < 0.03 else "`"), (int(40 + 120 * v), int(8 * v), int(10 * v))
                else:
                    ch, fg = " ", rgb
                row.append((ch, palette.style(fg, rgb)))
                rrow.append(rgb)
            rows.append(row)
            rgbs.append(rrow)
        self._fog_rows, self.fog_rgb = rows, rgbs

    def draw_embers(self, canvas: Canvas, palette: Palette) -> None:
        for e in self.embers:
            k = e.age / e.life
            if k < 0.25:
                rgb, ch = (255, 210, 90), "*"
            elif k < 0.55:
                rgb, ch = (255, 120, 30), "+"
            elif k < 0.8:
                rgb, ch = (200, 40, 15), "'"
            else:
                rgb, ch = (110, 15, 10), "."
            x, y = int(e.x), int(e.y)
            canvas.put(x, y, ch, palette.style(rgb, self.fog_color(x, y)))

    def draw_runes(self, canvas: Canvas, palette: Palette, t: float, cx: float, cy: float,
                   rx: float, ry: float, glow: float) -> None:
        """A slowly turning circle of glyphs, joined by a dotted orbit."""
        steps = max(24, int(2 * math.pi * max(rx, ry * 2)))
        rot = t * 0.07
        base = (int(60 + 120 * glow), int(4 + 30 * glow * glow), int(6 + 10 * glow))
        dim = (int(35 + 50 * glow), 2, 4)
        n_runes = max(8, steps // 9)
        for i in range(steps):
            a = 2 * math.pi * i / steps + rot
            x, y = int(round(cx + rx * math.cos(a))), int(round(cy + ry * math.sin(a)))
            if i % (steps // n_runes or 1) == 0:
                ch = RUNES[(i * 7 + int(t * 0.5)) % len(RUNES)]
                canvas.put(x, y, ch, palette.style(base, self.fog_color(x, y), bold=glow > 0.6))
            elif i % 2 == 0:
                canvas.put(x, y, ".", palette.style(dim, self.fog_color(x, y)))
