"""The eye scenes: one giant eye, a pair, and a swarm."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .canvas import Canvas
from .context import Context
from .eye import EyeState
from .inputs import Key, Mouse
from .atmosphere import heartbeat
from .render import CELL_ASPECT, Look, render_eye, smooth
from .settings import Settings
from .textures import IRIS_PRESETS

SCARY_IRISES = ("Hellfire", "Blood Moon", "Dragon Gold", "Crimson", "Cat Gold", "Toxic")

SLEEP_AFTER = 40.0  # seconds without input before the eye gets drowsy
SCENES = {"eye": "The Eye", "pair": "Pair of Eyes", "swarm": "Eye Swarm", "lake": "Sunset Swing", "spider": "The Spider"}


def make_scene(kind: str, settings: Settings):
    """Build the screen for a scene name from SCENES."""
    if kind == "lake":
        from .lake import LakeScene
        return LakeScene(settings)
    if kind == "spider":
        from .spider import SpiderScene
        return SpiderScene(settings)
    return EyeScene(kind, settings)


@dataclass
class EyeSlot:
    ax: int
    ay: int
    w: float
    side: int
    brow: bool
    state: EyeState
    iris: str
    seed: int
    look: Optional[Look] = None


class Particle:
    def __init__(self, x: float, y: float, ch: str) -> None:
        self.x, self.y, self.ch, self.age = x, y, ch, 0.0


class EyeScene:
    def __init__(self, kind: str, settings: Settings) -> None:
        self.kind = kind
        self.eyes: List[EyeSlot] = []
        self.size: Tuple[int, int] = (0, 0)
        self.rng = random.Random()
        self.particles: List[Particle] = []
        self._looks_for: Optional[Settings] = None
        self._sleeping = False
        self.shake = 0.0

    # -- layout -------------------------------------------------------------
    def _layout(self, ctx: Context) -> None:
        cols, rows = ctx.cols, ctx.rows - (1 if ctx.settings.hud == "On" else 0)
        self.size = (ctx.cols, ctx.rows)
        blink = ctx.settings.blink
        if self.kind == "eye":
            w = max(4.0, min(50.0, (cols - 2) / 3.3, (rows - 1) * CELL_ASPECT / 2.85))
            self.eyes = [self._slot(cols // 2, rows / 2, w, 1, True, ctx.settings.iris, 1, blink)]
        elif self.kind == "pair":
            w = max(4.0, min((cols - 2) / 5.8, (rows - 1) * CELL_ASPECT / 2.6))
            gap = int(round(1.45 * w))
            self.eyes = [
                self._slot(cols // 2 - gap, rows / 2, w, 1, True, ctx.settings.iris, 2, blink),
                self._slot(cols // 2 + gap, rows / 2, w, -1, True, ctx.settings.iris, 2, blink),
            ]
        else:
            self.eyes = self._swarm_layout(cols, rows, ctx.settings)
        self._looks_for = None

    def _slot(self, ax: int, mid_y: float, w: float, side: int, brow: bool,
              iris: str, seed: int, blink: str) -> EyeSlot:
        yc = -0.2 if brow else -0.04  # visual centre of the drawing relative to the eye
        ay = int(round(mid_y - yc * w / CELL_ASPECT))
        state = EyeState(seed * 101 + ax * 7 + ay, blink)
        return EyeSlot(ax, ay, w, side, brow, state, iris, seed)

    def _swarm_layout(self, cols: int, rows: int, settings: Settings) -> List[EyeSlot]:
        base = max(4, min(9, int(min(cols, rows * CELL_ASPECT) / 9)))
        cell_w = 2.8 * base
        cell_h = 1.95 * base / CELL_ASPECT + 1
        nx, ny = max(1, int(cols // cell_w)), max(1, int(rows // cell_h))
        presets = list(SCARY_IRISES if settings.theme == "Dark Fantasy" else IRIS_PRESETS)
        palette = [settings.iris] + self.rng.sample(presets, min(4, len(presets)))
        slots = []
        for j in range(ny):
            for i in range(nx):
                w = base + self.rng.choice((-1, 0, 0, 1))
                x = (i + 0.5) * cols / nx + self.rng.uniform(-0.12, 0.12) * cell_w
                y = (j + 0.5) * rows / ny + self.rng.uniform(-0.1, 0.1) * cell_h
                k = self.rng.randrange(len(palette))
                slots.append(self._slot(int(x), y, w, self.rng.choice((1, -1)), False,
                                        palette[k], k % 3, settings.blink))
        return slots

    def _ensure_looks(self, s: Settings) -> None:
        if self._looks_for == s:
            return
        for e in self.eyes:
            iris = s.iris if self.kind != "swarm" else e.iris
            e.look = Look(iris, s.pupil, s.skin, s.veins, e.seed, e.brow, s.sclera, s.theme)
            e.state.set_blink_rate(s.blink)
        self._looks_for = s

    # -- behaviour ----------------------------------------------------------
    def update(self, ctx: Context) -> None:
        if self.size != (ctx.cols, ctx.rows) or not self.eyes:
            self._layout(ctx)
        self._ensure_looks(ctx.settings)
        tx, ty = ctx.target
        drowsy_goal = 1.0 if (ctx.settings.idle == "Wander + Sleep" and ctx.idle > SLEEP_AFTER) else 0.0
        waking = drowsy_goal == 0 and self._sleeping
        self._sleeping = drowsy_goal > 0
        fantasy = ctx.fantasy
        self.shake = max(0.0, self.shake - ctx.dt)
        ctx.rage = max((e.state.rage for e in self.eyes), default=0.0)
        for i, e in enumerate(self.eyes):
            dx = tx - e.ax
            dy = (ty - e.ay) * CELL_ASPECT
            depth = max(20.0, 1.9 * e.w)
            e.state.look(math.atan2(dx, depth), math.atan2(-dy, depth))
            near = math.hypot(dx, dy) / e.w
            pupil_goal = 0.40 - 0.13 * smooth(1.6, 0.3, near)
            st = e.state
            if fantasy:  # it narrows its eye as you come closer, and its heart beats
                st.narrow_goal = smooth(1.5, 0.35, near)
                offset = 0.0 if self.kind != "swarm" else i * 0.37
                st.pulse = heartbeat(ctx.time + offset, st.rage)
            else:
                st.narrow_goal, st.pulse = 0.0, 0.0
            if waking and st.drowsy > 0.3:
                st.startle_now()
            st.drowsy += (drowsy_goal - st.drowsy) * min(1.0, ctx.dt * (0.18 if drowsy_goal else 3.0))
            st.update(ctx.dt, pupil_goal)
        self._update_particles(ctx)

    def _update_particles(self, ctx: Context) -> None:
        if self._sleeping and self.eyes and self.eyes[0].state.drowsy > 0.85:
            if self.rng.random() < ctx.dt * (1.2 if self.kind != "swarm" else 3.0):
                e = self.rng.choice(self.eyes)
                x = e.ax + e.w * self.rng.uniform(0.5, 1.0) * -e.side
                self.particles.append(Particle(x, e.ay - e.w * 0.5 / CELL_ASPECT, self.rng.choice("zzZ")))
        for p in self.particles:
            p.age += ctx.dt
            p.y -= ctx.dt * 2.2
            p.x += math.sin(p.age * 3 + p.y) * ctx.dt * 2.0
        self.particles = [p for p in self.particles if p.age < 3.5 and p.y > 0]

    def handle(self, ev, ctx: Context) -> Optional[str]:
        if isinstance(ev, Mouse):
            if ev.kind == "press":
                hit = self._eye_at(ev.x, ev.y)
                if hit is not None:
                    hit.state.poke()
                    hit.state.rage = 1.0
                else:
                    for e in self.eyes:
                        e.state.startle_now()
                self.shake = 0.35 if ctx.fantasy else 0.0
            elif ev.kind in ("scroll-up", "scroll-down"):
                step = 0.04 if ev.kind == "scroll-up" else -0.04
                for e in self.eyes:
                    e.state.pupil_bias = max(-0.3, min(0.3, e.state.pupil_bias + step))
            return None
        if not isinstance(ev, Key):
            return None
        name = ev.name.lower() if len(ev.name) == 1 else ev.name
        if name == "b":
            for e in self.eyes:
                e.state.blink_now()
        elif name == " ":
            for e in self.eyes:
                e.state.startle_now()
        elif name == "r" and self.kind == "swarm":
            self.eyes = []  # reshuffle
        return None

    def _eye_at(self, x: int, y: int) -> Optional[EyeSlot]:
        for e in reversed(self.eyes):
            dx = (x + 0.5 - e.ax) / e.w
            dy = (y + 0.5 - e.ay) * CELL_ASPECT / e.w
            if dx * dx + (dy / 0.55) ** 2 < 1:
                return e
        return None

    # -- drawing ------------------------------------------------------------
    def fog_zones(self):
        """Ellipses (cells) that the fog should leave dark: the eyes sit in a void."""
        if self.kind == "swarm":
            return ()
        return tuple((e.ax, e.ay - 0.2 * e.w / CELL_ASPECT, 1.45 * e.w, 1.25 * e.w / CELL_ASPECT) for e in self.eyes)

    def draw(self, canvas: Canvas, ctx: Context) -> None:
        style = ctx.settings.style
        jx = self.rng.choice((-1, 0, 1)) if self.shake > 0 else 0
        if ctx.fantasy and ctx.atmo is not None and self.kind == "eye" and self.eyes:
            e = self.eyes[0]
            glow = min(1.0, 0.35 + 0.45 * e.state.pulse + e.state.rage)
            ctx.atmo.draw_runes(canvas, ctx.palette, ctx.time, e.ax + jx, e.ay - 0.2 * e.w / CELL_ASPECT,
                                1.62 * e.w, 1.36 * e.w / CELL_ASPECT, glow)
        for e in self.eyes:
            render_eye(canvas, ctx.palette, style, e.ax + jx, e.ay, e.w, e.side, e.state, e.look)
        for p in self.particles:
            fade = 1 - p.age / 3.5
            v = int(120 + 135 * fade)
            canvas.put(int(p.x), int(p.y), p.ch, ctx.palette.style((v, v, min(255, v + 30))))
