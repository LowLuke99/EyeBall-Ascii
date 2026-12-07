"""Main loop: input -> tracking -> update -> draw -> diffed output."""
from __future__ import annotations

import time
from typing import Optional

from . import settings as settings_mod
from .atmosphere import Atmosphere
from .canvas import Canvas
from .color import Palette, detect_truecolor
from .context import Context
from .inputs import Key, Mouse
from .menu import HelpScreen, MainMenu, SettingsScreen
from .scenes import EyeScene, make_scene
from .settings import Settings
from .terminal import Terminal
from .tracking import Tracker

MIN_COLS, MIN_ROWS = 40, 14
SCENE_KEYS = {"c": "iris", "s": "style", "p": "pupil", "v": "veins"}
SOURCE_LABEL = {
    "mouse": "mouse (in window)",
    "screen": "mouse (whole screen)",
    "screen~": "mouse (screen, calibrating...)",
    "wander": "wandering",
    "keyboard": "keyboard",
    "waiting": "waiting for the mouse",
    "none": "-",
}


def make_palette(s: Settings) -> Palette:
    if s.color_depth == "Truecolor":
        return Palette(True)
    if s.color_depth == "256 colors":
        return Palette(False)
    return Palette(detect_truecolor())


def draw_backdrop(canvas: Canvas, ctx: Context, screen) -> None:
    """Blood-red fog and rising embers behind everything (dark-fantasy theme)."""
    ctx.atmo.update(ctx.dt, ctx.time, ctx.cols, ctx.rows, ctx.rage)
    zones = screen.fog_zones() if hasattr(screen, "fog_zones") else ()
    ctx.atmo.draw_fog(canvas, ctx.palette, ctx.time, zones)
    ctx.atmo.draw_embers(canvas, ctx.palette)


class App:
    def __init__(self, settings: Settings, start: Optional[str] = None, persist: bool = True) -> None:
        self.ctx = Context(palette=make_palette(settings), settings=settings, atmo=Atmosphere())
        self.persist = persist
        self.menu = MainMenu()
        self.screen = None
        self.screen_name = ""
        self.toast = ("", 0.0)
        self.running = True
        self.tracker: Optional[Tracker] = None
        self.goto(("scene", start) if start else ("goto", "menu"))

    # -- navigation & settings ---------------------------------------------
    def goto(self, action) -> None:
        kind = action[0]
        if kind == "quit":
            self.running = False
        elif kind == "scene":
            self.screen, self.screen_name = make_scene(action[1], self.ctx.settings), action[1]
        elif kind == "goto":
            name = action[1]
            self.screen_name = name
            self.screen = {"menu": self.menu, "settings": SettingsScreen(), "help": HelpScreen()}[name]
            if name == "menu" and self.persist:
                settings_mod.save(self.ctx.settings)
        elif kind == "settings":
            self.apply_settings(action[1])

    def apply_settings(self, new: Settings) -> None:
        old = self.ctx.settings
        self.ctx.settings = new
        if new.color_depth != old.color_depth:
            self.ctx.palette = make_palette(new)
        if self.tracker is not None and new.tracking != old.tracking:
            self.tracker.set_mode(new.tracking)

    def say(self, text: str) -> None:
        self.toast = (text, time.monotonic() + 1.8)

    # -- input ----------------------------------------------------------------
    def handle(self, ev) -> None:
        if isinstance(ev, Mouse):
            if ev.kind in ("move", "drag", "press"):
                self.tracker.on_terminal_mouse(ev.x, ev.y)
            else:
                self.tracker.poke()
        else:
            self.tracker.poke()
            if ev.name == "ctrl-c":
                self.running = False
                return
        if self._in_scene() and isinstance(ev, Key) and self._scene_key(ev):
            return
        action = self.screen.handle(ev, self.ctx)
        if action:
            self.goto(action)

    def _in_scene(self) -> bool:
        return hasattr(self.screen, "update")

    def _scene_key(self, ev: Key) -> bool:
        name = ev.name.lower() if len(ev.name) == 1 else ev.name
        if name in ("esc", "q"):
            self.goto(("goto", "menu"))
        elif name in SCENE_KEYS and isinstance(self.screen, EyeScene):
            key = SCENE_KEYS[name]
            self.apply_settings(self.ctx.settings.cycle(key))
            self.say("%s: %s" % (key.capitalize(), getattr(self.ctx.settings, key)))
        elif name == "h":
            self.apply_settings(self.ctx.settings.cycle("hud"))
        elif name in ("up", "down", "left", "right") and self.ctx.settings.tracking == "Keyboard":
            dx = {"left": -3, "right": 3}.get(name, 0)
            dy = {"up": -1.5, "down": 1.5}.get(name, 0)
            self.tracker.nudge(dx, dy, self.ctx.cols, self.ctx.rows)
        else:
            return False
        return True

    # -- frame --------------------------------------------------------------
    def frame(self, canvas: Canvas) -> None:
        ctx = self.ctx
        if ctx.cols < MIN_COLS or ctx.rows < MIN_ROWS:
            canvas.center_text(ctx.rows // 2, "Please make the window bigger", ctx.palette.style((230, 230, 230)))
            canvas.center_text(ctx.rows // 2 + 1, "(at least %dx%d)" % (MIN_COLS, MIN_ROWS), ctx.palette.style((140, 140, 140)))
            return
        if self._in_scene():
            self.screen.update(ctx)
        if ctx.fantasy and not getattr(self.screen, "own_backdrop", False):
            draw_backdrop(canvas, ctx, self.screen)
        self.screen.draw(canvas, ctx)
        if self._in_scene() and ctx.settings.hud == "On":
            self._draw_hud(canvas)
        text, until = self.toast
        if text and time.monotonic() < until:
            colors = ((20, 0, 0), (210, 50, 30)) if ctx.fantasy else ((15, 18, 25), (120, 200, 230))
            canvas.center_text(1, "  %s  " % text, ctx.palette.style(*colors, bold=True))

    def _draw_hud(self, canvas: Canvas) -> None:
        ctx = self.ctx
        pal = ctx.palette
        y = canvas.h - 1
        bg, fg, accent = ((16, 4, 5), (170, 120, 110), (230, 70, 40)) if ctx.fantasy else \
            ((14, 16, 22), (150, 160, 178), (110, 200, 230))
        canvas.text(0, y, " " * canvas.w, pal.style((0, 0, 0), bg))
        keys = getattr(self.screen, "hud_keys",
                       " Esc menu  B blink  Space startle  C iris  S style  P pupil  V veins  H hide")
        if self.screen_name == "swarm":
            keys += "  R shuffle"
        right = "◉ %s · %2.0f fps " % (SOURCE_LABEL.get(ctx.source, ctx.source), ctx.fps)
        if len(keys) + len(right) + 1 > canvas.w:
            keys = " Esc menu  H hide"
        canvas.text(0, y, keys, pal.style(fg, bg))
        canvas.text(canvas.w - len(right), y, right, pal.style(accent, bg))

    def run(self) -> None:
        with Terminal() as term:
            self.tracker = Tracker(self.ctx.settings.tracking)
            try:
                self._loop(term)
            finally:
                self.tracker.close()
                if self.persist:
                    settings_mod.save(self.ctx.settings)

    def _loop(self, term: Terminal) -> None:
        ctx = self.ctx
        last = time.monotonic()
        canvas = None
        fps_acc, fps_n = 0.0, 0
        while self.running:
            budget = 1.0 / int(ctx.settings.fps)
            now = time.monotonic()
            for ev in term.read_events(max(0.0, budget - (now - last))):
                self.handle(ev)
                if not self.running:
                    return
            now = time.monotonic()
            ctx.dt = min(0.1, now - last)
            last = now
            ctx.time += ctx.dt
            fps_acc += ctx.dt
            fps_n += 1
            if fps_acc > 0.5:
                ctx.fps, fps_acc, fps_n = fps_n / fps_acc, 0.0, 0
            if term.resized or canvas is None:
                term.resized = False
                ctx.cols, ctx.rows = term.size()
                term.invalidate()
            ctx.target = self.tracker.update(ctx.cols, ctx.rows, ctx.settings.idle)
            ctx.idle, ctx.source = self.tracker.idle, self.tracker.source
            canvas = Canvas(ctx.cols, ctx.rows)
            self.frame(canvas)
            term.present(canvas)
