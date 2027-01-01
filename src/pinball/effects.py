"""Bubbles and table shake. They change the picture, not the game."""

import math
import random
from dataclasses import dataclass

from pinball.physics import BumperHit, CrateHit, Event, SlingshotHit
from pinball.rules import Command, NudgeTable

_BUBBLE_SPEED = 160.0
_BUBBLE_RISE = 120.0
_SHAKE_PIXELS = 0.05
"""Pixels of shake for each mm/s of nudge."""
_SHAKE_TIME = 0.35
_SHAKE_WAVES = 3


@dataclass(slots=True)
class Bubble:
    x: float
    y: float
    z: float
    vx: float
    vy: float
    radius: float
    time_left: float


class Effects:
    def __init__(self) -> None:
        self.bubbles: list[Bubble] = []
        self._rng = random.Random()
        self._push = 0.0, 0.0
        self._shake_left = 0.0

    @property
    def shake(self) -> tuple[int, int]:
        """Return the offset of the table picture in pixels."""
        share = self._shake_left / _SHAKE_TIME
        swing = share * math.cos((1 - share) * _SHAKE_WAVES * math.tau) * _SHAKE_PIXELS
        return round(self._push[0] * swing), round(-self._push[1] * swing)

    def show(self, item: Event | Command) -> None:
        match item:
            case BumperHit(x, y):
                self._burst(x, y, 10)
            case SlingshotHit(x, y):
                self._burst(x, y, 6)
            case CrateHit(x, y):
                self._burst(x, y, 18)
            case NudgeTable(vx, vy):
                self._push = vx, vy
                self._shake_left = _SHAKE_TIME

    def advance(self, dt: float) -> None:
        self._shake_left = max(self._shake_left - dt, 0.0)
        for bubble in self.bubbles:
            bubble.x += bubble.vx * dt
            bubble.y += bubble.vy * dt
            bubble.z += _BUBBLE_RISE * dt
            bubble.time_left -= dt
        self.bubbles = [bubble for bubble in self.bubbles if bubble.time_left > 0]

    def _burst(self, x: float, y: float, count: int) -> None:
        for _ in range(count):
            angle = self._rng.uniform(0, math.tau)
            speed = self._rng.uniform(0.2, 1.0) * _BUBBLE_SPEED
            self.bubbles.append(
                Bubble(
                    x=x,
                    y=y,
                    z=10.0,
                    vx=speed * math.cos(angle),
                    vy=speed * math.sin(angle),
                    radius=self._rng.uniform(2.0, 6.0),
                    time_left=self._rng.uniform(0.3, 0.8),
                )
            )
