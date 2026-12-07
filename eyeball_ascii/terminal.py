"""Raw-mode terminal session: alternate screen, mouse tracking, diffed output."""
from __future__ import annotations

import os
import select
import signal
import sys
import termios
import tty
from typing import List, Optional, Tuple

from .canvas import Canvas
from .inputs import Event, parse

# 1000: clicks, 1002: drag, 1003: any motion, 1006: SGR coordinates (no 223-column limit)
_ENTER = "\x1b[?1049h\x1b[?25l\x1b[?7l\x1b[?1000h\x1b[?1002h\x1b[?1003h\x1b[?1006h\x1b[0m\x1b[2J"
_LEAVE = "\x1b[?1006l\x1b[?1003l\x1b[?1002l\x1b[?1000l\x1b[0m\x1b[?7h\x1b[?25h\x1b[?1049l"


class Terminal:
    def __init__(self) -> None:
        self.fd_in = sys.stdin.fileno()
        self.fd_out = sys.stdout.fileno()
        self._saved_attrs = None
        self._saved_handlers = {}
        self._pending = b""
        self._prev: Optional[Canvas] = None
        self.resized = True

    # -- lifecycle -------------------------------------------------------
    def __enter__(self) -> "Terminal":
        if not (os.isatty(self.fd_in) and os.isatty(self.fd_out)):
            raise RuntimeError("EyeBall ASCII needs an interactive terminal (stdin/stdout must be a TTY).")
        self._saved_attrs = termios.tcgetattr(self.fd_in)
        tty.setraw(self.fd_in)
        self._saved_handlers[signal.SIGWINCH] = signal.signal(signal.SIGWINCH, self._on_resize)
        for sig in (signal.SIGTERM, signal.SIGHUP):
            self._saved_handlers[sig] = signal.signal(sig, self._on_terminate)
        self.write(_ENTER)
        return self

    def __exit__(self, *exc) -> None:
        try:
            self.write(_LEAVE)
        finally:
            if self._saved_attrs is not None:
                termios.tcsetattr(self.fd_in, termios.TCSAFLUSH, self._saved_attrs)
            for sig, handler in self._saved_handlers.items():
                signal.signal(sig, handler)

    def _on_resize(self, *_args) -> None:
        self.resized = True

    @staticmethod
    def _on_terminate(*_args) -> None:
        raise SystemExit(0)  # unwinds through __exit__ so the terminal is restored

    # -- io ----------------------------------------------------------------
    def size(self) -> Tuple[int, int]:
        try:
            s = os.get_terminal_size(self.fd_out)
            return max(1, s.columns), max(1, s.lines)
        except OSError:
            return 80, 24

    def write(self, data: str) -> None:
        raw = data.encode("utf-8")
        while raw:
            try:
                n = os.write(self.fd_out, raw)
            except InterruptedError:
                continue
            raw = raw[n:]

    def read_events(self, timeout: float) -> List[Event]:
        try:
            ready, _, _ = select.select([self.fd_in], [], [], max(0.0, timeout))
        except InterruptedError:  # SIGWINCH during select
            return []
        if not ready:
            return []
        data = os.read(self.fd_in, 4096)
        events, self._pending = parse(self._pending + data)
        return events

    def present(self, canvas: Canvas) -> None:
        if self._prev is None or self._prev.w != canvas.w or self._prev.h != canvas.h:
            self.write("\x1b[0m\x1b[2J")
            self._prev = None
        self.write(canvas.diff(self._prev))
        self._prev = canvas.copy()

    def invalidate(self) -> None:
        self._prev = None
