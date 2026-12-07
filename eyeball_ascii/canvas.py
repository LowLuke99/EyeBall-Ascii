"""A grid of (char, style) cells that can render itself as a minimal ANSI diff."""
from __future__ import annotations

from typing import List, Optional, Tuple

from .color import RESET

Cell = Tuple[str, str]
BLACK_BG = "\x1b[0;38;5;250;48;5;16m"
BLANK: Cell = (" ", BLACK_BG)


class Canvas:
    def __init__(self, w: int, h: int, fill: Cell = BLANK) -> None:
        self.w, self.h = w, h
        self.rows: List[List[Cell]] = [[fill] * w for _ in range(h)]

    def copy(self) -> "Canvas":
        c = Canvas.__new__(Canvas)
        c.w, c.h = self.w, self.h
        c.rows = [row[:] for row in self.rows]
        return c

    def clear(self, fill: Cell = BLANK) -> None:
        for row in self.rows:
            row[:] = [fill] * self.w

    def put(self, x: int, y: int, ch: str, style: str) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            self.rows[y][x] = (ch, style)

    def text(self, x: int, y: int, s: str, style: str) -> None:
        if not 0 <= y < self.h:
            return
        row = self.rows[y]
        for i, ch in enumerate(s):
            if 0 <= x + i < self.w:
                row[x + i] = (ch, style)

    def center_text(self, y: int, s: str, style: str) -> int:
        x = max(0, (self.w - len(s)) // 2)
        self.text(x, y, s, style)
        return x

    def diff(self, prev: Optional["Canvas"]) -> str:
        """ANSI string that turns ``prev`` (or a cleared screen) into this canvas."""
        out = []
        cur_style = None
        cx = cy = -1
        for y, row in enumerate(self.rows):
            prow = prev.rows[y] if prev is not None else None
            for x, cell in enumerate(row):
                if prow is not None and prow[x] == cell:
                    continue
                if cy != y or cx != x:
                    out.append("\x1b[%d;%dH" % (y + 1, x + 1))
                ch, style = cell
                if style != cur_style:
                    out.append(style)
                    cur_style = style
                out.append(ch)
                cx, cy = x + 1, y
        if out:
            out.append(RESET)
        return "".join(out)
