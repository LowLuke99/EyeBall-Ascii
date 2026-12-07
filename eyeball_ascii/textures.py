"""Procedural textures: iris (polar map) and scleral blood vessels.

Both are generated once per eye from a seeded RNG, so every eye in the swarm
has its own unique iris pattern and vein network.
"""
from __future__ import annotations

import math
import random
from typing import Dict, List, Tuple

RGB = Tuple[float, float, float]

# name -> (around pupil, middle, outer, flecks, limbal ring)
IRIS_PRESETS: Dict[str, Tuple[RGB, RGB, RGB, RGB, RGB]] = {
    "Hellfire": ((255, 226, 110), (240, 80, 18), (125, 4, 6), (255, 245, 170), (6, 0, 0)),
    "Blood Moon": ((255, 140, 110), (190, 14, 24), (70, 0, 6), (255, 190, 120), (0, 0, 0)),
    "Dragon Gold": ((255, 245, 150), (225, 150, 20), (120, 50, 4), (255, 250, 200), (25, 8, 0)),
    "Abyss": ((120, 255, 230), (90, 30, 140), (30, 5, 55), (170, 255, 240), (0, 0, 0)),
    "Ocean Blue": ((120, 150, 150), (60, 125, 205), (35, 75, 160), (205, 225, 245), (12, 22, 48)),
    "Emerald": ((200, 165, 60), (55, 160, 95), (25, 105, 75), (225, 210, 120), (8, 35, 25)),
    "Hazel": ((165, 100, 40), (150, 135, 65), (85, 125, 70), (230, 175, 85), (30, 28, 12)),
    "Chocolate": ((110, 60, 28), (135, 78, 38), (85, 48, 22), (190, 120, 55), (22, 10, 5)),
    "Violet": ((215, 165, 240), (150, 85, 215), (85, 40, 160), (235, 205, 255), (25, 10, 48)),
    "Ice": ((190, 215, 230), (170, 212, 238), (105, 160, 205), (255, 255, 255), (35, 65, 100)),
    "Crimson": ((255, 195, 85), (225, 45, 45), (145, 12, 25), (255, 225, 130), (40, 0, 6)),
    "Cat Gold": ((255, 235, 115), (235, 175, 40), (175, 112, 20), (255, 245, 175), (60, 35, 5)),
    "Toxic": ((235, 255, 120), (120, 230, 40), (40, 140, 30), (240, 255, 200), (10, 40, 5)),
}

# name -> (skin, hair)
SKIN_PRESETS: Dict[str, Tuple[RGB, RGB]] = {
    "Demon": ((84, 30, 26), (18, 6, 6)),
    "Ash": ((72, 66, 64), (22, 20, 20)),
    "Warm": ((196, 138, 108), (92, 64, 48)),
    "Pale": ((228, 192, 172), (120, 90, 70)),
    "Deep": ((122, 80, 56), (40, 28, 22)),
    "Ghoul": ((128, 152, 118), (60, 70, 55)),
    "Shadow": ((62, 56, 66), (30, 28, 34)),
}

# name -> (base colour, emissive veins?)  "Void" is a black sclera whose veins glow.
SCLERA_PRESETS: Dict[str, Tuple[RGB, bool]] = {
    "Bloodshot": ((222, 180, 150), False),
    "Void": ((16, 8, 10), True),
    "Bone": ((214, 198, 160), False),
    "Human": ((236, 230, 220), False),
}

IRIS_R = 40   # radial steps (pupil edge -> limbus)
IRIS_A = 180  # angular steps
VEIN_C = 48   # steps over cos(angle from gaze)
VEIN_A = 160  # angular steps
VEIN_COS_HI, VEIN_COS_LO = 0.95, -0.15


def _lerp(a: RGB, b: RGB, t: float) -> RGB:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def _smooth(e0: float, e1: float, x: float) -> float:
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def _angle_diff(a: float, b: float) -> float:
    d = (a - b) % (2 * math.pi)
    return d - 2 * math.pi if d > math.pi else d


def make_iris(preset: str, seed: int) -> List[List[RGB]]:
    """Polar iris texture: tex[r][a], r=0 at pupil edge, r=IRIS_R-1 at the limbus."""
    inner, mid, outer, fleck, limbal = IRIS_PRESETS[preset]
    rng = random.Random(seed)
    ph = [rng.uniform(0, 2 * math.pi) for _ in range(10)]
    crypts = [(rng.uniform(0.22, 0.75), rng.uniform(0, 2 * math.pi), rng.uniform(0.6, 1.4)) for _ in range(22)]
    flecks = [(rng.uniform(0.15, 0.85), rng.uniform(0, 2 * math.pi)) for _ in range(14)]
    tex = []
    for ri in range(IRIS_R):
        r = ri / (IRIS_R - 1)
        row = []
        for ai in range(IRIS_A):
            phi = 2 * math.pi * ai / IRIS_A
            w = phi + 0.07 * math.sin(r * 9 + ph[0]) + 0.03 * math.sin(r * 23 + ph[1])  # wavy fibers
            fib = (0.24 * math.sin(w * 37 + ph[2]) + 0.16 * math.sin(w * 61 + ph[3])
                   + 0.11 * math.sin(w * 97 + ph[4]) + 0.09 * math.sin(w * 13 + ph[5]))
            collar = 0.34 + 0.035 * math.sin(phi * 11 + ph[6]) + 0.02 * math.sin(phi * 23 + ph[7])
            if r < collar:
                base = _lerp(inner, mid, (r / collar) ** 1.6 * 0.55)
            else:
                base = _lerp(mid, outer, (r - collar) / (1 - collar))
            bright = 0.78 + fib * (0.9 if r > collar else 0.6)
            bright += 0.35 * math.exp(-((r - collar) / 0.035) ** 2)  # collarette ridge
            for fr in (0.58, 0.73, 0.86):  # contraction furrows
                off = r - fr - 0.012 * math.sin(phi * 7 + ph[8])
                bright *= 1 - 0.22 * math.exp(-(off / 0.016) ** 2)
            for cr, ca, cs in crypts:  # dark lacunae
                dr = (r - cr) / (0.045 * cs)
                if dr > 2 or dr < -2:
                    continue
                da = _angle_diff(phi, ca) * max(r, 0.2) / (0.03 * cs)
                d2 = dr * dr + da * da
                if d2 < 4:
                    bright *= 1 - 0.55 * math.exp(-d2)
            col = (base[0] * bright, base[1] * bright, base[2] * bright)
            for fr, fa in flecks:  # pigment flecks
                d2 = ((r - fr) / 0.03) ** 2 + (_angle_diff(phi, fa) * r / 0.025) ** 2
                if d2 < 3:
                    col = _lerp(col, fleck, 0.75 * math.exp(-d2))
            col = _lerp(col, limbal, _smooth(0.8, 1.0, r) * 0.88)  # limbal ring
            col = _lerp(col, (25, 12, 8), _smooth(0.07, 0.0, r) * 0.7)  # pupillary ruff
            row.append(col)
        tex.append(row)
    return tex


def make_veins(seed: int) -> List[List[float]]:
    """Vessel intensity map veins[c][a]; vessels grow from the periphery toward the iris."""
    rng = random.Random(seed * 7919 + 17)
    grid = [[0.0] * VEIN_A for _ in range(VEIN_C)]

    def stamp(ci: float, ai: float, width: float, strength: float) -> None:
        rad = int(width + 1.5)
        for dc in range(-rad, rad + 1):
            c = int(ci) + dc
            if not 0 <= c < VEIN_C:
                continue
            for da in range(-rad, rad + 1):
                a = (int(ai) + da) % VEIN_A
                d = math.hypot(c - ci, (int(ai) + da) - ai)
                v = strength * max(0.0, 1 - d / (width + 0.5))
                if v > grid[c][a]:
                    grid[c][a] = v

    def vessel(ci: float, ai: float, width: float, heading: float, depth: int) -> None:
        while ci > VEIN_C * 0.12 and width > 0.15:
            stamp(ci, ai, width, min(1.0, 0.45 + width * 0.5))
            heading += rng.uniform(-0.35, 0.35)
            heading = max(-1.2, min(1.2, heading))
            ci -= 0.6
            ai += heading * 0.9
            width *= 0.975
            if depth < 3 and rng.random() < 0.05:
                vessel(ci, ai, width * 0.7, heading + rng.choice((-0.9, 0.9)), depth + 1)

    for _ in range(18):
        vessel(VEIN_C - 1.0, rng.uniform(0, VEIN_A), rng.uniform(0.6, 1.4), rng.uniform(-0.5, 0.5), 0)
    return grid
