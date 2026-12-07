"""Sunset Swing: a swing under a tree by a lake at sunset, while the seasons turn.

Spring brings blossom, a rainbow and a light shower; summer fireflies and the most
butterflies; autumn wind and falling leaves; winter snow and a frozen lake. The
butterflies dance around your cursor and rest on flowers when you leave them be.
"""
from __future__ import annotations

import math
import random
from typing import List, Optional, Tuple

from .canvas import Canvas
from .context import Context
from .inputs import Key, Mouse
from .lake_paint import SEASONS, LakeLayout, PaintJob, Painting, Season
from .pixels import RGB, Frame, PixelScreen, blend, line, mix, put, scale

SEASON_LEN = 30.0  # seconds per season, the last FADE of them blending into the next
FADE = 6.0
BUTTERFLIES = (5, 7, 2, 0)  # how many fly in spring, summer, autumn, winter
SWING_W0 = 2.1  # natural frequency of the swing (rad/s)

# 7x5 butterfly sprites: a wing, b wing pattern, e wing edge, k body
OPEN = ("eaa.aae", "abakaba", "eaakaae", ".ebkbe.", "..e.e..")
HALF = (".ea.ae.", ".abkba.", ".eakae.", "..bkb..")
SHUT = ("..aa...", "..ak...", "...k...")
FLAP = (OPEN, HALF, SHUT, HALF)
REST = (OPEN, OPEN, OPEN, HALF, SHUT, SHUT, HALF)
SPECIES = (
    {"a": (244, 132, 20), "b": (255, 240, 220), "e": (30, 20, 14), "k": (24, 16, 10)},     # monarch
    {"a": (60, 140, 255), "b": (160, 224, 255), "e": (20, 30, 64), "k": (20, 20, 32)},     # blue morpho
    {"a": (250, 120, 172), "b": (255, 224, 240), "e": (124, 40, 84), "k": (64, 30, 40)},   # rose
    {"a": (250, 230, 80), "b": (255, 168, 60), "e": (140, 118, 30), "k": (60, 50, 20)},    # brimstone
    {"a": (246, 246, 240), "b": (64, 64, 64), "e": (162, 162, 172), "k": (50, 50, 50)},    # cabbage white
    {"a": (40, 200, 140), "b": (20, 90, 80), "e": (10, 30, 30), "k": (10, 20, 20)},        # emerald
)
HUD_KEYS = " Esc menu  N next season  F freeze season  Space push swing  Click scatter  H hide"


class Butterfly:
    def __init__(self, x: float, y: float, rng: random.Random) -> None:
        self.x, self.y = x, y
        self.vx, self.vy = 0.0, 0.0
        self.colors = rng.choice(SPECIES)
        self.phase = rng.uniform(0, 6.28)
        self.seed = rng.uniform(0, 6.28)
        self.state = "fly"  # fly, rest, flee
        self.timer = 0.0
        self.target: Optional[Tuple[float, float]] = None
        self.to_flower = False
        self.leaving = False


class Mote:
    """A rain drop, snowflake, leaf, petal or firefly."""
    __slots__ = ("kind", "x", "y", "vx", "vy", "land", "age", "life", "phase", "color")

    def __init__(self, kind: str, x: float, y: float, vx: float, vy: float, land: float,
                 life: float, phase: float, color: RGB) -> None:
        self.kind, self.x, self.y, self.vx, self.vy = kind, x, y, vx, vy
        self.land, self.age, self.life, self.phase, self.color = land, 0.0, life, phase, color


class LakeScene:
    own_backdrop = True
    hud_keys = HUD_KEYS

    def __init__(self, settings=None) -> None:
        self.rng = random.Random()
        self.screen = PixelScreen()
        self.layout: Optional[LakeLayout] = None
        self.size = (0, 0)
        self.paint: List[Optional[Painting]] = [None] * 4
        self.jobs: List[Optional[PaintJob]] = [None] * 4
        self.comp: Optional[Painting] = None
        self.comp_key: Tuple[int, int, float] = (-1, -1, -1.0)
        self.clock = 0.0
        self.frozen = False
        self.theta, self.omega, self.kick = 0.25, 0.0, 0.0
        self.butterflies: List[Butterfly] = []
        self.motes: List[Mote] = []
        self.birds: List[List[float]] = []
        self.bird_timer = 4.0
        self.blades: List[Tuple[float, float, float, float, int]] = []
        self.weights = [1.0, 0.0, 0.0, 0.0]

    # -- seasons --------------------------------------------------------------
    def _season_pos(self) -> Tuple[int, int, float]:
        idx = int(self.clock // SEASON_LEN) % 4
        local = self.clock % SEASON_LEN
        w = 0.0 if local < SEASON_LEN - FADE else (local - (SEASON_LEN - FADE)) / FADE
        return idx, (idx + 1) % 4, w * w * (3 - 2 * w)

    def _painting(self, i: int, budget: Optional[float]) -> Optional[Painting]:
        if self.paint[i] is None:
            if self.jobs[i] is None:
                self.jobs[i] = PaintJob(self.layout, SEASONS[i])
            if self.jobs[i].run(budget):
                self.paint[i], self.jobs[i] = self.jobs[i].result, None
        return self.paint[i]

    def _composite(self, cur: int, nxt: int, w: float) -> Painting:
        a = self._painting(cur, None)
        if w <= 0.001:
            self._painting(nxt, 0.004)  # prepare the next season a little each frame
            return a
        b = self._painting(nxt, None)
        key = (cur, nxt, round(w * 25) / 25)
        if self.comp is None or self.comp_key != key:
            k = key[2]
            rows = [[mix(p, q, k) for p, q in zip(ra, rb)] for ra, rb in zip(a.rows, b.rows)]
            wrows = {y: [mix(p, q, k) for p, q in zip(ra, b.wrows[y])] for y, ra in a.wrows.items()}
            self.comp, self.comp_key = Painting(rows, a.water if k < 0.5 else b.water, wrows), key
        return self.comp

    def _relayout(self, cols: int, rows: int) -> None:
        self.size = (cols, rows)
        self.layout = L = LakeLayout(cols, rows * 2)
        self.paint, self.jobs, self.comp = [None] * 4, [None] * 4, None
        self.screen = PixelScreen()
        rng = random.Random(77)
        w, h = L.w, L.h
        blades = []
        for _ in range(int(w * 0.9)):  # grass along the shore and across the meadow
            x = rng.uniform(0, w)
            sh = L.shore[min(w - 1, int(x))]
            blades.append((x, sh + rng.uniform(0.3, (h - sh) * 0.7), rng.uniform(1.5, 0.05 * h), rng.uniform(0, 6.3), 0))
        for _ in range(int(w * 0.3)):  # tall dark grass right in front of you
            blades.append((rng.uniform(0, w), h - rng.uniform(0, 0.03 * h), rng.uniform(0.05 * h, 0.12 * h),
                           rng.uniform(0, 6.3), 1))
        for _ in range(6):  # reeds where the meadow meets the water
            cx = rng.uniform(0.48, 0.95) * w
            for _ in range(rng.randint(3, 5)):
                x = cx + rng.uniform(-2.5, 2.5)
                blades.append((x, L.shore[min(w - 1, int(x))] + 0.5, rng.uniform(0.08, 0.13) * h, rng.uniform(0, 6.3), 2))
        self.blades = sorted(blades, key=lambda b: b[1])
        self.butterflies = [b for b in self.butterflies if 0 <= b.x < w and 0 <= b.y < h]

    # -- update ---------------------------------------------------------------
    def update(self, ctx: Context) -> None:
        if self.size != (ctx.cols, ctx.rows) or self.layout is None:
            self._relayout(ctx.cols, ctx.rows)
        dt = ctx.dt
        if not self.frozen:
            self.clock += dt
        cur, nxt, w = self._season_pos()
        self.weights = [0.0] * 4
        self.weights[cur] += 1 - w
        self.weights[nxt] += w
        self._update_swing(dt)
        self._update_butterflies(dt, ctx)
        self._update_motes(dt, ctx.time)
        self._update_birds(dt)

    def _mixed(self, attr: str) -> float:
        return sum(wt * getattr(s, attr) for wt, s in zip(self.weights, SEASONS))

    def _update_swing(self, dt: float) -> None:
        target = 0.16 + 0.07 * self._mixed("wind") + self.kick
        self.kick = max(0.0, self.kick - dt * 0.05)
        amp = math.hypot(self.theta, self.omega / SWING_W0)
        sign = 1.0 if self.omega >= 0 else -1.0
        acc = -SWING_W0 ** 2 * math.sin(self.theta) - 0.12 * self.omega + 0.6 * (target - amp) * sign
        self.omega += acc * dt
        self.theta += self.omega * dt

    def push(self) -> None:
        self.kick = min(0.45, self.kick + 0.15)
        self.omega += 0.6 if self.omega >= 0 else -0.6

    def _cursor(self, ctx: Context) -> Optional[Tuple[float, float]]:
        if ctx.idle > 4 or not ctx.source.startswith(("mouse", "screen")):
            return None
        x, y = ctx.target[0] + 0.5, ctx.target[1] * 2 + 1
        L = self.layout
        return (x, y) if 0 <= x < L.w and 0 <= y < L.h else None

    def _update_butterflies(self, dt: float, ctx: Context) -> None:
        L, rng = self.layout, self.rng
        want = int(round(sum(wt * n for wt, n in zip(self.weights, BUTTERFLIES))))
        active = [b for b in self.butterflies if not b.leaving]
        if len(active) < want and rng.random() < dt * 1.5:
            side = rng.choice((-3.0, L.w + 3.0))
            self.butterflies.append(Butterfly(side, rng.uniform(0.45, 0.85) * L.h, rng))
        elif len(active) > want:
            active[0].leaving = True
        cursor = self._cursor(ctx)
        for b in self.butterflies:
            self._steer(b, dt, ctx.time, cursor)
        self.butterflies = [b for b in self.butterflies if not (b.leaving and not -8 < b.x < L.w + 8)]

    def _steer(self, b: Butterfly, dt: float, t: float, cursor: Optional[Tuple[float, float]]) -> None:
        L, rng = self.layout, self.rng
        if b.state == "rest":
            b.phase += dt * 2.0
            b.timer -= dt
            if b.timer > 0 and not b.leaving and (cursor is None or math.dist(cursor, (b.x, b.y)) > 14):
                return
            b.state, b.target, b.vy = "fly", None, -14.0
        b.phase += dt * 12.0
        if b.state == "flee":
            b.timer -= dt
            if b.timer <= 0:
                b.state = "fly"
        speed = 46.0 if b.state == "flee" else 17.0
        if b.leaving:
            goal = (-12.0 if b.x < L.w / 2 else L.w + 12.0, b.y - 10)
        elif cursor is not None and b.state != "flee":
            a = t * 1.4 + b.seed
            goal, b.target = (cursor[0] + math.cos(a) * 8, cursor[1] + math.sin(a * 1.3) * 5), None
        else:
            if b.target is None or math.dist(b.target, (b.x, b.y)) < 1.5:
                if b.target is not None and b.to_flower:
                    b.state, b.timer = "rest", rng.uniform(2.5, 7.0)
                    b.vx = b.vy = 0.0
                    b.target = None
                    return
                b.to_flower = rng.random() < 0.55
                b.target = rng.choice(L.flowers) if b.to_flower else \
                    (rng.uniform(0.05, 0.95) * L.w, rng.uniform(0.25, 0.85) * L.h)
            goal = b.target
        dx, dy = goal[0] - b.x, goal[1] - b.y
        d = math.hypot(dx, dy) or 1.0
        k = min(1.0, dt * 2.5)
        b.vx += (dx / d * speed * min(1.0, d / 6) - b.vx) * k + rng.uniform(-1, 1) * 60 * dt
        b.vy += (dy / d * speed * min(1.0, d / 6) - b.vy) * k + rng.uniform(-1, 1) * 60 * dt
        b.x += b.vx * dt
        b.y += b.vy * dt

    def scatter(self, x: float, y: float) -> None:
        for b in self.butterflies:
            dx, dy = b.x - x, b.y - y
            d = math.hypot(dx, dy) or 1.0
            b.state, b.timer, b.target = "flee", 1.2, (b.x + dx / d * 40, b.y + dy / d * 25 - 10)
            b.vx, b.vy = dx / d * 50, dy / d * 50 - 20

    def _update_motes(self, dt: float, t: float) -> None:
        L, rng, wts = self.layout, self.rng, self.weights
        w, h, hz = L.w, L.h, L.horizon
        wind = self._mixed("wind")
        spawn = (("rain", wts[0] * 0.55 * w), ("petal", wts[0] * 0.05 * w), ("leaf", wts[2] * 0.09 * w),
                 ("snow", wts[3] * 0.42 * w))
        for kind, rate in spawn:
            n = rate * dt
            for _ in range(int(n) + (1 if rng.random() < n % 1 else 0)):
                self.motes.append(self._new_mote(kind, wind))
        flies = sum(1 for m in self.motes if m.kind == "fly")
        if flies < int(wts[1] * 16) and rng.random() < dt * 4:
            self.motes.append(Mote("fly", rng.uniform(0, w), rng.uniform(hz - 0.12 * h, h - 3), 0, 0, h,
                                   rng.uniform(6, 12), rng.uniform(0, 6.3), (220, 255, 120)))
        alive = []
        for m in self.motes:
            m.age += dt
            if m.kind == "fly":
                m.vx += rng.uniform(-1, 1) * 30 * dt - m.vx * dt
                m.vy += rng.uniform(-1, 1) * 30 * dt - m.vy * dt
            elif m.kind in ("leaf", "petal", "snow"):
                m.vx = wind * (10 if m.kind != "snow" else 3) + math.sin(t * 1.9 + m.phase) * (7 if m.kind != "snow" else 4)
            m.x += m.vx * dt
            m.y += m.vy * dt
            if m.y >= m.land:
                if m.kind == "rain" and self._is_water(m.x, m.land):
                    alive.append(Mote("splash", m.x, m.land, 0, 0, h + 1, 0.35, 0, (220, 230, 250)))
                continue
            if m.age < m.life and -4 < m.x < w + 4:
                alive.append(m)
        self.motes = alive

    def _new_mote(self, kind: str, wind: float) -> Mote:
        L, rng = self.layout, self.rng
        w, h, hz = L.w, L.h, L.horizon
        land = rng.uniform(hz, h)
        if kind == "rain":
            return Mote(kind, rng.uniform(-10, w + 10), rng.uniform(-6, 0), -6 - 4 * wind, rng.uniform(70, 95),
                        land, 3.0, 0, (190, 200, 228))
        if kind == "snow":
            near = rng.random() < 0.3
            return Mote(kind, rng.uniform(-10, w + 10), rng.uniform(-4, 0), 0, rng.uniform(9, 15) if near else rng.uniform(4, 8),
                        land, 30.0, rng.uniform(0, 6.3), (255, 255, 255) if near else (214, 220, 240))
        cx, cy, r, _ = rng.choice(L.clusters)
        colors = SEASONS[2].leaves if kind == "leaf" else ((255, 196, 220), (255, 232, 240), (250, 160, 196))
        return Mote(kind, cx + rng.uniform(-r, r), cy + rng.uniform(-r, r), 0, rng.uniform(6, 13),
                    max(land, L.shore[min(w - 1, max(0, int(cx)))]), 20.0, rng.uniform(0, 6.3), rng.choice(colors))

    def _is_water(self, x: float, y: float) -> bool:
        L = self.layout
        xi, yi = int(x), int(y)
        return 0 <= xi < L.w and L.horizon <= yi < L.shore[xi]

    def _update_birds(self, dt: float) -> None:
        L, rng = self.layout, self.rng
        self.bird_timer -= dt
        if self.bird_timer <= 0 and self.weights[3] < 0.5:
            self.bird_timer = rng.uniform(12, 25)
            going_right = rng.random() < 0.5
            x0 = -6.0 if going_right else L.w + 6.0
            y0 = rng.uniform(0.12, 0.32) * L.h
            v = (13.0 if going_right else -13.0) * rng.uniform(0.8, 1.2)
            vee = self.weights[2] > 0.5  # geese migrate in a V in autumn
            for i in range(rng.randint(3, 7)):
                k = (i + 1) // 2 * (1 if i % 2 else -1)
                dx = -abs(k) * 3.0 * (1 if going_right else -1) if vee else rng.uniform(-8, 8)
                self.birds.append([x0 + dx, y0 + (k * 1.5 if vee else rng.uniform(-3, 3)), v, rng.uniform(0, 6.3)])
        for b in self.birds:
            b[0] += b[2] * dt
            b[3] += dt * 7
        self.birds = [b for b in self.birds if -12 < b[0] < L.w + 12]

    # -- input ------------------------------------------------------------------
    def handle(self, ev, ctx: Context) -> None:
        if isinstance(ev, Mouse):
            if ev.kind == "press" and self.layout is not None:
                x, y = ev.x + 0.5, ev.y * 2 + 1
                seat_x = sum(px for px, _ in self.layout.pivots) / 2 + self.layout.rope * math.sin(self.theta)
                seat_y = self.layout.pivots[0][1] + self.layout.rope
                if math.hypot(x - seat_x, y - seat_y) < 10:
                    self.push()
                self.scatter(x, y)
            return None
        if isinstance(ev, Key):
            name = ev.name.lower() if len(ev.name) == 1 else ev.name
            if name == "n":
                idx, _, w = self._season_pos()
                start = idx * SEASON_LEN + (SEASON_LEN - FADE)
                self.clock = start if w == 0 else (idx + 1) * SEASON_LEN
            elif name == "f":
                self.frozen = not self.frozen
            elif name == " ":
                self.push()
        return None

    # -- drawing ------------------------------------------------------------------
    def draw(self, canvas: Canvas, ctx: Context) -> None:
        if self.layout is None or self.size != (ctx.cols, ctx.rows):
            self.update(ctx)
        cur, nxt, w = self._season_pos()
        comp = self._composite(cur, nxt, w)
        frame = [row[:] for row in comp.rows]
        t = ctx.time
        self._draw_water(frame, comp, t)
        self._draw_birds(frame)
        self._draw_swing(frame)
        self._draw_grass(frame, t)
        self._draw_motes(frame, t)
        self._draw_butterflies(frame, t)
        self.screen.present(canvas, ctx.palette, frame)
        self._draw_label(canvas, ctx, frame, cur, nxt, w)

    def _draw_water(self, frame: Frame, comp: Painting, t: float) -> None:
        L, rng = self.layout, self.rng
        hz, bottom = L.horizon, L.water_bottom
        calm = 1.0 - self._mixed("ice")
        for y in range(hz, bottom):
            k = (y - hz) / max(1, bottom - hz)
            s = int(round(calm * (0.3 + 2.0 * k) * math.sin(y * 0.85 - t * 1.8 + 1.3 * math.sin(y * 0.23 + t * 0.4))))
            if s == 0:
                continue
            base = comp.wrows[y]
            shifted = [base[0]] * s + base[:-s] if s > 0 else base[-s:] + [base[-1]] * -s
            frame[y] = [sv if m else fv for sv, fv, m in zip(shifted, frame[y], comp.water[y])]
        sx = L.sun[0]
        for _ in range(int(10 + 16 * calm)):  # sun glitter on the water
            y = int(rng.uniform(hz, min(bottom, hz + 0.28 * L.h)))
            x = int(rng.gauss(sx, 1.5 + (y - hz) * 0.45))
            if 0 <= x < L.w - 1 and comp.water[y][x]:
                glint = (255, 236, 196)
                blend(frame, x, y, glint, 0.9)
                if calm > 0.5:
                    blend(frame, x + 1, y, glint, 0.5)

    def _draw_birds(self, frame: Frame) -> None:
        dark = (40, 26, 44)
        for x, y, _v, ph in self.birds:
            up = math.sin(ph) > 0
            put(frame, x, y, dark)
            put(frame, x - 1, y - 1 if up else y + 1, dark)
            put(frame, x + 1, y - 1 if up else y + 1, dark)

    def _draw_swing(self, frame: Frame) -> None:
        L = self.layout
        rope_c = mix((196, 160, 110), SEASONS[0].glow, 0.15)
        wood = (136, 88, 50)
        vines = self.weights[0] + self.weights[1]
        ends = []
        sin_t, cos_t = math.sin(self.theta), math.cos(self.theta)
        for px, py in L.pivots:
            ex, ey = px + L.rope * sin_t, py + L.rope * cos_t
            line(frame, px, py, ex, ey, rope_c)
            if vines > 0.3:  # leafy vine wound round the ropes in spring and summer
                n = int(L.rope)
                for i in range(2, n, 3):
                    k = i / L.rope
                    flower = (255, 190, 220) if (i // 3) % 3 == 0 and self.weights[0] > 0.5 else (90, 170, 70)
                    put(frame, px + (ex - px) * k + (1 if i % 2 else -1) * 0.6, py + (ey - py) * k, flower)
            ends.append((ex, ey))
        (x0, y0), (x1, y1) = ends
        line(frame, x0 - 1.5, y0, x1 + 1.5, y1, scale(wood, 1.25))
        line(frame, x0 - 1.5, y0 + 1, x1 + 1.5, y1 + 1, scale(wood, 0.7))
        if self.weights[3] > 0.5:
            line(frame, x0 - 1, y0 - 1, x1 + 1, y1 - 1, (240, 244, 255))

    def _draw_grass(self, frame: Frame, t: float) -> None:
        wts = self.weights
        blade = (0.0, 0.0, 0.0)
        for wt, s in zip(wts, SEASONS):
            blade = tuple(a + wt * b for a, b in zip(blade, s.blade))
        wind = self._mixed("wind")
        tall = 1.0 - 0.6 * wts[3]  # buried under snow in winter
        gust = 0.6 + 0.4 * math.sin(t * 0.37)
        for x, yb, hgt, ph, kind in self.blades:
            hh = hgt * (tall if kind != 2 else 1.0)
            n = int(hh)
            if n < 1:
                continue
            sway = hh * wind * gust * (0.12 + 0.22 * math.sin(t * 1.9 + ph + x * 0.05))
            top = blade if kind != 1 else scale(blade, 0.45)
            root = scale(top, 0.45)
            for i in range(n + 1):
                k = i / n
                put(frame, x + sway * k * k, yb - i, mix(root, top, k))
            if kind == 2:  # cattail head
                hx, hy = x + sway, yb - n
                put(frame, hx, hy, (110, 66, 36))
                put(frame, hx, hy - 1, (240, 244, 255) if wts[3] > 0.5 else (92, 54, 30))

    def _draw_motes(self, frame: Frame, t: float) -> None:
        for m in self.motes:
            if m.kind == "rain":
                blend(frame, m.x, m.y, m.color, 0.55)
                blend(frame, m.x + m.vx * 0.012, m.y - 1, m.color, 0.3)
            elif m.kind == "splash":
                a = 1 - m.age / m.life
                r = 0.5 + m.age * 5
                blend(frame, m.x - r, m.y, m.color, 0.6 * a)
                blend(frame, m.x + r, m.y, m.color, 0.6 * a)
            elif m.kind == "snow":
                put(frame, m.x, m.y, m.color)
            elif m.kind == "fly":
                glow = max(0.0, math.sin(t * 2.2 + m.phase)) ** 3
                if glow > 0.05:
                    blend(frame, m.x, m.y, m.color, glow)
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        blend(frame, m.x + dx, m.y + dy, (160, 220, 80), 0.3 * glow)
            else:  # leaf or petal, tumbling so it flashes light and dark
                put(frame, m.x, m.y, m.color if math.sin(t * 7 + m.phase) > 0 else scale(m.color, 0.6))

    def _draw_butterflies(self, frame: Frame, t: float) -> None:
        for b in self.butterflies:
            frames = REST if b.state == "rest" else FLAP
            sprite = frames[int(b.phase) % len(frames)]
            bob = 0.0 if b.state == "rest" else math.sin(b.phase * 0.5) * 0.8
            x0, y0 = int(b.x) - 3, int(b.y + bob) - len(sprite) + 1
            for j, row in enumerate(sprite):
                for i, ch in enumerate(row):
                    if ch != ".":
                        put(frame, x0 + i, y0 + j, b.colors[ch])

    def _draw_label(self, canvas: Canvas, ctx: Context, frame: Frame, cur: int, nxt: int, w: float) -> None:
        s: Season = SEASONS[nxt if w > 0.5 else cur]
        year = (self.clock % (4 * SEASON_LEN)) / (4 * SEASON_LEN)
        bar_n = 16
        bar = "".join("●" if i == int(year * bar_n) else "·" for i in range(bar_n))
        text = "  %s  %s%s " % (s.name, bar, "  (frozen)" if self.frozen else "")
        for i, ch in enumerate(text):
            x = 1 + i
            if x >= canvas.w:
                break
            bg = mix(frame[0][x], frame[1][x], 0.5) if len(frame) > 1 else (0, 0, 0)
            fg = s.label if i < len(s.name) + 2 else (230, 230, 240)
            canvas.put(x, 0, ch, ctx.palette.style(fg, scale(bg, 0.55), bold=i < len(s.name) + 2))
