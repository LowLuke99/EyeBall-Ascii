"""Procedural eye rasterizer.

The eyeball is a real sphere: every sample gets a surface normal, the iris is a
disc on that sphere around the gaze vector (so it foreshortens into an ellipse
when the eye turns), the specular glint is fixed in screen space (as on a real
wet eye), and the eyelids are almond curves that follow gaze, blink and mood.

Normalized coordinates: X in [-1, 1] spans the eye opening, Y points down,
both in the same visual units (rows are scaled by the cell aspect ratio).
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

from .canvas import Canvas
from .color import Palette, clamp8
from .eye import EyeState
from .textures import IRIS_A, IRIS_PRESETS, IRIS_R, SCLERA_PRESETS, SKIN_PRESETS, VEIN_A, VEIN_C, VEIN_COS_HI, VEIN_COS_LO, make_iris, make_veins

CELL_ASPECT = 2.05      # a terminal cell is about twice as tall as it is wide
SPHERE_R = 1.04
IRIS_S = 0.45           # sin of the iris' angular radius on the sphere
RAMP = " .'`^\",:;Il!i><~+_-?][}{1)(|tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$"
SKIN_RAMP = " ..,:;;-~=+*"
DARK_RAMP = " .:-=+*#%@"  # cleaner, grimmer shading for the dark-fantasy theme
TWO_PI = 2 * math.pi
BLACK = (0, 0, 0)
VEIN_AMOUNT = {"None": 0.0, "Subtle": 0.35, "Bloodshot": 0.8, "Horror": 1.4}


def _norm(x: float, y: float, z: float) -> Tuple[float, float, float]:
    m = math.sqrt(x * x + y * y + z * z)
    return x / m, y / m, z / m


LIGHT = _norm(-0.5, -0.6, 0.75)
H1 = _norm(LIGHT[0], LIGHT[1], LIGHT[2] + 1)
H2 = _norm(0.55 * 0.5, -0.35 * 0.5, 0.8 * 0.5 + 1)


def smooth(e0: float, e1: float, x: float) -> float:
    t = (x - e0) / (e1 - e0)
    t = 0.0 if t < 0 else 1.0 if t > 1 else t
    return t * t * (3 - 2 * t)


def mix(a, b, t: float):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def dir_char(dx: float, dy: float) -> str:
    """ASCII stroke for a direction in visual space (dy points down)."""
    a = math.degrees(math.atan2(dy, dx)) % 180
    if a < 22.5 or a >= 157.5:
        return "-"
    if a < 67.5:
        return "\\"
    if a < 112.5:
        return "|"
    return "/"


@lru_cache(maxsize=64)
def iris_texture(preset: str, seed: int):
    return make_iris(preset, seed)


@lru_cache(maxsize=64)
def vein_texture(seed: int):
    return make_veins(seed)


class Look:
    """Everything about how an eye looks (as opposed to what it is doing)."""

    def __init__(self, iris: str, pupil: str, skin: str, veins: str, seed: int, brow: bool = True,
                 sclera: str = "Human", theme: str = "Natural") -> None:
        self.iris = iris_texture(iris, seed)
        self.veins = vein_texture(seed)
        self.vein_amount = VEIN_AMOUNT.get(veins, 0.35)
        self.horror = veins == "Horror" and sclera == "Human"
        self.skin, self.hair = SKIN_PRESETS[skin]
        self.slit = pupil == "Slit"
        self.brow = brow
        self.sclera, self.void = SCLERA_PRESETS[sclera]
        self.fantasy = theme == "Dark Fantasy"
        self.cracks = self.fantasy and skin in ("Demon", "Ash", "Shadow", "Ghoul")
        self.glow = IRIS_PRESETS[iris][1] if self.fantasy else (0, 0, 0)
        self.hair_vis = (125, 38, 34) if self.fantasy else (150, 132, 122)  # hair tint readable on black
        if self.fantasy:
            self.lid_colors = ((140, 22, 18), (205, 40, 34), (95, 26, 22))
            self.margin_up, self.margin_lo = (34, 6, 6), (150, 18, 20)
        else:
            self.lid_colors = ((185, 95, 85), (205, 130, 120), (150, 105, 90))
            self.margin_up, self.margin_lo = (96, 46, 44), (204, 118, 112)


# ---------------------------------------------------------------------------
# Static geometry (depends only on size, mode and side)
# ---------------------------------------------------------------------------
class Geometry:
    def __init__(self, w: float, hd: bool, brow: bool, side: int) -> None:
        self.w, self.hd, self.side = w, hd, side
        self.sa = CELL_ASPECT / 2 if hd else CELL_ASPECT  # sample height in widths
        if brow:
            rx, ry, yc = 1.5, 1.3, -0.2
        else:
            rx, ry, yc = 1.36, 0.92, -0.04
        nc = int(math.ceil(rx * w)) + 1
        r0 = int(math.floor((yc - ry) * w / self.sa)) - 1
        r1 = int(math.ceil((yc + ry) * w / self.sa)) + 1
        if hd:  # keep sample rows aligned to cell pairs
            r0 -= r0 % 2
            r1 += 1 - (r1 % 2)
        self.cols = list(range(-nc, nc))
        self.col_x = [(dc + 0.5) / w for dc in self.cols]
        self.r0, self.r1 = r0, r1
        self.samples = []  # (ci, dc, dr, X, Y, sphere, shade, fade, noise, crack)
        R2 = SPHERE_R * SPHERE_R
        for dr in range(r0, r1 + 1):
            Y = (dr + 0.5) * self.sa / w
            for ci, dc in enumerate(self.cols):
                X = self.col_x[ci]
                e = (X / rx) ** 2 + ((Y - yc) / ry) ** 2
                fade = smooth(1.0, 0.68, e)
                if fade <= 0.002:
                    continue
                d2 = X * X + Y * Y
                sph = None
                if d2 < R2:
                    nx, ny, nz = X / SPHERE_R, Y / SPHERE_R, math.sqrt(R2 - d2) / SPHERE_R
                    dif = max(0.0, nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2])
                    s1 = max(0.0, nx * H1[0] + ny * H1[1] + nz * H1[2]) ** 90
                    s2 = max(0.0, nx * H2[0] + ny * H2[1] + nz * H2[2]) ** 260
                    sph = (nx, ny, nz, dif, s1, s2)
                sx, sy = X / 1.55, (Y + 0.12) / 1.15  # lid / brow-bone bulge for skin shading
                q = 1 - sx * sx - sy * sy
                if q > 0:
                    m = math.sqrt(sx * sx + sy * sy + q)
                    sdif = max(0.0, (sx * LIGHT[0] + sy * LIGHT[1] + math.sqrt(q) * LIGHT[2]) / m)
                else:
                    sdif = 0.2
                noise = math.sin(dc * 12.9898 + dr * 78.233) * 43758.5453
                noise = (noise - math.floor(noise)) * 2 - 1
                self.samples.append((ci, dc, dr, X, Y, sph, 0.32 + 0.68 * sdif, fade, noise, _crack(X, Y)))


def _crack(X: float, Y: float) -> float:
    """Static network of thin wavy ridges: glowing cracks in charred skin."""
    a = abs(math.sin(X * 6.3 + 2.1 * math.sin(Y * 4.7 + 1.3) + 0.8 * math.sin(X * 13.1)))
    b = abs(math.sin(Y * 7.9 - 1.7 * math.sin(X * 5.3 - 0.4) + 0.6 * math.sin(Y * 15.7 + X * 3)))
    ridge = max(0.0, 1 - min(a, b) * 6)
    mask = smooth(0.15, 0.65, 0.5 + 0.5 * math.sin(X * 3.1 + Y * 2.3 + math.sin(X * 1.7)))
    return ridge * mask


@lru_cache(maxsize=96)
def geometry(w: float, hd: bool, brow: bool, side: int) -> Geometry:
    return Geometry(w, hd, brow, side)


# ---------------------------------------------------------------------------
# Per-frame lid / brow curves
# ---------------------------------------------------------------------------
def lid_curves(X: float, side: int, eye: EyeState) -> Optional[Tuple[float, float, float]]:
    """(upper lid, lower lid, crease) Y at X, or None outside the opening."""
    if abs(X) >= 1.0:
        return None
    q = 1 - X * X
    tilt = 0.07 * X * side                      # inner corner sits lower
    up = q ** 0.8 * (1 + 0.08 * X * side)
    lo = q ** 0.9 * (1 - 0.10 * X * side)
    pitch = eye.pitch
    upper_rest = tilt - 0.62 * up - 0.22 * pitch * up  # lid follows gaze
    lower = tilt + 0.42 * lo - 0.10 * pitch * lo - 0.05 * eye.blink * lo
    closed = lower - 0.03 * q
    upper = closed + (upper_rest - closed) * eye.openness
    crease = upper_rest - 0.17 * up - 0.05 + 0.45 * (upper - upper_rest)
    return upper, lower, crease


class Frame:
    """Per-frame constants for one eye, shared by every sample."""

    def __init__(self, geo: Geometry, eye: EyeState, look: Look) -> None:
        cy, sy = math.cos(eye.yaw), math.sin(eye.yaw)
        cp, sp = math.cos(eye.pitch), math.sin(eye.pitch)
        self.g = (sy * cp, -sp, cy * cp)
        self.e1 = (cy, 0.0, -sy)
        self.e2 = (-sp * sy, -cp, -sp * cy)
        self.eye, self.look, self.side = eye, look, geo.side
        self.lids = [lid_curves(X, geo.side, eye) for X in geo.col_x]
        self.brow_dy = -0.15 * eye.startle + 0.08 * eye.drowsy - 0.08 * eye.pitch + 0.05 * eye.squint
        self.pupil = eye.pupil
        self.iris_cx, self.iris_cy = SPHERE_R * self.g[0], SPHERE_R * self.g[1]
        # How much light the iris throws on its surroundings (dark fantasy only).
        heat = (0.45 + 0.55 * eye.pulse + 0.8 * eye.rage) * (1 - 0.85 * eye.blink) * (1 - 0.7 * eye.drowsy)
        self.heat = heat if look.fantasy else 0.0
        self.ember = (0.3 + 0.7 * eye.pulse + eye.rage) if look.fantasy else 0.0


def _bloom(f: Frame, X: float, Y: float, rgb, strength: float):
    """Add the iris' glow, falling off with distance from it."""
    if f.heat <= 0:
        return rgb
    dx, dy = X - f.iris_cx, Y - f.iris_cy
    k = strength * f.heat / (1 + (dx * dx + dy * dy) / 0.12)
    g = f.look.glow
    return (rgb[0] + g[0] * k, rgb[1] + g[1] * k, rgb[2] + g[2] * k)


# ---------------------------------------------------------------------------
# Shading
# ---------------------------------------------------------------------------
def shade_eyeball(f: Frame, X: float, Y: float, sph, upper: float, lower: float, noise: float):
    """Returns (rgb, kind) with kind 'pupil', 'iris' or 'sclera'."""
    nx, ny, nz, dif, s1, s2 = sph
    g, e1, e2 = f.g, f.e1, f.e2
    cos_t = nx * g[0] + ny * g[1] + nz * g[2]
    u = nx * e1[0] + nz * e1[2]
    v = nx * e2[0] + ny * e2[1] + nz * e2[2]
    rho = math.sqrt(u * u + v * v)
    phi = math.atan2(v, u)
    look = f.look
    occ_up = smooth(0.0, 0.24, Y - upper)
    occ_lo = smooth(0.0, 0.10, lower - Y)
    shadow = (0.5 + 0.5 * occ_up) * (0.8 + 0.2 * occ_lo)
    cornea = cos_t > 0 and rho < IRIS_S * 1.08

    if cos_t > 0 and rho < IRIS_S:
        t = rho / IRIS_S
        p = f.pupil
        if look.slit:
            a, b = min(0.97, p * 1.9), p * 0.34 * (1 - 0.45 * f.eye.narrow)
            ca, sa_ = math.cos(phi), math.sin(phi)
            pr = a * b / math.sqrt((a * ca) ** 2 + (b * sa_) ** 2)
        else:
            pr = p
        if t < pr:
            rgb, kind = ((16.0, 0.0, 2.0) if look.fantasy else (5.0, 5.0, 9.0)), "pupil"
        else:
            rt = (t - pr) / (1 - pr)
            tex = look.iris[min(IRIS_R - 1, int(rt * IRIS_R))][int((phi / TWO_PI) * IRIS_A) % IRIS_A]
            caustic = max(0.0, (u * 0.6 - v * 0.8) / IRIS_S)  # light focused by the cornea
            if look.fantasy:  # the iris burns with its own light
                k = 1.45 * (0.75 + 0.25 * dif) * (1 + 0.4 * caustic * rt) * (0.55 + 0.45 * shadow) * (0.8 + 0.5 * f.heat)
                fire = max(0.0, 1 - rt / 0.22) * f.heat * 0.6  # molten ring around the pupil
                rgb = (tex[0] * k + 255 * fire, tex[1] * k + 150 * fire, tex[2] * k + 40 * fire)
            else:
                k = 1.55 * (0.72 + 0.28 * dif) * (1 + 0.55 * caustic * rt) * shadow
                rgb = (tex[0] * k, tex[1] * k, tex[2] * k)
            kind = "iris"
    else:
        rgb, kind = _sclera(f, X, Y, cos_t, phi, dif, shadow, noise), "sclera"

    spec = (s1 + 0.7 * s2) * 0.25
    if cornea:  # the cornea bulges, so its glints ride along with the iris
        cx, cy = (X - f.iris_cx) / (IRIS_S * 1.3), (Y - f.iris_cy) / (IRIS_S * 1.3)
        q = 1 - cx * cx - cy * cy
        if q > 0:
            cz = math.sqrt(q)
            c1 = cx * H1[0] + cy * H1[1] + cz * H1[2]
            c2 = cx * H2[0] + cy * H2[1] + cz * H2[2]
            spec += (c1 ** 90 if c1 > 0 else 0.0) * 1.2 + (c2 ** 260 if c2 > 0 else 0.0) * 0.8
    spec *= occ_up
    if spec > 0.004:
        rgb = (rgb[0] + 255 * spec, rgb[1] + 255 * spec, rgb[2] + 250 * spec)
    return rgb, kind, spec


def _sclera(f: Frame, X: float, Y: float, cos_t: float, phi: float, dif: float, shadow: float, noise: float):
    look = f.look
    rgb = look.sclera if not look.horror else (232.0, 196.0, 186.0)
    ax = abs(X)
    corner = (90, 10, 12) if look.fantasy else (200, 150, 142)
    rgb = mix(rgb, corner, smooth(0.5, 1.0, ax) * (0.75 if look.fantasy else 0.55))  # corners in shadow
    inner = X * f.side
    if inner > 0.82:
        rgb = mix(rgb, (214, 108, 116), smooth(0.82, 0.97, inner))  # caruncle
    if look.vein_amount > 0:
        ci = int((VEIN_COS_HI - cos_t) / (VEIN_COS_HI - VEIN_COS_LO) * (VEIN_C - 1))
        if 0 <= ci < VEIN_C:
            vv = look.veins[ci][int((phi / TWO_PI) * VEIN_A) % VEIN_A] * look.vein_amount
            if vv > 0:
                vv *= (0.5 + 0.5 * (1 - cos_t)) * (1 + 0.6 * f.ember)
                if look.void:  # black sclera, veins glow like lava
                    rgb = (rgb[0] + 230 * min(1.0, vv), rgb[1] + 30 * min(1.0, vv) ** 2, rgb[2] + 20 * min(1.0, vv))
                else:
                    rgb = mix(rgb, (165, 18, 26), min(0.94, vv))
    k = (0.74 + 0.26 * dif) * shadow * (1 + 0.04 * noise) * (0.88 if look.fantasy else 1.0)
    return _bloom(f, X, Y, (rgb[0] * k, rgb[1] * k, rgb[2] * k), 0.45)


def shade_skin(f: Frame, X: float, Y: float, lid, shade: float, noise: float, crack: float = 0.0):
    """Returns (rgb, kind) with kind 'skin', 'crack', 'margin' or 'brow'."""
    look = f.look
    k = shade * (1 + 0.07 * noise)
    rgb = (look.skin[0] * k, look.skin[1] * k, look.skin[2] * k)
    kind = "skin"
    if lid is not None:
        upper, lower, crease = lid
        if Y <= upper:
            if Y > crease:
                rgb = (rgb[0] * 1.07, rgb[1] * 1.07, rgb[2] * 1.07)
            if abs(X) < 0.93:
                dc = abs(Y - crease) / 0.055
                if dc < 1:
                    m = 0.55 + 0.45 * dc
                    rgb = (rgb[0] * m, rgb[1] * m, rgb[2] * m)
            if Y > upper - 0.045:
                rgb, kind = mix(rgb, look.margin_up, 0.8), "margin"
        else:  # below the lower lid
            if Y < lower + 0.04:
                rgb, kind = mix(rgb, look.margin_lo, 0.6), "margin"
            elif Y < lower + 0.26:
                rgb = (rgb[0] * 0.9, rgb[1] * 0.9, rgb[2] * 0.92)
    if look.cracks and crack > 0.05 and kind == "skin":
        heat = crack * f.ember
        rgb = (rgb[0] + 255 * heat, rgb[1] + 70 * heat * heat, rgb[2] + 10 * heat)
        if heat > 0.3:
            kind = "crack"
    if look.brow:
        b = _brow(f, X, Y, noise)
        if b is not None:
            rgb, kind = mix(rgb, look.hair, b), "brow"
    return _bloom(f, X, Y, rgb, 0.35), kind


def _brow(f: Frame, X: float, Y: float, noise: float) -> Optional[float]:
    xs = X * f.side  # +1 at the inner end, negative toward the tail
    if not -1.32 < xs < 1.02:
        return None
    k = (1.02 - xs) / 2.34  # 0 inner .. 1 tail
    center = -1.0 + 0.2 * (xs + 0.15) ** 2 * (0.5 if xs > -0.15 else 0.9) + f.brow_dy
    center += 0.06 * f.eye.squint * max(0.0, xs)  # frown: inner end drops
    thick = 0.16 * (1.0 - 0.6 * k)
    d = abs(Y - center) / thick
    if d > 1.0 or noise < d * 1.5 - 0.7:
        return None
    return 0.92 - 0.25 * d


# ---------------------------------------------------------------------------
# Rasterization
# ---------------------------------------------------------------------------
def render_eye(canvas: Canvas, palette: Palette, style: str, ax: int, ay: int,
               w: float, side: int, eye: EyeState, look: Look) -> None:
    """Draw one eye centred on cell (ax, ay) with half-width ``w`` cells."""
    hd = style == "HD Blocks"
    geo = geometry(round(w, 2), hd, look.brow, side)
    f = Frame(geo, eye, look)
    buf: Dict[Tuple[int, int], tuple] = {}
    for ci, dc, dr, X, Y, sph, shade, fade, noise, crack in geo.samples:
        lid = f.lids[ci]
        if lid is not None and lid[0] < Y < lid[1]:
            rgb, kind, spec = shade_eyeball(f, X, Y, sph, lid[0], lid[1], noise)
        else:
            (rgb, kind), spec = shade_skin(f, X, Y, lid, shade, noise, crack), 0.0
            rgb = (rgb[0] * fade, rgb[1] * fade, rgb[2] * fade)
        buf[(dc, dr)] = (rgb, kind, spec, X, Y, noise)
    overlay: Dict[Tuple[int, int], Tuple[str, tuple]] = {}
    _draw_lashes(buf, overlay, geo, f, hd)
    if hd:
        _emit_hd(canvas, palette, buf, geo, ax, ay)
    else:
        _draw_lid_lines(buf, overlay, geo, f)
        _emit_ascii(canvas, palette, style, buf, overlay, f, ax, ay)


def _lash_paths(geo: Geometry, f: Frame):
    """Yield (points, hair rgb) for each upper and lower eyelash."""
    eye, side = f.eye, f.side
    hair = f.look.hair
    n_up = max(7, min(28, int(geo.w * 0.9)))
    for i in range(n_up):
        X = -0.93 + 1.86 * i / (n_up - 1)
        lid = lid_curves(X, side, eye)
        if lid is None:
            continue
        lateral = max(0.0, -X * side)
        length = 0.11 + 0.07 * (1 - abs(X)) + 0.07 * lateral
        dx, dy = X * 0.85, -(1.0 - 0.45 * abs(X))
        dy = dy * (1 - eye.blink) + 0.6 * eye.blink  # lashes swing down as the lid closes
        m = math.hypot(dx, dy)
        dx, dy = dx / m, dy / m
        curl = 0.35 * (1 - eye.blink)
        pts = [(X + length * (dx * s + 0.3 * dx * s * s), lid[0] + length * (dy * s - curl * s * s))
               for s in _steps(length * geo.w * 2.5)]
        yield pts, hair
    n_lo = max(4, min(11, int(geo.w * 0.35)))
    for i in range(n_lo):
        X = -0.85 + 1.7 * i / (n_lo - 1)
        if abs(X) < 0.15:
            continue
        lid = lid_curves(X, side, eye)
        if lid is None:
            continue
        length = 0.05 + 0.03 * max(0.0, -X * side)
        dx, dy = X * 0.6, 1.0
        m = math.hypot(dx, dy)
        pts = [(X + length * dx / m * s, lid[1] + 0.03 + length * dy / m * s) for s in _steps(length * geo.w * 2.5)]
        yield pts, mix(hair, (150, 120, 110), 0.3)


def _steps(n: float) -> List[float]:
    count = max(2, int(n))
    return [0.15 + 0.85 * j / (count - 1) for j in range(count)]


def _draw_lashes(buf, overlay, geo: Geometry, f: Frame, hd: bool) -> None:
    w, sa = geo.w, geo.sa
    for pts, hair in _lash_paths(geo, f):
        for j, (X, Y) in enumerate(pts):
            key = (int(math.floor(X * w)), int(math.floor(Y * w / sa)))
            old = buf.get(key)
            if old is None:
                continue
            if hd:
                buf[key] = (mix(old[0], hair, 0.85),) + old[1:]
                continue
            nxt = pts[min(j + 1, len(pts) - 1)]
            prv = pts[max(j - 1, 0)]
            overlay[key] = (dir_char(nxt[0] - prv[0], nxt[1] - prv[1]), mix(hair, f.look.hair_vis, 0.6))


def _emit_hd(canvas: Canvas, palette: Palette, buf, geo: Geometry, ax: int, ay: int) -> None:
    for dr in range(geo.r0, geo.r1 + 1, 2):
        cy = ay + dr // 2
        for dc in geo.cols:
            top = buf.get((dc, dr))
            bot = buf.get((dc, dr + 1))
            if top is None and bot is None:
                continue
            t = top[0] if top is not None else BLACK
            b = bot[0] if bot is not None else BLACK
            canvas.put(ax + dc, cy, "\u2580", palette.style(t, b))


def _ascii_char(entry, f: Frame, lum: float) -> str:
    rgb, kind, spec, X, Y, noise = entry
    if kind == "pupil":
        if spec > 0.12:
            return RAMP[min(len(RAMP) - 1, int(spec * 2.2 * len(RAMP)))]
        return " "
    if kind == "brow":
        xs = X * f.side
        k = (1.02 - xs) / 2.34
        return dir_char(-f.side * (0.25 + 0.75 * k), -0.9 * (1 - k) + 0.25 * k)
    if kind == "iris" and spec < 0.1 and noise > 0.3:
        return dir_char(X - f.iris_cx, Y - f.iris_cy)  # radial iris fibres
    if kind in ("skin", "margin"):
        idx = int(lum * 1.1 * (len(SKIN_RAMP) - 1) + noise * 0.8)
        return SKIN_RAMP[max(0, min(len(SKIN_RAMP) - 1, idx))]
    ramp = DARK_RAMP if f.look.fantasy else RAMP
    idx = int((lum ** 0.75) * (len(ramp) - 1) + noise * (0.8 if f.look.fantasy else 2.5))
    return ramp[max(1, min(len(ramp) - 1, idx))]


def _lum(rgb) -> float:
    v = (0.3 * rgb[0] + 0.59 * rgb[1] + 0.11 * rgb[2]) / 255.0
    return 0.0 if v < 0 else 1.0 if v > 1 else v


def _emit_ascii(canvas: Canvas, palette: Palette, style: str, buf, overlay, f: Frame, ax: int, ay: int) -> None:
    """Characters carry the texture; in 'ASCII Shaded' a dim background carries the form."""
    mono = style in ("Mono ASCII", "Phosphor")
    shaded = style == "ASCII Shaded"
    tint = (0.35, 1.0, 0.45) if style == "Phosphor" else (1.0, 1.0, 1.0)
    put = canvas.put
    hair_vis = f.look.hair_vis
    for key, entry in buf.items():
        ov = overlay.get(key)
        rgb, kind = entry[0], entry[1]
        lum = _lum(rgb)
        if ov is not None:
            ch, fg = ov
        else:
            ch = _ascii_char(entry, f, lum)
            fg = mix(rgb, hair_vis, 0.4) if kind == "brow" else rgb
        if mono:
            v = 150 if ov is not None or kind == "brow" else 60 + 195 * (lum ** 0.8)
            fg = (v * tint[0], v * tint[1], v * tint[2])
        bg = BLACK
        if shaded:
            bg = (rgb[0] * 0.55, rgb[1] * 0.55, rgb[2] * 0.55)
            fg = mix(fg, (255, 255, 255), 0.18) if ov is None else fg
        elif ch == " ":
            fg = BLACK
        put(ax + key[0], ay + key[1], ch, palette.style(fg, bg))


def _draw_lid_lines(buf, overlay, geo: Geometry, f: Frame) -> None:
    """Crisp ASCII contour strokes along both lid margins and the lid crease."""
    w, sa = geo.w, geo.sa
    colors = f.look.lid_colors
    for which in (0, 1, 2):
        for ci, dc in enumerate(geo.cols):
            X = geo.col_x[ci]
            lid = f.lids[ci]
            if lid is None or (which == 2 and abs(X) > 0.86):
                continue
            y = lid[which] * w / sa
            yl = _curve(dc / w, which, f, w, sa, y)
            yr = _curve((dc + 1) / w, which, f, w, sa, y)
            slope = yr - yl
            top, bot = sorted((yl, yr))
            rows = range(int(math.floor(top)), int(math.floor(bot)) + 1) if abs(slope) > 1 else [int(math.floor(y))]
            for r in rows:
                if (dc, r) not in buf or (dc, r) in overlay:
                    continue
                if abs(slope) > 0.55:
                    ch = "\\" if slope > 0 else "/"
                else:
                    ch = "_" if y - math.floor(y) > 0.62 else "-" if which != 2 else "~"
                overlay[(dc, r)] = (ch, colors[which])


def _curve(X: float, which: int, f: Frame, w: float, sa: float, fallback: float) -> float:
    lid = lid_curves(max(-0.999, min(0.999, X)), f.side, f.eye)
    return fallback if lid is None else lid[which] * w / sa
