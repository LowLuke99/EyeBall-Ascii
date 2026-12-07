"""Per-frame information shared by every screen."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Tuple

from .color import Palette
from .settings import Settings


@dataclass
class Context:
    palette: Palette
    settings: Settings
    cols: int = 80
    rows: int = 24
    dt: float = 1 / 30
    time: float = 0.0
    target: Tuple[float, float] = (40.0, 12.0)  # where the eyes should look, in cells
    idle: float = 0.0                           # seconds since the last user input
    source: str = "none"                        # what the tracker is following
    fps: float = 0.0
    atmo: Any = None                            # Atmosphere when the dark-fantasy theme is on
    rage: float = 0.0                           # strongest rage among the eyes (speeds the heartbeat)

    @property
    def fantasy(self) -> bool:
        return self.settings.theme == "Dark Fantasy"
