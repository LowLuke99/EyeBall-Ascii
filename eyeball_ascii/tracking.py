"""Where is the cursor? Combines three sources:

1. Terminal mouse reports (exact cell, only while the pointer is over the window).
2. The macOS global pointer (via a tiny JavaScript-for-Automation helper, no
   permissions needed), so the eye keeps following the cursor *anywhere* on screen.
3. Auto-calibration: every time both sources agree on a moment, we learn the
   linear map screen-pixels -> terminal-cells, so off-window positions land
   in the right place relative to the eye.
"""
from __future__ import annotations

import math
import random
import shutil
import subprocess
import sys
import threading
import time
from collections import deque
from typing import Deque, Optional, Tuple

# Streams "x y primaryHeight" lines ~40 times a second. Exits when the pipe closes.
_JXA = r"""
ObjC.import('AppKit');
ObjC.import('Foundation');
var out = $.NSFileHandle.fileHandleWithStandardOutput;
while (true) {
  var p = $.NSEvent.mouseLocation;
  var h = $.NSScreen.screens.objectAtIndex(0).frame.size.height;
  var w = $.NSScreen.screens.objectAtIndex(0).frame.size.width;
  out.writeData($(p.x.toFixed(1) + ' ' + p.y.toFixed(1) + ' ' + w + ' ' + h + '\n').dataUsingEncoding($.NSUTF8StringEncoding));
  delay(0.025);
}
"""


class GlobalMouse:
    """Background reader of the macOS pointer position (top-left origin, in points)."""

    def __init__(self) -> None:
        self.sample: Optional[Tuple[float, float, float]] = None  # (x, y, time)
        self.screen: Tuple[float, float] = (1440.0, 900.0)
        self.speed = 0.0  # points / second
        self.error: Optional[str] = None
        self._proc = None
        if sys.platform != "darwin" or not shutil.which("osascript"):
            self.error = "screen-wide tracking needs macOS"
            return
        try:
            self._proc = subprocess.Popen(
                ["osascript", "-l", "JavaScript", "-e", _JXA],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            )
        except OSError as exc:
            self.error = "could not start osascript: %s" % exc
            return
        threading.Thread(target=self._reader, daemon=True).start()

    @property
    def available(self) -> bool:
        return self._proc is not None and self.error is None

    def _reader(self) -> None:
        last = None
        for line in self._proc.stdout:
            try:
                x, y, w, h = (float(v) for v in line.split())
            except ValueError:
                continue
            now = time.monotonic()
            pos = (x, h - y)  # flip to top-left origin like the terminal
            if last is not None and now > last[2]:
                inst = math.hypot(pos[0] - last[0], pos[1] - last[1]) / (now - last[2])
                self.speed = self.speed * 0.5 + inst * 0.5
            self.screen = (w, h)
            last = (pos[0], pos[1], now)
            self.sample = last
        if self._proc is not None and self._proc.poll() not in (None, 0):
            self.error = "pointer helper stopped"

    def close(self) -> None:
        if self._proc is not None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self._proc.kill()
            self._proc = None


class AxisFit:
    """Least-squares fit of screen = a * cell + b along one axis."""

    def __init__(self, min_scale: float, max_scale: float, maxlen: int = 160) -> None:
        self.pairs: Deque[Tuple[float, float]] = deque(maxlen=maxlen)
        self.min_scale, self.max_scale = min_scale, max_scale
        self.a: Optional[float] = None
        self.b = 0.0

    def add(self, cell: float, screen: float) -> None:
        if self.a is not None and abs((screen - self.b) / self.a - cell) > 4.0:
            self.pairs.clear()  # the window moved or the font changed: start over
            self.a = None
        self.pairs.append((cell, screen))
        self._refit()

    def _refit(self) -> None:
        n = len(self.pairs)
        if n < 4:
            return
        mc = sum(p[0] for p in self.pairs) / n
        ms = sum(p[1] for p in self.pairs) / n
        var = sum((p[0] - mc) ** 2 for p in self.pairs) / n
        if var < 4.0:  # need a spread of a few cells to trust the slope
            return
        cov = sum((p[0] - mc) * (p[1] - ms) for p in self.pairs) / n
        a = cov / var
        if self.min_scale <= a <= self.max_scale:
            self.a, self.b = a, ms - a * mc

    def to_cell(self, screen: float) -> Optional[float]:
        return None if self.a is None else (screen - self.b) / self.a


class Calibrator:
    def __init__(self) -> None:
        self.x = AxisFit(3.0, 40.0)
        self.y = AxisFit(6.0, 90.0)

    def add(self, col: float, row: float, sx: float, sy: float) -> None:
        self.x.add(col, sx)
        self.y.add(row, sy)

    @property
    def calibrated(self) -> bool:
        return self.x.a is not None and self.y.a is not None

    def to_cell(self, sx: float, sy: float, cols: int, rows: int, screen: Tuple[float, float]) -> Tuple[float, float]:
        col = self.x.to_cell(sx)
        row = self.y.to_cell(sy)
        # Uncalibrated axis: assume a centered window with typical cell metrics.
        if col is None:
            col = cols / 2 + (sx - screen[0] / 2) / 7.5
        if row is None:
            row = rows / 2 + (sy - screen[1] / 2) / 16.0
        return col, row


class Tracker:
    """Produces the point (in cell coordinates) the eyes should look at."""

    TERM_FRESH = 0.20

    def __init__(self, mode: str, use_global: bool = True) -> None:
        self.mode = mode
        self.target: Tuple[float, float] = (0.0, 0.0)
        self.source = "none"
        self.last_activity = time.monotonic()
        self._term_pos: Optional[Tuple[float, float, float]] = None
        self._last_global: Optional[Tuple[float, float]] = None
        self._wander_next = 0.0
        self._wander_target = (0.0, 0.0)
        self.calib = Calibrator()
        self.glob: Optional[GlobalMouse] = GlobalMouse() if use_global and mode == "Auto" else None

    def close(self) -> None:
        if self.glob is not None:
            self.glob.close()

    def set_mode(self, mode: str) -> None:
        if mode == self.mode:
            return
        self.mode = mode
        if mode == "Auto" and self.glob is None:
            self.glob = GlobalMouse()
        elif mode != "Auto" and self.glob is not None:
            self.glob.close()
            self.glob = None

    def poke(self) -> None:
        self.last_activity = time.monotonic()

    def on_terminal_mouse(self, col: int, row: int) -> None:
        now = time.monotonic()
        c, r = col + 0.5, row + 0.5
        self._term_pos = (c, r, now)
        self.last_activity = now
        g = self.glob.sample if self.glob is not None else None
        if g is not None and now - g[2] < 0.06 and self.glob.speed < 600:
            self.calib.add(c, r, g[0], g[1])

    def nudge(self, dx: float, dy: float, cols: int, rows: int) -> None:
        x, y = self.target
        self.target = (min(max(x + dx, 0), cols - 1), min(max(y + dy, 0), rows - 1))
        self.last_activity = time.monotonic()
        self.source = "keyboard"

    @property
    def idle(self) -> float:
        return time.monotonic() - self.last_activity

    def update(self, cols: int, rows: int, idle_mode: str) -> Tuple[float, float]:
        now = time.monotonic()
        if self.mode == "Keyboard":
            if self.source != "keyboard":
                self.target, self.source = (cols / 2, rows / 2), "keyboard"
            return self.target
        if self.mode == "Wander":
            return self._wander(now, cols, rows)

        tp = self._term_pos
        if tp is not None and now - tp[2] < self.TERM_FRESH:
            self.target, self.source = (tp[0], tp[1]), "mouse"
        elif self.glob is not None and self.glob.sample is not None:
            sx, sy, _ = self.glob.sample
            if self._last_global is None or abs(sx - self._last_global[0]) + abs(sy - self._last_global[1]) > 0.5:
                if self._last_global is not None:
                    self.last_activity = now
                self._last_global = (sx, sy)
                self.target = self.calib.to_cell(sx, sy, cols, rows, self.glob.screen)
                self.source = "screen" if self.calib.calibrated else "screen~"
        elif tp is not None:
            self.target, self.source = (tp[0], tp[1]), "mouse"
        else:
            self.target, self.source = (cols / 2, rows / 2), "waiting"

        if idle_mode != "Stare" and self.idle > 8.0:
            return self._wander(now, cols, rows)
        return self.target

    def _wander(self, now: float, cols: int, rows: int) -> Tuple[float, float]:
        if now >= self._wander_next:
            self._wander_target = (random.uniform(0, cols), random.uniform(0, rows))
            self._wander_next = now + random.uniform(0.8, 3.0)
        self.source = "wander"
        return self._wander_target
