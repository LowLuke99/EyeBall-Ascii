"""The Spider: hairy spiders that drop in on silk and crawl around your screen.

Each leg is a two-joint limb solved with inverse kinematics; legs step in two
alternating groups like a real spider's gait. Spiders stalk your cursor, wander
when you are still, rush at a click and bolt when you click on one.
"""
from __future__ import annotations

import math
import random
from typing import List, Optional, Tuple

from .canvas import Canvas
from .context import Context
from .inputs import Key, Mouse
from .pixels import RGB, Frame, PixelScreen, blend, hash01, line, mix, put, scale

LEG_ANGLE = (0.62, 1.25, 1.95, 2.55)  # rest direction of each leg pair, radians from forward
LEG_REACH = (1.75, 1.45, 1.4, 1.7)  # rest distance hip -> foot, in body units
HIP_X = (0.34, 0.2, 0.06, -0.08)
GROUP = (0, 1, 0, 1)  # gait group of the left legs; the right legs use the other group
MAX_SPIDERS = 7
LIGHT = (-0.45, -0.6, 0.66)
HUD_KEYS = " Esc menu  + / - spiders  Space scare  Click lure (on a spider: shoo)  H hide"
Point = Tuple[float, float]


class Leg:
    def __init__(self, side: int, i: int) -> None:
        self.side, self.i = side, i
        self.group = GROUP[i] if side < 0 else 1 - GROUP[i]
        self.foot: Point = (0.0, 0.0)
        self.src: Point = (0.0, 0.0)
        self.dst: Point = (0.0, 0.0)
        self.t = 1.0  # step progress; 1 = planted
        self.dur = 0.12

    @property
    def stepping(self) -> bool:
        return self.t < 1.0


class Spider:
    def __init__(self, x: float, y: float, unit: float, rng: random.Random, drop: bool = True) -> None:
        self.rng = rng
        self.u = unit
        self.x, self.y = x, (-3 * unit if drop else y)
        self.drop_y = y
        self.h = rng.uniform(0, 2 * math.pi)
        self.vx = self.vy = 0.0
        self.state = "drop" if drop else "walk"
        self.goal: Optional[Point] = None
        self.pause = 0.0
        self.dash = rng.uniform(0.4, 1.4)
        self.flee = 0.0
        self.lure: Optional[Point] = None
        self.lure_t = 0.0
        self.seed = rng.randrange(1 << 16)
        self.legs = [Leg(s, i) for s in (-1, 1) for i in range(4)]
        self._plant_all()

    # -- body frame -------------------------------------------------------------
    def world(self, lx: float, ly: float) -> Point:
        c, s = math.cos(self.h), math.sin(self.h)
        return self.x + lx * c - ly * s, self.y + lx * s + ly * c

    def hip(self, leg: Leg) -> Point:
        return self.world(HIP_X[leg.i] * self.u, leg.side * 0.2 * self.u)

    def rest(self, leg: Leg, curl: float = 1.0) -> Point:
        a, r = LEG_ANGLE[leg.i], LEG_REACH[leg.i] * self.u * curl
        return self.world(HIP_X[leg.i] * self.u + r * math.cos(a), leg.side * (0.2 * self.u + r * math.sin(a)))

    def _plant_all(self) -> None:
        for leg in self.legs:
            leg.foot = leg.src = leg.dst = self.rest(leg, 1.0 if self.state != "drop" else 0.45)
            leg.t = 1.0

    # -- behaviour ----------------------------------------------------------------
    def update(self, dt: float, t: float, goal: Optional[Point], bounds: Tuple[float, float], hunting: bool,
               push: Point) -> None:
        if self.state == "drop":
            self.y += max(6.0, (self.drop_y - self.y) * 2.2) * dt
            self.h += math.sin(t * 1.3 + self.seed) * dt * 0.8
            for leg in self.legs:
                leg.foot = self.rest(leg, 0.45 + 0.08 * math.sin(t * 6 + leg.i))
            if self.y >= self.drop_y - 0.5:
                self.state = "walk"
                self._plant_all()
            return
        self.flee = max(0.0, self.flee - dt)
        self.lure_t = max(0.0, self.lure_t - dt)
        self._move(dt, goal, bounds, hunting, push)
        self._gait(dt)

    def _move(self, dt: float, goal: Optional[Point], bounds: Tuple[float, float], hunting: bool,
              push: Point) -> None:
        rng, u = self.rng, self.u
        if self.lure_t > 0 and self.lure is not None:
            goal, hunting = self.lure, True
        if goal is None:
            if self.goal is None or math.dist(self.goal, (self.x, self.y)) < u:
                self.goal = (rng.uniform(0.1, 0.9) * bounds[0], rng.uniform(0.1, 0.9) * bounds[1])
                self.pause = rng.uniform(0.6, 3.0)
            goal = self.goal
        stop = 1.9 * u if hunting else 0.4 * u
        dx, dy = goal[0] - self.x, goal[1] - self.y
        dist = math.hypot(dx, dy) or 1.0
        if self.flee > 0:
            speed, self.pause = 10.0 * u, 0.0
        else:
            speed = (3.6 if hunting else 2.6) * u
            if self.pause > 0:
                self.pause -= dt
                speed = 0.0
            else:
                self.dash -= dt
                if self.dash <= 0:  # spiders move in bursts
                    self.dash = rng.uniform(0.4, 1.4)
                    self.pause = rng.uniform(0.15, 0.7) if hunting else rng.uniform(0.3, 1.6)
        if dist < stop and self.flee <= 0:
            speed = 0.0
        tvx = dx / dist * speed * min(1.0, (dist - stop * 0.8) / u) + push[0]
        tvy = dy / dist * speed * min(1.0, (dist - stop * 0.8) / u) + push[1]
        k = min(1.0, dt * 7.0)
        self.vx += (tvx - self.vx) * k
        self.vy += (tvy - self.vy) * k
        self.x = min(bounds[0] - 1.2 * u, max(1.2 * u, self.x + self.vx * dt))
        self.y = min(bounds[1] - 1.2 * u, max(1.2 * u, self.y + self.vy * dt))
        moving = math.hypot(self.vx, self.vy) > 0.3 * u
        want = math.atan2(self.vy, self.vx) if moving else (math.atan2(dy, dx) if hunting else self.h)
        turn = (want - self.h + math.pi) % (2 * math.pi) - math.pi
        self.h += max(-6.0 * dt, min(6.0 * dt, turn))

    def _gait(self, dt: float) -> None:
        u = self.u
        speed = math.hypot(self.vx, self.vy)
        dur = max(0.07, 0.15 - 0.008 * speed / u)
        thr = 0.42 * u
        busy = {leg.group for leg in self.legs if leg.stepping}
        errs = []
        for leg in self.legs:
            if leg.stepping:
                leg.t = min(1.0, leg.t + dt / leg.dur)
                e = leg.t * leg.t * (3 - 2 * leg.t)
                leg.foot = (leg.src[0] + (leg.dst[0] - leg.src[0]) * e, leg.src[1] + (leg.dst[1] - leg.src[1]) * e)
                continue
            target = self.rest(leg)
            target = (target[0] + self.vx * 0.15, target[1] + self.vy * 0.15)
            errs.append((math.dist(leg.foot, target), leg, target))
        if not busy and errs:
            score = [0.0, 0.0]
            for e, leg, _ in errs:
                score[leg.group] += e
            group = 0 if score[0] >= score[1] else 1
            if max(e for e, leg, _ in errs if leg.group == group) > thr:
                busy = {group}
        for e, leg, target in errs:
            if (leg.group in busy and e > thr * 0.35) or e > thr * 2.4:
                leg.src, leg.dst, leg.t, leg.dur = leg.foot, (target[0] + self.vx * dur, target[1] + self.vy * dur), 0.0, dur

    def contains(self, x: float, y: float) -> bool:
        return math.hypot(x - self.x, y - self.y) < 1.3 * self.u


# -- drawing --------------------------------------------------------------------
def knee(hip: Point, foot: Point, length: float, body: Point, lift: float) -> Point:
    """Two-segment IK (equal segments); the knee bows away from the body."""
    dx, dy = foot[0] - hip[0], foot[1] - hip[1]
    d = math.hypot(dx, dy) or 1e-6
    reach = min(d, 2 * length - 0.01)
    along = reach / 2
    up = math.sqrt(max(0.0, length * length - along * along)) * (0.55 + 0.35 * lift)
    ux, uy = dx / d, dy / d
    px, py = -uy, ux
    if (hip[0] - body[0]) * px + (hip[1] - body[1]) * py < 0:
        px, py = -px, -py
    return hip[0] + ux * along + px * up, hip[1] + uy * along + py * up


def _ellipse(frame: Frame, sp: Spider, lx0: float, rx: float, ry: float, base: RGB, pattern: Optional[RGB],
             t: float) -> None:
    cx, cy = sp.world(lx0, 0.0)
    c, s = math.cos(sp.h), math.sin(sp.h)
    rmax = max(rx, ry) + 1
    u = sp.u
    for py in range(int(cy - rmax), int(cy + rmax) + 1):
        for px in range(int(cx - rmax), int(cx + rmax) + 1):
            dx, dy = px + 0.5 - cx, py + 0.5 - cy
            lx, ly = dx * c + dy * s, -dx * s + dy * c
            nx, ny = lx / rx, ly / ry
            q = nx * nx + ny * ny
            if q > 1.0:
                continue
            nz = math.sqrt(1.0 - q)
            wx, wy = nx * c - ny * s, nx * s + ny * c
            diff = max(0.0, wx * LIGHT[0] + wy * LIGHT[1] + nz * LIGHT[2])
            col = base
            if pattern is not None:
                k = nx * 3.0 + abs(ny) * 1.6 + 0.2
                if abs(ny) < 0.6 and k % 1.0 < 0.3:
                    col = pattern
            hair = 0.82 + 0.36 * hash01(int(lx / u * 7) + 64, int(ly / u * 7) + 64, sp.seed)
            col = scale(col, (0.3 + 1.0 * diff) * hair)
            if diff > 0.85:
                col = mix(col, (255, 236, 220), (diff - 0.85) * 2.2)
            if q > 0.82:
                col = scale(col, 0.6)
            put(frame, px, py, col)


def _leg_path(sp: Spider, leg: Leg, body: Point) -> Tuple[Point, Point, Point, float]:
    hip = sp.hip(leg)
    length = LEG_REACH[leg.i] * sp.u * 0.63
    lift = math.sin(math.pi * leg.t) if leg.stepping else 0.0
    return hip, knee(hip, leg.foot, length, body, lift), leg.foot, lift


def draw_spider(frame: Frame, sp: Spider, t: float, fantasy: bool) -> None:
    u = sp.u
    body = (sp.x, sp.y)
    sdx, sdy = 0.35 * u, 0.55 * u
    paths = [_leg_path(sp, leg, body) for leg in sp.legs]
    if sp.state == "drop":
        line(frame, sp.x, 0, sp.x, sp.y - 0.4 * u, (200, 205, 220), 0.55)
    else:  # soft shadow on the wall
        for hip, kn, foot, _ in paths:
            line(frame, hip[0] + sdx, hip[1] + sdy, kn[0] + sdx * 1.6, kn[1] + sdy * 1.6, (0, 0, 0), 0.45)
            line(frame, kn[0] + sdx * 1.6, kn[1] + sdy * 1.6, foot[0] + sdx * 0.3, foot[1] + sdy * 0.3, (0, 0, 0), 0.35)
        for lx, r in ((-0.75 * u, 0.7 * u), (0.15 * u, 0.42 * u)):
            cx, cy = sp.world(lx, 0)
            for py in range(int(cy + sdy - r), int(cy + sdy + r) + 1):
                for px in range(int(cx + sdx - r), int(cx + sdx + r) + 1):
                    if (px + 0.5 - cx - sdx) ** 2 + (py + 0.5 - cy - sdy) ** 2 < r * r:
                        blend(frame, px, py, (0, 0, 0), 0.5)
    dark, band = (70, 52, 42), (176, 134, 96)
    for hip, kn, foot, lift in paths:
        femur = scale(dark, 1.0 + 0.5 * lift)
        line(frame, hip[0], hip[1], kn[0], kn[1], femur)
        line(frame, hip[0] + 0.5, hip[1] + 0.5, kn[0] + 0.5, kn[1] + 0.5, scale(femur, 0.8))
        n = max(1, int(math.dist(kn, foot)))
        for i in range(n + 1):
            k = i / n
            col = band if 0.28 < k < 0.4 or 0.66 < k < 0.76 else scale(dark, 1.15 + 0.5 * lift)
            put(frame, kn[0] + (foot[0] - kn[0]) * k, kn[1] + (foot[1] - kn[1]) * k, col)
        put(frame, kn[0], kn[1], band)
    breathe = 1.0 + 0.035 * math.sin(t * 2.4 + sp.seed)
    mark = (190, 26, 24) if fantasy else (176, 132, 88)
    _ellipse(frame, sp, -0.78 * u, 0.68 * u * breathe, 0.52 * u * breathe, (84, 60, 48), mark, t)
    _ellipse(frame, sp, 0.18 * u, 0.42 * u, 0.34 * u, (96, 70, 56), None, t)
    twitch = 0.12 * u * math.sin(t * 9 + sp.seed) if sp.pause > 0 or sp.state == "drop" else 0.0
    for side in (-1, 1):
        a = sp.world(0.5 * u, side * 0.13 * u)
        b = sp.world(0.8 * u + twitch * side, side * 0.2 * u)
        line(frame, a[0], a[1], b[0], b[1], (90, 66, 52))
        put(frame, *sp.world(0.58 * u, side * 0.06 * u), (24, 16, 14))  # fangs
    eye = (255, 50, 36) if fantasy else (230, 232, 245)
    for lx, ly, bright in ((0.46, 0.09, 1.0), (0.4, 0.19, 0.6)):
        for side in (-1, 1):
            ex, ey = sp.world(lx * u, side * ly * u)
            put(frame, ex, ey, scale(eye, 0.55 + 0.45 * bright))


def paint_wall(w: int, h: int, fantasy: bool) -> Frame:
    """Dim wall with a pool of lamplight and cobwebs in two corners."""
    base = (46, 22, 24) if fantasy else (40, 36, 38)
    rows = []
    for y in range(h):
        row = []
        for x in range(w):
            d = ((x - w * 0.5) / (w * 0.55)) ** 2 + ((y - h * 0.4) / (h * 0.7)) ** 2
            light = 0.45 + 0.9 * math.exp(-d * 1.4)
            tex = 0.8 + 0.22 * hash01(x // 3, y // 2, 5) + 0.12 * hash01(x, y, 6)
            row.append(scale(base, light * tex))
        rows.append(row)
    size = min(w, h)
    for corner, a0 in (((0.0, 0.0), 0.0), ((w - 1.0, h - 1.0), math.pi)):
        _cobweb(rows, corner, a0, size * 0.42)
    return rows


def _cobweb(rows: Frame, corner: Point, a0: float, radius: float) -> None:
    silk = (150, 150, 165)
    spokes = [a0 + math.pi / 2 * k / 7 for k in range(8)]
    for a in spokes:
        line(rows, corner[0], corner[1], corner[0] + math.cos(a) * radius, corner[1] + math.sin(a) * radius, silk, 0.45)
    r = radius * 0.12
    while r < radius:
        for a, b in zip(spokes, spokes[1:]):
            p = (corner[0] + math.cos(a) * r, corner[1] + math.sin(a) * r)
            q = (corner[0] + math.cos(b) * r, corner[1] + math.sin(b) * r)
            mid = (corner[0] + math.cos((a + b) / 2) * r * 0.93, corner[1] + math.sin((a + b) / 2) * r * 0.93)
            line(rows, p[0], p[1], mid[0], mid[1], silk, 0.35)
            line(rows, mid[0], mid[1], q[0], q[1], silk, 0.35)
            if hash01(int(r), int(a * 10), 3) < 0.12:
                put(rows, mid[0], mid[1], (215, 225, 240))  # dew drop
        r *= 1.32


class SpiderScene:
    own_backdrop = True
    hud_keys = HUD_KEYS

    def __init__(self, settings=None) -> None:
        self.rng = random.Random()
        self.screen = PixelScreen()
        self.size = (0, 0)
        self.wall: Frame = []
        self.fantasy: Optional[bool] = None
        self.spiders: List[Spider] = []
        self.unit = 6.0

    def _resize(self, ctx: Context) -> None:
        self.size = (ctx.cols, ctx.rows)
        w, h = ctx.cols, ctx.rows * 2
        self.wall = paint_wall(w, h, ctx.fantasy)
        self.fantasy = ctx.fantasy
        self.unit = max(4.0, min(14.0, min(w, h) / 9.5))
        self.screen = PixelScreen()
        if not self.spiders:
            self.add(w, h, 1.0)

    def add(self, w: int, h: int, size: float) -> None:
        if len(self.spiders) < MAX_SPIDERS:
            x = self.rng.uniform(0.2, 0.8) * w
            self.spiders.append(Spider(x, self.rng.uniform(0.35, 0.6) * h, self.unit * size, self.rng))

    def _cursor(self, ctx: Context) -> Optional[Point]:
        if ctx.idle > 5 or not ctx.source.startswith(("mouse", "screen")):
            return None
        x, y = ctx.target[0] + 0.5, ctx.target[1] * 2 + 1
        w, h = self.size[0], self.size[1] * 2
        return (x, y) if 0 <= x < w and 0 <= y < h else None

    def update(self, ctx: Context) -> None:
        if self.size != (ctx.cols, ctx.rows) or self.fantasy != ctx.fantasy:
            self._resize(ctx)
        bounds = (float(ctx.cols), ctx.rows * 2.0)
        cursor = self._cursor(ctx)
        for i, sp in enumerate(self.spiders):
            goal = None
            if cursor is not None:  # surround the cursor, each from its own side
                a = i * 2.4 + 0.6
                goal = (cursor[0] + math.cos(a) * sp.u * (0.3 + 0.9 * (i > 0)),
                        cursor[1] + math.sin(a) * sp.u * (0.3 + 0.9 * (i > 0)))
            if sp.flee > 0:
                goal = sp.goal
            px = py = 0.0
            for other in self.spiders:
                if other is not sp:
                    dx, dy = sp.x - other.x, sp.y - other.y
                    d = math.hypot(dx, dy) or 1.0
                    if d < 3.0 * sp.u:
                        px += dx / d * (3.0 * sp.u - d) * 3
                        py += dy / d * (3.0 * sp.u - d) * 3
            sp.update(ctx.dt, ctx.time, goal, bounds, cursor is not None, (px, py))

    def scare(self, x: Optional[float] = None, y: Optional[float] = None) -> None:
        for sp in self.spiders:
            if sp.state == "drop":
                continue
            ox, oy = (x, y) if x is not None else (sp.x - math.cos(sp.h), sp.y - math.sin(sp.h))
            dx, dy = sp.x - ox, sp.y - oy
            d = math.hypot(dx, dy) or 1.0
            sp.flee = 1.1
            sp.goal = (sp.x + dx / d * sp.u * 12, sp.y + dy / d * sp.u * 12)
            sp.lure_t = 0.0

    def handle(self, ev, ctx: Context) -> None:
        w, h = self.size[0], self.size[1] * 2
        if isinstance(ev, Mouse) and ev.kind == "press":
            x, y = ev.x + 0.5, ev.y * 2 + 1
            hit = [sp for sp in self.spiders if sp.contains(x, y) or sp.contains(x, y + 1)]
            if hit:
                self.scare(x, y)
            else:
                for sp in self.spiders:
                    sp.lure, sp.lure_t, sp.pause = (x, y), 2.5, 0.0
        elif isinstance(ev, Key):
            if ev.name in ("+", "="):
                self.add(w, h, self.rng.uniform(0.55, 1.0))
            elif ev.name in ("-", "_") and len(self.spiders) > 1:
                self.spiders.pop()
            elif ev.name == " ":
                self.scare()
        return None

    def draw(self, canvas: Canvas, ctx: Context) -> None:
        if self.size != (ctx.cols, ctx.rows) or self.fantasy != ctx.fantasy:
            self._resize(ctx)
        frame = [row[:] for row in self.wall]
        for sp in sorted(self.spiders, key=lambda s: s.u):
            draw_spider(frame, sp, ctx.time, ctx.fantasy)
        self.screen.present(canvas, ctx.palette, frame)
