"""The still picture behind the sunset-lake scene, painted once per season.

Layout (mountains, shoreline, a fractal tree with a swing branch) is fixed per
window size; ``PaintJob`` colours it for one season, a few rows per frame so the
next season can be prepared without a visible hitch.
"""
from __future__ import annotations

import colorsys
import math
import random
import time
from dataclasses import dataclass
from typing import Dict, Iterator, List, Optional, Tuple

from .pixels import RGB, Frame, gradient, hash01, mix, ridge, scale

WHITE: RGB = (255, 255, 255)
SNOW: RGB = (238, 242, 255)
BARK: RGB = (62, 43, 37)


@dataclass(frozen=True)
class Season:
    name: str
    sky: Tuple[Tuple[float, RGB], ...]  # gradient stops, 0 = top of the sky, 1 = horizon
    sun: RGB
    glow: RGB
    cloud_lit: RGB
    cloud_dark: RGB
    far: RGB
    near: RGB
    water: RGB
    grass: RGB
    grass_dark: RGB
    dots: Tuple[RGB, ...]  # flowers, fallen leaves or snow sparkle on the ground
    dot_rate: float
    leaves: Tuple[RGB, ...]
    foliage: float  # 0 bare branches .. 1 full canopy
    snow: float  # snow on the ground, branches and swing
    peaks: float  # snow caps on the mountains
    ice: float  # 1 = frozen lake
    rainbow: float
    blade: RGB  # colour of the swaying grass
    wind: float
    label: RGB


SEASONS: Tuple[Season, ...] = (
    Season("Spring",
           ((0.0, (58, 64, 138)), (0.45, (150, 110, 172)), (0.78, (240, 150, 160)), (1.0, (255, 202, 162))),
           (255, 242, 210), (255, 186, 160), (255, 198, 204), (122, 96, 152),
           (152, 120, 172), (90, 86, 130), (60, 82, 142),
           (104, 178, 84), (40, 104, 56),
           ((255, 182, 214), (255, 252, 240), (255, 226, 96), (186, 150, 255)), 0.07,
           ((255, 182, 212), (255, 216, 232), (248, 148, 190), (140, 206, 110)), 0.8,
           0.0, 0.45, 0.0, 1.0, (120, 196, 90), 0.5, (255, 170, 210)),
    Season("Summer",
           ((0.0, (36, 52, 128)), (0.40, (122, 90, 152)), (0.72, (250, 132, 80)), (1.0, (255, 208, 112))),
           (255, 246, 196), (255, 168, 80), (255, 190, 122), (132, 80, 110),
           (140, 92, 122), (72, 60, 92), (40, 70, 122),
           (66, 150, 58), (24, 84, 40),
           ((232, 40, 40), (255, 214, 60), (255, 255, 255), (250, 120, 40)), 0.045,
           ((44, 120, 46), (70, 150, 56), (100, 178, 70), (30, 96, 40)), 1.0,
           0.0, 0.0, 0.0, 0.0, (84, 170, 70), 0.4, (255, 200, 90)),
    Season("Autumn",
           ((0.0, (44, 34, 96)), (0.42, (140, 70, 110)), (0.75, (236, 100, 56)), (1.0, (255, 170, 80))),
           (255, 228, 172), (255, 140, 60), (255, 150, 92), (112, 60, 90),
           (128, 76, 100), (72, 50, 70), (50, 50, 92),
           (170, 138, 62), (96, 70, 36),
           ((226, 96, 28), (196, 52, 28), (240, 176, 48), (150, 70, 30)), 0.16,
           ((236, 112, 30), (204, 58, 28), (244, 180, 50), (170, 60, 30)), 0.62,
           0.0, 0.15, 0.0, 0.0, (190, 150, 70), 1.4, (240, 140, 50)),
    Season("Winter",
           ((0.0, (26, 34, 80)), (0.45, (92, 96, 150)), (0.80, (222, 150, 172)), (1.0, (255, 198, 178))),
           (255, 234, 216), (255, 180, 170), (250, 202, 212), (100, 100, 142),
           (152, 150, 190), (100, 104, 152), (110, 130, 172),
           (236, 240, 252), (150, 164, 212),
           (WHITE,), 0.03,
           (), 0.0,
           1.0, 1.0, 1.0, 0.0, (172, 152, 112), 0.8, (190, 215, 255)),
)

Segment = Tuple[float, float, float, float, float, float]  # x0, y0, x1, y1, thick0, thick1
Cluster = Tuple[float, float, float, int]  # cx, cy, radius, seed


@dataclass
class Painting:
    rows: Frame
    water: List[List[bool]]  # True where the lake shows (it ripples there)
    wrows: Dict[int, List[RGB]]  # full-width water colour for each lake row


class LakeLayout:
    """Everything about the scene that depends on the window size but not the season."""

    def __init__(self, w: int, h: int) -> None:
        self.w, self.h = w, h
        self.horizon = hz = int(h * 0.56)
        self.sun = (w * 0.68, hz - h * 0.07)
        self.sun_r = max(2.5, h * 0.075)
        self.far_top: List[float] = []
        self.near_top: List[float] = []
        self.shore: List[float] = []
        for x in range(w):
            u = x / w
            dip = math.exp(-((x - self.sun[0]) / (0.11 * w)) ** 2)  # a valley for the sun to sink into
            peak = 0.045 + 0.15 * ridge(u * 4.5, 11) * (0.55 + 0.45 * u)
            self.far_top.append(hz - h * peak * (1 - 0.75 * dip))
            near = (0.012 + 0.05 * ridge(u * 9, 23)) * max(0.0, 1 - u / 0.55)
            self.near_top.append(hz - h * near)
            hill = math.exp(-((x - 0.17 * w) / (0.21 * w)) ** 2)
            self.shore.append(h * (0.80 + 0.025 * (ridge(u * 7, 5) - 0.5)) - h * 0.10 * hill)
        self.water_bottom = min(h, int(max(self.shore)) + 1)
        self.clouds = self._cloud_field()
        rng = random.Random(1234)
        self.segments: List[Segment] = []
        self.clusters: List[Cluster] = []
        branch = self._grow_tree(rng)
        self.pivots, self.rope = self._swing(branch)
        self.flowers = [self._flower(rng) for _ in range(14)]

    # -- geometry -------------------------------------------------------------
    def _cloud_field(self) -> List[List[float]]:
        w, hz = self.w, self.horizon
        bands = ((0.22, 0.06, 6.0, 0.3, 31), (0.45, 0.05, 9.0, 1.7, 37),
                 (0.64, 0.04, 13.0, 2.9, 41), (0.80, 0.03, 8.0, 4.1, 43))
        shapes = [[ridge(x / w * f, seed) for x in range(w)] for (_, _, f, _, seed) in bands]
        field = []
        for y in range(hz):
            v = y / hz
            row = [0.0] * w
            for (vc, bw, f, ph, _), shape in zip(bands, shapes):
                if abs(v - vc) > 2.5 * bw:
                    continue
                for x in range(w):
                    u = x / w
                    band = math.exp(-((v - vc - 0.025 * math.sin(u * 5 + ph)) / bw) ** 2)
                    d = band * (shape[x] * 1.5 - 0.5 + 0.35 * math.sin(u * f * 2.3 + ph))
                    if d > row[x]:
                        row[x] = min(0.9, d * (0.8 + 0.35 * hash01(x // 3, y, 77)))
            field.append(row)
        return field

    def _grow_tree(self, rng: random.Random) -> List[Tuple[float, float]]:
        w, h = self.w, self.h
        tx = 0.17 * w
        ty = self.shore[int(tx)] + 1.5
        thick = max(2.2, 0.034 * h)
        trunk_len = 0.27 * h
        pts = [(tx, ty)]
        x, y = tx, ty
        for i, a in enumerate((0.05, -0.03, 0.07)):
            nx, ny = x + math.sin(a) * trunk_len / 3, y - math.cos(a) * trunk_len / 3
            self.segments.append((x, y, nx, ny, thick * (1 - 0.12 * i), thick * (1 - 0.12 * (i + 1))))
            x, y = nx, ny
            pts.append((x, y))
        for a in (-1.25, 1.2):  # root flare
            self.segments.append((tx, ty - 0.5, tx + math.sin(a) * thick * 1.7, ty - 0.5 - math.cos(a) * thick * 0.6,
                                  thick * 0.8, 0.6))
        for a in (-0.6, -0.12, 0.38):
            self._branch(rng, x, y, a + rng.uniform(-0.08, 0.08), trunk_len * 0.55 * rng.uniform(0.85, 1.1),
                         thick * 0.55, 4)
        # the long, nearly level branch that holds the swing
        bx, by = pts[2][0] + (pts[3][0] - pts[2][0]) * 0.5, pts[2][1] + (pts[3][1] - pts[2][1]) * 0.5
        total = max(0.22 * w, 0.32 * h)
        branch = [(bx, by)]
        bt = thick * 0.6
        for i, a in enumerate((1.22, 1.42, 1.58, 1.7)):
            nx, ny = bx + math.sin(a) * total / 4, by - math.cos(a) * total / 4
            t1 = max(0.9, bt * (1 - 0.18 * (i + 1)))
            self.segments.append((bx, by, nx, ny, max(0.9, bt * (1 - 0.18 * i)), t1))
            if i > 0:
                self._branch(rng, bx, by, rng.uniform(-0.5, 0.6), 0.08 * h, t1 * 0.7, 2)
            bx, by = nx, ny
            branch.append((bx, by))
        self.clusters.append((bx, by, max(2.0, 0.045 * h), 99))
        return branch

    def _branch(self, rng: random.Random, x: float, y: float, ang: float, length: float,
                thick: float, depth: int) -> None:
        nx, ny = x + math.sin(ang) * length, y - math.cos(ang) * length
        self.segments.append((x, y, nx, ny, thick, thick * 0.7))
        if depth == 0 or length < 2.5:
            self.clusters.append((nx, ny, max(2.0, self.h * 0.05 * rng.uniform(0.75, 1.2)), rng.randrange(1 << 16)))
            return
        if depth <= 2:
            self.clusters.append((nx, ny, max(1.8, self.h * 0.04 * rng.uniform(0.7, 1.0)), rng.randrange(1 << 16)))
        n = 3 if rng.random() < 0.35 else 2
        spread = rng.uniform(0.45, 0.7)
        for i in range(n):
            off = (i - (n - 1) / 2) * spread
            self._branch(rng, nx, ny, ang + off + rng.uniform(-0.15, 0.15), length * rng.uniform(0.68, 0.8),
                         thick * 0.68, depth - 1)

    def _swing(self, branch: List[Tuple[float, float]]) -> Tuple[List[Tuple[float, float]], float]:
        lengths = [math.dist(a, b) for a, b in zip(branch, branch[1:])]
        total = sum(lengths)

        def at(frac: float) -> Tuple[float, float]:
            d = frac * total
            for (a, b), seg in zip(zip(branch, branch[1:]), lengths):
                if d <= seg:
                    k = d / seg
                    return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k + 0.6
                d -= seg
            return branch[-1]

        pivots = [at(0.52), at(0.8)]
        seat = min(self.shore[min(self.w - 1, int(px))] for px, _ in pivots) - 0.035 * self.h
        rope = max(4.0, seat - sum(py for _, py in pivots) / 2)
        return pivots, rope

    def _flower(self, rng: random.Random) -> Tuple[float, float]:
        x = rng.uniform(0.04, 0.96) * self.w
        sh = self.shore[min(self.w - 1, int(x))]
        return x, sh + rng.uniform(1.0, max(1.5, (self.h - sh) * 0.55))


class PaintJob:
    """Paints one season; ``run`` can be given a time budget so it spreads over frames."""

    def __init__(self, layout: LakeLayout, season: Season) -> None:
        self.result: Optional[Painting] = None
        self._steps = _paint(layout, season, self)

    def run(self, budget: Optional[float] = None) -> bool:
        end = None if budget is None else time.perf_counter() + budget
        for _ in self._steps:
            if end is not None and time.perf_counter() > end:
                return False
        return self.result is not None


# -- painting -------------------------------------------------------------------
def _sky_pixel(L: LakeLayout, S: Season, x: int, y: int, base: RGB, cloud: float) -> RGB:
    sx, sy = L.sun
    dx, dy = x + 0.5 - sx, y + 0.5 - sy
    dp = math.sqrt(dx * dx + dy * dy)
    d = dp / L.h
    v = y / L.horizon
    col = mix(base, S.glow, min(0.92, 0.8 * math.exp(-d * 7.0) + 0.45 * math.exp(-d * 2.0) * v * v))
    if S.rainbow > 0:
        col = _rainbow(L, S, x, y, col)
    if cloud > 0.02:
        lit = max(0.0, min(1.0, 1.15 - d * 1.7))
        col = mix(col, mix(S.cloud_dark, S.cloud_lit, lit), cloud)
    if dp < L.sun_r:
        k = dp / L.sun_r
        sun = mix(mix(S.sun, WHITE, 0.35 * (1 - k)), S.glow, k ** 4 * 0.6)
        col = mix(sun, S.cloud_lit, cloud * 0.45)
    elif dp < L.sun_r + 1.2:
        col = mix(col, S.sun, 0.45)
    return col


def _rainbow(L: LakeLayout, S: Season, x: int, y: int, col: RGB) -> RGB:
    cx, cy = 0.24 * L.w, L.horizon + 0.12 * L.h
    r0, bw = 0.52 * L.h, max(1.5, 0.04 * L.h)
    t = (math.hypot(x + 0.5 - cx, y + 0.5 - cy) - (r0 - bw)) / (2 * bw)
    if not 0.0 <= t <= 1.0:
        return col
    r, g, b = colorsys.hsv_to_rgb(0.78 * (1 - t), 0.75, 1.0)
    fade = min(1.0, (L.horizon - y) / (0.2 * L.h)) * min(1.0, y / (0.12 * L.h))
    return mix(col, (r * 255, g * 255, b * 255), S.rainbow * 0.32 * math.sin(math.pi * t) * fade)


def _mountain_pixel(L: LakeLayout, S: Season, x: int, y: int, col: RGB, horizon_col: RGB) -> RGB:
    hz = L.horizon
    ft = L.far_top[x]
    if y >= ft:
        k = (y - ft) / max(1.0, hz - ft)
        col = scale(mix(S.far, horizon_col, 0.12 + 0.6 * k * k), 0.93 + 0.12 * hash01(x // 2, y, 5))
        if y - ft < 1.0:  # sunlit ridge line
            col = mix(col, S.glow, 0.55 * max(0.0, 1 - abs(x - L.sun[0]) / (0.45 * L.w)))
        cap = hz - 0.10 * L.h
        if S.peaks > 0 and ft < cap and y - ft < (cap - ft) * 0.7:
            col = mix(col, mix((236, 232, 246), S.glow, 0.3), S.peaks * 0.85 * (1 - 0.5 * k))
    nt = L.near_top[x]
    if y >= nt:
        k = (y - nt) / max(1.0, hz - nt)
        col = scale(mix(S.near, horizon_col, 0.08 + 0.35 * k), 0.9 + 0.15 * hash01(x, y, 6))
        if S.snow > 0:
            col = mix(col, (214, 220, 242), 0.7 * S.snow)
    return col


def _water_pixel(L: LakeLayout, S: Season, rows: Frame, x: int, y: int) -> RGB:
    hz = L.horizon
    refl = rows[max(0, 2 * hz - y - 1)][x]
    col = mix(scale(refl, 0.8), S.water, 0.15 + 0.35 * min(1.0, (y - hz) / (0.3 * L.h)))
    col = scale(col, 0.9 + 0.14 * hash01(x // 5, y, 21))  # long ripple streaks
    if S.ice > 0:
        ice = mix((196, 212, 238), S.glow, 0.25 * max(0.0, 1 - abs(x - L.sun[0]) / (0.4 * L.w)))
        col = mix(col, ice, 0.72 * S.ice)
        if (x * 0.9 + y * 2.3 + 18 * ridge(x * 0.05, 7)) % 19 < 0.7:  # cracks in the ice
            col = mix(col, (120, 140, 186), 0.6 * S.ice)
    if L.shore[x] - y < 1.0:
        col = mix(col, (232, 232, 240), 0.35)
    return col


def _ground_pixel(L: LakeLayout, S: Season, x: int, y: int) -> RGB:
    sh = L.shore[x]
    g = (y - sh) / max(1.0, L.h - sh)
    col = mix(S.grass, S.grass_dark, min(1.0, 0.2 + 0.6 * g + 0.35 * (hash01(x, y, 3) - 0.5)))
    if y - sh < 1.0:
        col = mix(col, S.glow, 0.4)
    if hash01(x, y, 9) < S.dot_rate * (1.2 - 0.6 * g):
        col = S.dots[int(hash01(x, y, 10) * len(S.dots))]
    return scale(col, 1.0 - 0.38 * g)


def _paint(L: LakeLayout, S: Season, job: PaintJob) -> Iterator[None]:
    w, h, hz = L.w, L.h, L.horizon
    horizon_col = S.sky[-1][1]
    rows: Frame = []
    water = [[False] * w for _ in range(h)]
    wrows: Dict[int, List[RGB]] = {}
    for y in range(h):
        if y < hz:
            base = gradient(S.sky, y / hz)
            crow = L.clouds[y]
            row = [_mountain_pixel(L, S, x, y, _sky_pixel(L, S, x, y, base, crow[x]), horizon_col) for x in range(w)]
        elif y < L.water_bottom:
            wrow = [_water_pixel(L, S, rows, x, y) for x in range(w)]
            wrows[y] = wrow
            row = []
            for x in range(w):
                if y < L.shore[x]:
                    water[y][x] = True
                    row.append(wrow[x])
                else:
                    row.append(_ground_pixel(L, S, x, y))
        else:
            row = [_ground_pixel(L, S, x, y) for x in range(w)]
        rows.append(row)
        yield
    covered = _paint_tree(L, S, rows)
    yield
    for x, y in covered:
        water[y][x] = False
    job.result = Painting(rows, water, wrows)


def _paint_tree(L: LakeLayout, S: Season, rows: Frame) -> set:
    w, h = L.w, L.h
    covered = set()

    def put(px: int, py: int, col: RGB) -> None:
        if 0 <= px < w and 0 <= py < h:
            rows[py][px] = col
            covered.add((px, py))

    for x0, y0, x1, y1, t0, t1 in L.segments:
        n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
        level = abs(y1 - y0) < abs(x1 - x0) * 0.9
        for i in range(n + 1):
            t = i / n
            cx, cy = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            r = (t0 + (t1 - t0) * t) / 2
            if r < 0.75:
                put(int(cx), int(cy), scale(BARK, 1.1))
                if S.snow > 0 and level and hash01(int(cx), int(cy), 4) < 0.6:
                    put(int(cx), int(cy) - 1, mix(rows[max(0, int(cy) - 1)][min(w - 1, max(0, int(cx)))], SNOW, S.snow))
                continue
            for py in range(int(cy - r), int(cy + r) + 1):
                for px in range(int(cx - r), int(cx + r) + 1):
                    dx, dy = px + 0.5 - cx, py + 0.5 - cy
                    if dx * dx + dy * dy > r * r + 0.25:
                        continue
                    side = dx / r
                    col = scale(BARK, 1.25 * (0.5 + 0.3 * side + 0.2 * hash01(px, py, 12)))
                    col = mix(col, S.glow, max(0.0, side) * 0.22)
                    if S.snow > 0 and level and dy < -r * 0.3:
                        col = mix(col, SNOW, S.snow)
                    put(px, py, col)
    if S.foliage <= 0 or not S.leaves:
        if S.snow > 0:
            for cx, cy, _r, seed in L.clusters:
                if hash01(seed, 1) < 0.5:
                    put(int(cx), int(cy) - 1, SNOW)
        return covered
    for cx, cy, r, seed in L.clusters:
        for py in range(int(cy - r - 1), int(cy + r + 2)):
            for px in range(int(cx - r - 1), int(cx + r + 2)):
                dx, dy = px + 0.5 - cx, py + 0.5 - cy
                dd = math.sqrt(dx * dx + dy * dy) / r
                if dd > 0.75 + 0.4 * hash01(px, py, seed) or hash01(px, py, seed + 1) > S.foliage + 0.12:
                    continue
                leaf = S.leaves[int(hash01(px, py, seed + 2) * len(S.leaves))]
                lit = max(0.0, min(1.0, 0.5 + 0.55 * (dx * 0.75 - dy * 0.6) / r))
                col = scale(leaf, 0.42 + 0.78 * lit)
                if dd > 0.65 and dx > 0:
                    col = mix(col, S.glow, 0.25)
                put(px, py, col)
    return covered
