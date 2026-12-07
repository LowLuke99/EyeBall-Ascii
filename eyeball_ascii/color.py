"""RGB -> ANSI SGR conversion (xterm-256 and 24-bit truecolor), with caching."""
from __future__ import annotations

import os

RESET = "\x1b[0m"
_CUBE = (0, 95, 135, 175, 215, 255)

# Terminals known to render 24-bit color correctly.
_TRUECOLOR_PROGRAMS = {"iTerm.app", "WezTerm", "vscode", "ghostty", "WarpTerminal", "Hyper", "Tabby"}


def detect_truecolor(env=None) -> bool:
    env = os.environ if env is None else env
    if env.get("COLORTERM", "").lower() in ("truecolor", "24bit"):
        return True
    return env.get("TERM_PROGRAM", "") in _TRUECOLOR_PROGRAMS


def _cube_level(v: int) -> int:
    if v < 48:
        return 0
    if v < 115:
        return 1
    return (v - 35) // 40


def rgb_to_256(r: int, g: int, b: int) -> int:
    """Nearest xterm-256 palette index (6x6x6 cube or 24-step gray ramp)."""
    ri, gi, bi = _cube_level(r), _cube_level(g), _cube_level(b)
    cr, cg, cb = _CUBE[ri], _CUBE[gi], _CUBE[bi]
    cube_err = (cr - r) ** 2 + (cg - g) ** 2 + (cb - b) ** 2
    avg = (r + g + b) // 3
    gray_i = 23 if avg > 238 else max(0, (avg - 3) // 10)
    gv = 8 + 10 * gray_i
    gray_err = (gv - r) ** 2 + (gv - g) ** 2 + (gv - b) ** 2
    if gray_err < cube_err:
        return 232 + gray_i
    return 16 + 36 * ri + 6 * gi + bi


def clamp8(v: float) -> int:
    if v <= 0:
        return 0
    if v >= 255:
        return 255
    return int(v)


class Palette:
    """Builds and caches complete SGR style strings for (fg, bg, bold) combos."""

    def __init__(self, truecolor: bool):
        self.truecolor = truecolor
        self._cache = {}

    def _param(self, rgb, layer: int) -> str:
        r, g, b = rgb
        if self.truecolor:
            return "%d;2;%d;%d;%d" % (layer, r, g, b)
        return "%d;5;%d" % (layer, rgb_to_256(r, g, b))

    def style(self, fg, bg=(0, 0, 0), bold: bool = False) -> str:
        # Quantize to 6 bits/channel (invisible in practice) so the cache stays small.
        r, g, b = int(fg[0]), int(fg[1]), int(fg[2])
        fq = (0 if r < 0 else 252 if r > 255 else r & 0xFC,
              0 if g < 0 else 252 if g > 255 else g & 0xFC,
              0 if b < 0 else 252 if b > 255 else b & 0xFC)
        if bg is None:
            bq = None
        else:
            r, g, b = int(bg[0]), int(bg[1]), int(bg[2])
            bq = (0 if r < 0 else 252 if r > 255 else r & 0xFC,
                  0 if g < 0 else 252 if g > 255 else g & 0xFC,
                  0 if b < 0 else 252 if b > 255 else b & 0xFC)
        key = (fq, bq, bold)
        s = self._cache.get(key)
        if s is None:
            parts = ["0"]
            if bold:
                parts.append("1")
            parts.append(self._param(fq, 38))
            if bq is not None:
                parts.append(self._param(bq, 48))
            s = "\x1b[" + ";".join(parts) + "m"
            self._cache[key] = s
        return s
