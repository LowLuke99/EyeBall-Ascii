"""Render a single frame without a terminal: ANSI text or an SVG image.

Used for the README preview and for tests; handy for checking looks quickly:
    python3 -m eyeball_ascii --snapshot eye.svg --size 120x40 --scene eye
"""
from __future__ import annotations

import html
import re
from typing import Optional, Tuple

from .app import draw_backdrop
from .atmosphere import Atmosphere
from .canvas import Canvas
from .color import Palette
from .context import Context
from .scenes import make_scene
from .settings import Settings

_FG = re.compile(r"38;2;(\d+);(\d+);(\d+)")
_BG = re.compile(r"48;2;(\d+);(\d+);(\d+)")
RGB = Tuple[int, int, int]


def render_frame(settings: Settings, scene: str, cols: int, rows: int,
                 target: Optional[Tuple[float, float]] = None, frames: int = 45) -> Canvas:
    """Simulate ``frames`` steps of a scene looking at ``target`` and return the last frame."""
    ctx = Context(palette=Palette(True), settings=settings, cols=cols, rows=rows, atmo=Atmosphere())
    ctx.target = target if target is not None else (cols * 0.8, rows * 0.3)
    ctx.source = "mouse"
    sc = make_scene(scene, settings)
    for _ in range(frames):
        ctx.time += ctx.dt
        sc.update(ctx)
        ctx.atmo.update(ctx.dt, ctx.time, cols, rows, 0.0)
    for e in getattr(sc, "eyes", ()):  # snapshot with eyes open
        e.state.blink, e.state.blink_t = 0.0, None
    canvas = Canvas(cols, rows)
    if ctx.fantasy and not getattr(sc, "own_backdrop", False):
        draw_backdrop(canvas, ctx, sc)
    sc.draw(canvas, ctx)
    return canvas


def _colors(style: str) -> Tuple[RGB, Optional[RGB]]:
    fg = _FG.search(style)
    bg = _BG.search(style)
    f = tuple(int(v) for v in fg.groups()) if fg else (200, 200, 200)
    b = tuple(int(v) for v in bg.groups()) if bg else None
    return f, b


def to_ansi(canvas: Canvas) -> str:
    out = []
    for row in canvas.rows:
        cur = None
        for ch, style in row:
            if style != cur:
                out.append(style)
                cur = style
            out.append(ch)
        out.append("\x1b[0m\n")
    return "".join(out)


def to_svg(canvas: Canvas, cw: float = 8.4, ch_h: float = 17.0, font_size: int = 14) -> str:
    w, h = canvas.w * cw, canvas.h * ch_h
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">' % (w, h, w, h),
             '<rect width="100%" height="100%" fill="#000"/>',
             '<g font-family="Menlo, Monaco, Consolas, monospace" font-size="%d" xml:space="preserve">' % font_size]
    for y, row in enumerate(canvas.rows):
        for x, (ch, style) in enumerate(row):
            fg, bg = _colors(style)
            if bg is not None and bg != (0, 0, 0):
                if ch == "▀":  # half block: top half fg, bottom half bg
                    parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="rgb%s"/>'
                                 % (x * cw, y * ch_h, cw + 0.3, ch_h / 2 + 0.3, str(fg)))
                    parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="rgb%s"/>'
                                 % (x * cw, y * ch_h + ch_h / 2, cw + 0.3, ch_h / 2 + 0.3, str(bg)))
                    continue
                parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="rgb%s"/>'
                             % (x * cw, y * ch_h, cw + 0.3, ch_h + 0.3, str(bg)))
            elif ch == "▀":
                parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="rgb%s"/>'
                             % (x * cw, y * ch_h, cw + 0.3, ch_h / 2 + 0.3, str(fg)))
                continue
            if ch != " ":
                parts.append('<text x="%.1f" y="%.1f" fill="rgb%s">%s</text>'
                             % (x * cw, y * ch_h + ch_h * 0.78, str(fg), html.escape(ch)))
    parts.append("</g></svg>")
    return "\n".join(parts)


def write_snapshot(path: str, settings: Settings, scene: str, cols: int, rows: int) -> None:
    canvas = render_frame(settings, scene, cols, rows)
    data = to_svg(canvas) if path.lower().endswith(".svg") else to_ansi(canvas)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(data)
