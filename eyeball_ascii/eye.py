"""Eye behaviour: saccades, micro-saccades, blinking, pupil response, moods."""
from __future__ import annotations

import math
import random

MAX_YAW = 0.80    # radians left/right
MAX_PITCH = 0.52  # radians up/down
BLINK_INTERVAL = {"Slow": 7.0, "Normal": 4.0, "Fast": 1.8, "Never": 0.0}
CLOSE_T, HOLD_T, OPEN_T = 0.07, 0.04, 0.14


def spring(x: float, v: float, target: float, omega: float, dt: float):
    """Critically damped spring, exact step (stable for any dt)."""
    d = x - target
    e = math.exp(-omega * dt)
    tmp = (v + omega * d) * dt
    return target + (d + tmp) * e, (v - omega * tmp) * e


class EyeState:
    def __init__(self, seed: int, blink_rate: str = "Normal") -> None:
        self.rng = random.Random(seed)
        self.yaw = self.pitch = 0.0
        self.vyaw = self.vpitch = 0.0
        self.goal_yaw = self.goal_pitch = 0.0
        self.micro = (0.0, 0.0)
        self.next_micro = 0.0
        self.pupil = 0.45      # pupil radius as a fraction of the iris radius
        self.vpupil = 0.0
        self.pupil_bias = 0.0  # user-controlled with the scroll wheel
        self.blink = 0.0       # 0 open .. 1 closed
        self.blink_t = None    # seconds into the current blink (negative = gap before it), None when idle
        self.blink_queue = 0
        self.squint = 0.0      # after being poked
        self.startle = 0.0     # wide-eyed surprise, decays
        self.drowsy = 0.0      # 0 awake .. 1 asleep
        self.narrow = 0.0      # menacing squint when the cursor comes close
        self.narrow_goal = 0.0
        self.pulse = 0.0       # heartbeat glow 0..1, driven by the scene
        self.rage = 0.0        # flare-up after a click, decays
        self.time = self.rng.uniform(0, 100)
        self.hippus_phase = self.rng.uniform(0, 6.28)
        self.blink_rate = blink_rate
        self.next_blink = self._blink_delay()

    # -- triggers ------------------------------------------------------------
    def _blink_delay(self) -> float:
        mean = BLINK_INTERVAL.get(self.blink_rate, 4.0)
        if mean <= 0:
            return float("inf")
        return self.time + mean * self.rng.uniform(0.35, 1.6)

    def set_blink_rate(self, rate: str) -> None:
        self.blink_rate = rate
        self.next_blink = self._blink_delay()

    def blink_now(self, double: bool = False) -> None:
        if self.blink_t is None:
            self.blink_t = 0.0
        self.blink_queue = 1 if double else 0

    def startle_now(self) -> None:
        self.startle = 1.0
        self.rage = 1.0
        self.drowsy = 0.0

    def poke(self) -> None:
        self.squint = 1.0
        self.blink_now(double=True)

    def look(self, yaw: float, pitch: float) -> None:
        # Elliptical clamp to the anatomical range.
        k = math.hypot(yaw / MAX_YAW, pitch / MAX_PITCH)
        if k > 1:
            yaw, pitch = yaw / k, pitch / k
        jump = math.hypot(yaw - self.goal_yaw, pitch - self.goal_pitch)
        if jump > 0.7 and self.blink_t is None and self.rng.random() < 0.25:
            self.blink_now()  # people often blink during big gaze shifts
        self.goal_yaw, self.goal_pitch = yaw, pitch

    # -- simulation --------------------------------------------------------------
    def update(self, dt: float, pupil_goal: float = 0.45) -> None:
        self.time += dt
        t = self.time

        if t >= self.next_micro:  # micro-saccades: tiny involuntary jumps
            self.micro = (self.rng.gauss(0, 0.018), self.rng.gauss(0, 0.014))
            self.next_micro = t + self.rng.uniform(0.35, 1.6)
        gy = self.goal_yaw + self.micro[0]
        gp = self.goal_pitch + self.micro[1] - 0.25 * self.drowsy
        far = math.hypot(gy - self.yaw, gp - self.pitch)
        omega = 34.0 if far > 0.12 else 16.0  # saccade vs smooth pursuit
        self.yaw, self.vyaw = spring(self.yaw, self.vyaw, gy, omega, dt)
        self.pitch, self.vpitch = spring(self.pitch, self.vpitch, gp, omega, dt)

        hippus = 0.018 * math.sin(t * 1.7 + self.hippus_phase) + 0.01 * math.sin(t * 0.63)
        goal = pupil_goal + self.pupil_bias + hippus - 0.2 * self.startle + 0.12 * self.drowsy
        goal = min(0.82, max(0.16, goal))
        self.pupil, self.vpupil = spring(self.pupil, self.vpupil, goal, 9.0 if goal < self.pupil else 4.0, dt)

        self.startle = max(0.0, self.startle - dt * 1.1)
        self.rage = max(0.0, self.rage - dt * 0.45)
        self.narrow += (self.narrow_goal - self.narrow) * min(1.0, dt * 3.0)
        self.squint = max(0.0, self.squint - dt * 1.6)

        if self.blink_t is None and t >= self.next_blink and self.drowsy < 0.95:
            self.blink_now(double=self.rng.random() < 0.15)
        self._advance_blink(dt)

    def _advance_blink(self, dt: float) -> None:
        if self.blink_t is None:
            self.blink = 0.0
            return
        self.blink_t += dt * (0.55 if self.drowsy > 0.3 else 1.0)  # sleepy blinks are slow
        s = self.blink_t
        if s < 0:
            self.blink = 0.0
        elif s < CLOSE_T:
            self.blink = (s / CLOSE_T) ** 2
        elif s < CLOSE_T + HOLD_T:
            self.blink = 1.0
        elif s < CLOSE_T + HOLD_T + OPEN_T:
            k = (s - CLOSE_T - HOLD_T) / OPEN_T
            self.blink = (1 - k) ** 2
        else:
            self.blink = 0.0
            if self.blink_queue > 0:
                self.blink_queue -= 1
                self.blink_t = -0.08  # short gap, then blink again
                return
            self.blink_t = None
            self.next_blink = self._blink_delay()

    @property
    def openness(self) -> float:
        """How far the upper lid is raised (1 = normal)."""
        base = 1.0 + 0.22 * self.startle - 0.62 * self.drowsy - 0.35 * self.squint - 0.3 * self.narrow
        return max(0.0, base) * (1.0 - self.blink)
