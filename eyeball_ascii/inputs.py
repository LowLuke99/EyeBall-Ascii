"""Decode raw terminal bytes into key and mouse events.

Supports SGR (1006) and legacy X10 mouse reports, CSI/SS3 cursor keys and
plain UTF-8 characters. Incomplete escape sequences are returned as leftover
bytes so they can be completed by the next read.
"""
from __future__ import annotations

import re
from typing import List, NamedTuple, Tuple, Union


class Key(NamedTuple):
    name: str  # 'up', 'down', 'left', 'right', 'enter', 'esc', 'tab', 'backspace', 'ctrl-c', or a character


class Mouse(NamedTuple):
    x: int  # 0-based column
    y: int  # 0-based row
    kind: str  # 'move', 'drag', 'press', 'release', 'scroll-up', 'scroll-down'
    button: int  # 0 left, 1 middle, 2 right, 3 none


Event = Union[Key, Mouse]

_SGR_MOUSE = re.compile(rb"\x1b\[<(\d+);(\d+);(\d+)([Mm])")
_CSI = re.compile(rb"\x1b\[([0-9;?]*)([\x40-\x7e])")
_CSI_PARTIAL = re.compile(rb"\x1b\[[0-9;?<]*$")

_CSI_KEYS = {b"A": "up", b"B": "down", b"C": "right", b"D": "left", b"H": "home", b"F": "end", b"Z": "shift-tab"}
_TILDE_KEYS = {b"1": "home", b"3": "delete", b"4": "end", b"5": "pageup", b"6": "pagedown", b"7": "home", b"8": "end"}
_CTRL = {b"\r": "enter", b"\n": "enter", b"\t": "tab", b"\x7f": "backspace", b"\x08": "backspace", b"\x03": "ctrl-c"}


def _mouse_from_code(code: int, x: int, y: int, released: bool) -> Mouse:
    button = code & 3
    if code & 64:
        return Mouse(x, y, "scroll-down" if button & 1 else "scroll-up", 3)
    if code & 32:
        return Mouse(x, y, "move" if button == 3 else "drag", button)
    if released or button == 3:
        return Mouse(x, y, "release", button)
    return Mouse(x, y, "press", button)


def parse(buf: bytes) -> Tuple[List[Event], bytes]:
    """Return (events, leftover). ``leftover`` is an incomplete trailing sequence."""
    events: List[Event] = []
    i, n = 0, len(buf)
    while i < n:
        b = buf[i:i + 1]
        if b != b"\x1b":
            if b in _CTRL:
                events.append(Key(_CTRL[b]))
                i += 1
                continue
            # UTF-8 character (1-4 bytes)
            lead = buf[i]
            size = 1 if lead < 0x80 else 2 if lead < 0xE0 else 3 if lead < 0xF0 else 4
            if i + size > n:
                return events, buf[i:]
            ch = buf[i:i + size].decode("utf-8", errors="replace")
            if ch.isprintable():
                events.append(Key(ch))
            i += size
            continue

        rest = buf[i:]
        if len(rest) == 1:
            events.append(Key("esc"))  # a lone ESC: escape sequences arrive in one read
            i += 1
            continue
        m = _SGR_MOUSE.match(rest)
        if m:
            code, x, y = int(m.group(1)), int(m.group(2)) - 1, int(m.group(3)) - 1
            events.append(_mouse_from_code(code, x, y, m.group(4) == b"m"))
            i += m.end()
            continue
        if rest.startswith(b"\x1b[M"):
            if len(rest) < 6:
                return events, rest
            code, x, y = rest[3] - 32, rest[4] - 33, rest[5] - 33
            events.append(_mouse_from_code(code, x, y, (code & 3) == 3 and not code & 32))
            i += 6
            continue
        if rest.startswith(b"\x1bO"):
            if len(rest) < 3:
                return events, rest
            name = _CSI_KEYS.get(rest[2:3])
            if name:
                events.append(Key(name))
            i += 3
            continue
        m = _CSI.match(rest)
        if m:
            params, final = m.group(1), m.group(2)
            if final == b"~":
                name = _TILDE_KEYS.get(params.split(b";")[0])
            else:
                name = _CSI_KEYS.get(final)
            if name:
                events.append(Key(name))
            i += m.end()
            continue
        if _CSI_PARTIAL.match(rest):
            return events, rest
        # ESC followed by an ordinary byte (Alt+key): report ESC, then the key.
        events.append(Key("esc"))
        i += 1
    return events, b""
