"""Main menu, settings and help screens."""
from __future__ import annotations

import colorsys
import math
from typing import List, Optional, Tuple

from .canvas import Canvas
from .context import Context
from .eye import EyeState
from .inputs import Key, Mouse
from .render import CELL_ASPECT, Look, render_eye
from .settings import LABELS, OPTIONS, Settings

Action = Optional[Tuple]

TITLE = [
    "███████╗██╗   ██╗███████╗██████╗  █████╗ ██╗     ██╗     ",
    "██╔════╝╚██╗ ██╔╝██╔════╝██╔══██╗██╔══██╗██║     ██║     ",
    "█████╗   ╚████╔╝ █████╗  ██████╔╝███████║██║     ██║     ",
    "██╔══╝    ╚██╔╝  ██╔══╝  ██╔══██╗██╔══██║██║     ██║     ",
    "███████╗   ██║   ███████╗██████╔╝██║  ██║███████╗███████╗",
    "╚══════╝   ╚═╝   ╚══════╝╚═════╝ ╚═╝  ╚═╝╚══════╝╚══════╝",
]
SUBTITLE = "~  an  ascii  eyeball  that  watches  your  every  move  ~"
SUBTITLE_DARK = "~  it  sees  you.   it  follows  you.   it  never  sleeps.  ~"

# Colour roles per theme.
THEMES = {
    "Dark Fantasy": dict(accent=(205, 28, 22), on_accent=(18, 0, 0), border=(120, 16, 16), text=(222, 196, 188),
                         dim=(165, 105, 98), faint=(105, 48, 44), head=(255, 90, 55), value=(255, 140, 90)),
    "Natural": dict(accent=(120, 210, 235), on_accent=(10, 14, 22), border=(90, 110, 140), text=(200, 205, 215),
                    dim=(150, 160, 175), faint=(90, 98, 112), head=(150, 215, 255), value=(140, 220, 245)),
}


def colors(ctx: Context) -> dict:
    return THEMES.get(ctx.settings.theme, THEMES["Natural"])

MENU_ITEMS = [
    ("The Eye", "One giant, hyper-detailed eye that never stops watching.", ("scene", "eye")),
    ("Pair of Eyes", "Two eyes that converge on your cursor, with brows that react.", ("scene", "pair")),
    ("Eye Swarm", "A wall of eyes, each with its own iris. Press R to reshuffle.", ("scene", "swarm")),
    ("Sunset Swing", "A swing by a sunset lake. Seasons turn, butterflies dance.", ("scene", "lake")),
    ("The Spider", "Something with eight legs is crawling across your screen...", ("scene", "spider")),
    ("Settings", "Iris colour, render style, skin, veins, tracking and more.", ("goto", "settings")),
    ("How to Use", "Controls, tracking modes and terminal tips.", ("goto", "help")),
    ("Quit", "Close your eyes. (The eye will miss you.)", ("quit",)),
]

SETTING_HELP = {
    "theme": "Dark Fantasy: blood fog, embers, runes, a beating heart. Natural: a plain human eye.",
    "iris": "Iris colour. Every eye gets its own procedurally generated fibre pattern.",
    "sclera": "The white of the eye: bloodshot, pitch-black Void with glowing veins, bone, or human.",
    "pupil": "A round human pupil, or a cat-like vertical slit.",
    "style": "Shaded: chars on tinted cells | Color: chars on black | HD: half-block pixels | Mono/Phosphor: retro",
    "skin": "Skin tone around the eye (Shadow makes the eye float in the dark).",
    "veins": "How bloodshot the whites of the eyes are.",
    "blink": "How often the eyes blink on their own.",
    "tracking": "Auto follows the mouse anywhere on screen (macOS) and self-calibrates over this window.",
    "idle": "What happens when you stop moving: look around, then doze off (Zzz).",
    "color_depth": "Terminal.app: 256 colors. iTerm2, Ghostty, WezTerm, Warp: Truecolor.",
    "fps": "Animation frame rate. 60 is buttery but uses more CPU.",
    "hud": "Show the controls bar at the bottom of the eye scenes.",
}

HELP_TEXT = [
    ("h", "MOVING THE EYES"),
    ("", "Just move your mouse. The eyes follow it, even outside this window"),
    ("", "(Auto tracking on macOS). Hover over the window once to calibrate."),
    ("", ""),
    ("h", "IN THE EYE SCENES"),
    ("k", "Esc / Q        back to the menu"),
    ("k", "Click          startle the eyes  -  click ON an eye to poke it"),
    ("k", "Scroll         dilate / constrict the pupils"),
    ("k", "B              blink            Space   startle"),
    ("k", "C / S / P / V  cycle iris colour / render style / pupil / veins"),
    ("k", "H              hide or show the help bar"),
    ("k", "Arrow keys     move the gaze (Tracking: Keyboard)"),
    ("", ""),
    ("h", "SUNSET SWING"),
    ("k", "N              next season       F   freeze the season"),
    ("k", "Space          push the swing    Click   scatter the butterflies"),
    ("", "Butterflies dance around your cursor and rest on flowers when you stop."),
    ("", ""),
    ("h", "THE SPIDER"),
    ("k", "+ / -          more or fewer spiders"),
    ("k", "Space          scare them        Click   lure them (click ON one to shoo it)"),
    ("", "Move the mouse and they stalk it. Leave it still and they wander."),
    ("", ""),
    ("h", "TERMINAL TIPS"),
    ("", "Terminal.app: View > Allow Mouse Reporting must be ticked (Cmd+R)."),
    ("", "iTerm2: Profiles > Terminal > Enable mouse reporting."),
    ("", "Bigger window + smaller font = more detail. Try Cmd + minus."),
    ("", "Leave it alone for 40 seconds and see what happens..."),
]


def _hue(h: float, s: float = 0.65, v: float = 1.0) -> Tuple[int, int, int]:
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return int(r * 255), int(g * 255), int(b * 255)


def _title_rgb(ctx: Context, i: int, j: int, solid: bool) -> Tuple[int, int, int]:
    if ctx.fantasy:  # smouldering red-orange that throbs with the heartbeat
        pulse = ctx.atmo.pulse if ctx.atmo is not None else 0.0
        h = 0.995 + 0.035 * math.sin(i * 0.09 - ctx.time * 0.9 + j * 0.35)
        if solid:
            return _hue(h, 0.92, 0.55 + 0.25 * pulse + 0.2 * (j / 5))
        return (70 + int(40 * pulse), 6, 8)
    h = 0.52 + 0.16 * math.sin(i * 0.07 - ctx.time * 1.3 + j * 0.25)
    return _hue(h, 0.6, 1.0) if solid else _hue(h, 0.5, 0.45)


def draw_title(canvas: Canvas, ctx: Context, y: int, drips=None) -> int:
    """Animated banner (with dripping blood in the dark theme); returns the row below it."""
    pal = ctx.palette
    c = colors(ctx)
    if canvas.w < len(TITLE[0]) + 2:
        canvas.center_text(y, "E Y E B A L L   A S C I I", pal.style(c["head"], bold=True))
        return y + 2
    x0 = (canvas.w - len(TITLE[0])) // 2
    for j, line in enumerate(TITLE):
        for i, ch in enumerate(line):
            if ch != " ":
                canvas.put(x0 + i, y + j, ch, pal.style(_title_rgb(ctx, i, j, ch == "█")))
    if drips is not None and ctx.fantasy:
        drips.draw(canvas, ctx, x0, y + len(TITLE))
    sub = SUBTITLE_DARK if ctx.fantasy else SUBTITLE
    if canvas.w <= len(sub) + 2:
        sub = "~ it watches ~"
    canvas.center_text(y + len(TITLE) + 1, sub, pal.style(c["dim"]))
    return y + len(TITLE) + 3


class BloodDrips:
    """Blood slowly running off the bottom of the title, now and then a drop falls."""

    def __init__(self, seed: int = 3) -> None:
        import random
        self.rng = random.Random(seed)
        cols = [i for i, ch in enumerate(TITLE[4]) if ch == "█"]
        self.drips = [[self.rng.choice(cols), 0.0, self.rng.uniform(1.0, 3.5), self.rng.uniform(0.2, 0.6), None]
                      for _ in range(9)]
        self.cols = cols

    def draw(self, canvas: Canvas, ctx: Context, x0: int, y0: int) -> None:
        pal = ctx.palette
        for d in self.drips:  # [x, length, max length, speed, falling drop y]
            if d[4] is None:
                d[1] += ctx.dt * d[3]
                if d[1] >= d[2]:
                    d[4] = y0 + d[1]
            else:
                d[4] += ctx.dt * 18
                if d[4] > canvas.h:
                    d[:] = [self.rng.choice(self.cols), 0.0, self.rng.uniform(1.0, 3.5), self.rng.uniform(0.2, 0.6), None]
                    continue
            n = int(d[1])
            for k in range(n):
                canvas.put(x0 + d[0], y0 + k, "|", pal.style((120 - 10 * k, 0, 6)))
            canvas.put(x0 + d[0], y0 + n, "o" if d[1] - n > 0.5 else ".", pal.style((170, 6, 12)))
            if d[4] is not None:
                canvas.put(x0 + d[0], int(d[4]), "'", pal.style((180, 10, 14)))


def draw_box(canvas: Canvas, x: int, y: int, w: int, h: int, style: str) -> None:
    canvas.text(x, y, "╭" + "─" * (w - 2) + "╮", style)
    for j in range(1, h - 1):
        canvas.put(x, y + j, "│", style)
        canvas.put(x + w - 1, y + j, "│", style)
    canvas.text(x, y + h - 1, "╰" + "─" * (w - 2) + "╯", style)


class MiniEye:
    """A small live eye used as a mascot on the menu screens."""

    def __init__(self, seed: int) -> None:
        self.state = EyeState(seed)
        self._look_key = None
        self.look: Optional[Look] = None

    def draw(self, canvas: Canvas, ctx: Context, ax: int, ay: int, w: float, settings: Settings,
             target: Tuple[float, float]) -> None:
        key = (settings.iris, settings.pupil, settings.skin, settings.veins, settings.sclera, settings.theme)
        if key != self._look_key:
            self.look = Look(settings.iris, settings.pupil, settings.skin, settings.veins, 5, False,
                             settings.sclera, settings.theme)
            self._look_key = key
            self.state.set_blink_rate(settings.blink)
        dx = target[0] - ax
        dy = (target[1] - ay) * CELL_ASPECT
        self.state.look(math.atan2(dx, 18.0), math.atan2(-dy, 18.0))
        self.state.pulse = ctx.atmo.pulse if (ctx.fantasy and ctx.atmo is not None) else 0.0
        self.state.update(ctx.dt, 0.4)
        render_eye(canvas, ctx.palette, settings.style, ax, ay, w, -1, self.state, self.look)


class MainMenu:
    def __init__(self) -> None:
        self.sel = 0
        self.rows: List[int] = []  # canvas row of each item
        self.box_x = self.box_w = 0
        self.eye = MiniEye(11)
        self._last_mouse = -1.0
        self.drips = BloodDrips()

    def handle(self, ev, ctx: Context) -> Action:
        if isinstance(ev, Mouse):
            idx = self._item_at(ev.x, ev.y)
            if idx is not None:
                self.sel = idx
                if ev.kind == "press" and ev.button == 0:
                    return MENU_ITEMS[idx][2]
            self._last_mouse = ctx.time
            return None
        name = ev.name
        if name in ("up", "k", "w"):
            self.sel = (self.sel - 1) % len(MENU_ITEMS)
        elif name in ("down", "j", "s", "tab"):
            self.sel = (self.sel + 1) % len(MENU_ITEMS)
        elif name in ("enter", " ", "right"):
            return MENU_ITEMS[self.sel][2]
        elif name in ("q", "esc", "ctrl-c"):
            return ("quit",)
        elif name.isdigit() and 1 <= int(name) <= len(MENU_ITEMS):
            self.sel = int(name) - 1
            return MENU_ITEMS[self.sel][2]
        return None

    def _item_at(self, x: int, y: int) -> Optional[int]:
        if not self.box_x <= x < self.box_x + self.box_w:
            return None
        for i, row in enumerate(self.rows):
            if row == y:
                return i
        return None

    def draw(self, canvas: Canvas, ctx: Context) -> None:
        pal = ctx.palette
        c = colors(ctx)
        y = draw_title(canvas, ctx, 1 if canvas.h < 30 else 2, self.drips)
        show_eye = canvas.w >= 84
        self.box_w = 40
        total_w = self.box_w + (30 if show_eye else 0)
        self.box_x = max(0, (canvas.w - total_w) // 2)
        bh = len(MENU_ITEMS) + 2
        for j in range(1, bh - 1):  # solid panel so the fog does not bleed through the text
            canvas.text(self.box_x + 1, y + j, " " * (self.box_w - 2), pal.style(c["text"]))
        draw_box(canvas, self.box_x, y, self.box_w, bh, pal.style(c["border"]))
        self.rows = []
        for i, (label, _desc, _act) in enumerate(MENU_ITEMS):
            row = y + 1 + i
            self.rows.append(row)
            selected = i == self.sel
            if selected:
                k = 0.85 + 0.15 * math.sin(ctx.time * 4)
                glow = (c["accent"][0] * k, c["accent"][1] * k, c["accent"][2] * k)
                text = (" »  %d  %-26s" % (i + 1, label)).ljust(self.box_w - 2)
                canvas.text(self.box_x + 1, row, text, pal.style(c["on_accent"], glow, bold=True))
            else:
                canvas.text(self.box_x + 1, row, "    %d  %s" % (i + 1, label), pal.style(c["text"]))
        canvas.center_text(y + bh, MENU_ITEMS[self.sel][1], pal.style(c["dim"]))
        canvas.center_text(canvas.h - 1, "↑↓ choose · Enter select · 1-%d shortcut · mouse works too" % len(MENU_ITEMS),
                           pal.style(c["faint"]))
        if show_eye:
            ex, ey = self.box_x + self.box_w + 16, y + bh // 2
            target = ctx.target if ctx.time - self._last_mouse < 3 or ctx.source.startswith("screen") \
                else (self.box_x + 10, self.rows[self.sel])
            self.eye.draw(canvas, ctx, ex, ey, 9.0, ctx.settings, target)


class SettingsScreen:
    def __init__(self) -> None:
        self.sel = 0
        self.rows: List[int] = []
        self.eye = MiniEye(23)

    def handle(self, ev, ctx: Context) -> Action:
        s = ctx.settings
        key = LABELS[self.sel][0]
        if isinstance(ev, Mouse):
            for i, row in enumerate(self.rows):
                if row == ev.y:
                    self.sel = i
                    key = LABELS[i][0]
                    if ev.kind == "press":
                        return ("settings", s.cycle(key, -1 if ev.button == 2 else 1))
            if ev.kind in ("scroll-up", "scroll-down"):
                return ("settings", s.cycle(key, 1 if ev.kind == "scroll-up" else -1))
            return None
        name = ev.name
        if name in ("up", "k"):
            self.sel = (self.sel - 1) % len(LABELS)
        elif name in ("down", "j", "tab"):
            self.sel = (self.sel + 1) % len(LABELS)
        elif name in ("right", "enter", " ", "l"):
            return ("settings", s.cycle(key, 1))
        elif name in ("left", "h"):
            return ("settings", s.cycle(key, -1))
        elif name in ("esc", "q", "backspace"):
            return ("goto", "menu")
        return None

    def draw(self, canvas: Canvas, ctx: Context) -> None:
        pal = ctx.palette
        s = ctx.settings
        c = colors(ctx)
        canvas.center_text(1, "S E T T I N G S", pal.style(c["head"], bold=True))
        canvas.center_text(2, "─" * 30, pal.style(c["border"]))
        show_eye = canvas.w >= 90
        width = 52
        x = max(0, (canvas.w - width - (34 if show_eye else 0)) // 2)
        top = 4
        self.rows = []
        for i, (key, label) in enumerate(LABELS):
            row = top + i
            self.rows.append(row)
            value = getattr(s, key)
            n, k = len(OPTIONS[key]), OPTIONS[key].index(value) + 1
            line = "  %-18s ‹ %-16s ›  %d/%d " % (label, value, k, n)
            if i == self.sel:
                canvas.text(x, row, line.ljust(width), pal.style(c["on_accent"], c["accent"], bold=True))
            else:
                canvas.text(x, row, ("  %-18s" % label).ljust(width), pal.style(c["text"]))
                canvas.text(x + 20, row, "  %-16s" % value, pal.style(c["value"]))
        help_row = top + len(LABELS) + 1
        canvas.center_text(help_row, SETTING_HELP.get(LABELS[self.sel][0], "")[: canvas.w - 2],
                           pal.style(c["dim"]))
        canvas.center_text(canvas.h - 1, "↑↓ choose · ←→ / click change · Esc save & back",
                           pal.style(c["faint"]))
        if show_eye:
            self.eye.draw(canvas, ctx, x + width + 17, top + 5, 10.0, s, ctx.target)


class HelpScreen:
    def __init__(self) -> None:
        self.scroll = 0

    def handle(self, ev, ctx: Context) -> Action:
        if isinstance(ev, Mouse):
            if ev.kind == "scroll-down":
                self.scroll += 1
            elif ev.kind == "scroll-up":
                self.scroll = max(0, self.scroll - 1)
            elif ev.kind == "press":
                return ("goto", "menu")
            return None
        if ev.name in ("down", "j"):
            self.scroll += 1
        elif ev.name in ("up", "k"):
            self.scroll = max(0, self.scroll - 1)
        else:
            return ("goto", "menu")
        return None

    def draw(self, canvas: Canvas, ctx: Context) -> None:
        pal = ctx.palette
        c = colors(ctx)
        canvas.center_text(1, "H O W   T O   U S E", pal.style(c["head"], bold=True))
        width = max(len(t) for _, t in HELP_TEXT)
        x = max(1, (canvas.w - width) // 2)
        avail = canvas.h - 5
        self.scroll = min(self.scroll, max(0, len(HELP_TEXT) - avail))
        for i, (kind, text) in enumerate(HELP_TEXT[self.scroll:self.scroll + avail]):
            if kind == "h":
                st = pal.style(c["head"], bold=True)
            elif kind == "k":
                st = pal.style(c["text"])
            else:
                st = pal.style(c["dim"])
            canvas.text(x, 3 + i, text.ljust(width), st)
        canvas.center_text(canvas.h - 1, "any key: back to the menu · ↑↓ scroll", pal.style(c["faint"]))
