"""User settings: immutable dataclass + JSON persistence in ~/.config."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields, replace
from typing import Dict, List, Tuple

from .textures import IRIS_PRESETS, SCLERA_PRESETS, SKIN_PRESETS

OPTIONS: Dict[str, List[str]] = {
    "theme": ["Dark Fantasy", "Natural"],
    "iris": list(IRIS_PRESETS),
    "pupil": ["Round", "Slit"],
    "style": ["HD Blocks", "ASCII Shaded", "ASCII Color", "Mono ASCII", "Phosphor"],
    "skin": list(SKIN_PRESETS),
    "sclera": list(SCLERA_PRESETS),
    "veins": ["Horror", "Bloodshot", "Subtle", "None"],
    "blink": ["Normal", "Slow", "Fast", "Never"],
    "tracking": ["Auto", "Terminal only", "Keyboard", "Wander"],
    "idle": ["Wander + Sleep", "Wander", "Stare"],
    "color_depth": ["Auto", "256 colors", "Truecolor"],
    "fps": ["30", "60", "20"],
    "hud": ["On", "Off"],
}

LABELS: List[Tuple[str, str]] = [
    ("theme", "Theme"),
    ("iris", "Iris color"),
    ("pupil", "Pupil shape"),
    ("style", "Render style"),
    ("skin", "Skin tone"),
    ("sclera", "Eye white"),
    ("veins", "Veins"),
    ("blink", "Blink rate"),
    ("tracking", "Cursor tracking"),
    ("idle", "When idle"),
    ("color_depth", "Color depth"),
    ("fps", "Frame rate"),
    ("hud", "Help bar"),
]


@dataclass(frozen=True)
class Settings:
    theme: str = "Dark Fantasy"
    iris: str = "Hellfire"
    pupil: str = "Slit"
    style: str = "HD Blocks"
    skin: str = "Demon"
    sclera: str = "Bloodshot"
    veins: str = "Horror"
    blink: str = "Normal"
    tracking: str = "Auto"
    idle: str = "Wander + Sleep"
    color_depth: str = "Auto"
    fps: str = "30"
    hud: str = "On"

    def cycle(self, key: str, step: int = 1) -> "Settings":
        values = OPTIONS[key]
        i = values.index(getattr(self, key))
        return replace(self, **{key: values[(i + step) % len(values)]})

    def with_value(self, key: str, value: str) -> "Settings":
        if value not in OPTIONS.get(key, ()):
            raise ValueError("invalid value %r for %s" % (value, key))
        return replace(self, **{key: value})


def config_path() -> str:
    override = os.environ.get("EYEBALL_ASCII_CONFIG")
    if override:
        return override
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "eyeball-ascii", "settings-v2.json")


def load(path: str = "") -> Settings:
    """Read settings; any missing, unreadable or invalid value falls back to its default."""
    path = path or config_path()
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        return Settings()
    if not isinstance(raw, dict):
        return Settings()
    valid = {f.name: raw[f.name] for f in fields(Settings) if raw.get(f.name) in OPTIONS[f.name]}
    return Settings(**valid)


def save(settings: Settings, path: str = "") -> bool:
    path = path or config_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(asdict(settings), fh, indent=2)
        os.replace(tmp, path)
        return True
    except OSError:
        return False
