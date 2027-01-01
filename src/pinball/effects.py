"""Short-lived details of the picture. They change what the player sees, not the game."""

import math
import random
from dataclasses import dataclass
from enum import Enum, auto

from pinball.physics import (
    BallKicked,
    BumperHit,
    ChestHit,
    CrateHit,
    CratesCleared,
    Event,
    OrbitMade,
    PearlHit,
    PearlsLit,
    RampMade,
    SlingshotHit,
    World,
)
from pinball.rules import Command, Cue, Game, NudgeTable, Phase, PlayCue, RulesConfig, ZoneConfig
from pinball.table import CHEST_CENTER

_SPREAD_SPEED = 160.0
_BUBBLE_RISE = 120.0
_SOLID_RISE = 260.0
_SOLID_FALL = 900.0
"""Splinters and coins fall down again."""
_WAKE_SPEED = 500.0
"""A ball leaves bubbles above this speed."""
_WAKE_GAP = 26.0
"""Mean distance between two bubbles of the wake."""
_SHAKE_PIXELS = 0.05
"""Pixels of shake for each mm/s of nudge."""
_SHAKE_TIME = 0.35
_SHAKE_WAVES = 3
_FLASH_TIME = 0.16
_LIGHT_SHOW_TIME = 0.9
_ZONE_FADE_TIME = 1.2
_NEEDLE_TIME = 0.25
_DIVE_TIME = 0.6
_LID_TIME = 0.1
_HARPOON_TIME = 0.4


class Kind(Enum):
    BUBBLE = auto()
    SPLINTER = auto()
    COIN = auto()


@dataclass(slots=True)
class Particle:
    kind: Kind
    x: float
    y: float
    z: float
    vx: float
    vy: float
    vz: float
    radius: float
    time_left: float


@dataclass(slots=True)
class Flash:
    """A burst of light where the ball hit a part."""

    kind: Kind
    x: float
    y: float
    time_left: float

    @property
    def strength(self) -> float:
        return self.time_left / _FLASH_TIME


class Effects:
    def __init__(self, rules: RulesConfig) -> None:
        self.particles: list[Particle] = []
        self.flashes: list[Flash] = []
        self.oxygen = rules.oxygen_tank
        """Oxygen on the dial. The needle needs time to move."""
        self.depth = 0.0
        """Position of the submarine. Each zone is 1 deep."""
        self.chest = 0.0
        """How far the lid of the chest is open, from 0 to 1."""
        self.last_zone = self._zone = rules.zones[0]
        self._zone_fade_left = 0.0
        self._show_left = 0.0
        self._harpoon_left = 0.0
        self._rng = random.Random()
        self._push = 0.0, 0.0
        self._shake_left = 0.0

    @property
    def shake(self) -> tuple[int, int]:
        """Return the offset of the table picture in pixels."""
        share = self._shake_left / _SHAKE_TIME
        swing = share * math.cos((1 - share) * _SHAKE_WAVES * math.tau) * _SHAKE_PIXELS
        return round(self._push[0] * swing), round(-self._push[1] * swing)

    @property
    def light_show(self) -> bool:
        """Whether all the lamps blink, to celebrate a shot."""
        return self._show_left > 0

    @property
    def harpoon(self) -> float:
        """Return how far the harpoon is out. It shoots out at once and goes back slowly."""
        return self._harpoon_left / _HARPOON_TIME

    @property
    def last_zone_share(self) -> float:
        """Return how much of the last zone still shows through the new one."""
        return self._zone_fade_left / _ZONE_FADE_TIME

    def show(self, item: Event | Command) -> None:
        match item:
            case BumperHit(x, y):
                self._hit(x, y, Kind.BUBBLE, 10)
            case SlingshotHit(x, y):
                self._hit(x, y, Kind.BUBBLE, 6)
            case CrateHit(x, y):
                self._hit(x, y, Kind.SPLINTER, 16)
            case PearlHit(x, y):
                self._hit(x, y, Kind.BUBBLE, 8)
            case ChestHit(x, y):
                self._hit(x, y, Kind.COIN, 5)
            case BallKicked(x, y):
                self._hit(x, y, Kind.BUBBLE, 14)
                self._harpoon_left = _HARPOON_TIME
            case PlayCue(Cue.TREASURE):
                self._hit(*CHEST_CENTER, Kind.COIN, 45)
                self._show_left = _LIGHT_SHOW_TIME
            case OrbitMade() | RampMade() | CratesCleared() | PearlsLit() | PlayCue(Cue.SALVAGE):
                self._show_left = _LIGHT_SHOW_TIME
            case NudgeTable(vx, vy):
                self._push = vx, vy
                self._shake_left = _SHAKE_TIME

    def advance(self, dt: float, world: World, game: Game) -> None:
        self._shake_left = max(self._shake_left - dt, 0.0)
        self._show_left = max(self._show_left - dt, 0.0)
        self._zone_fade_left = max(self._zone_fade_left - dt, 0.0)
        self._harpoon_left = max(self._harpoon_left - dt, 0.0)
        if game.zone != self._zone:
            self.last_zone, self._zone = self._zone, game.zone
            self._zone_fade_left = _ZONE_FADE_TIME
        self.oxygen += (game.oxygen - self.oxygen) * min(dt / _NEEDLE_TIME, 1.0)
        self.depth += (_depth(game) - self.depth) * min(dt / _DIVE_TIME, 1.0)
        self.chest += (game.chest_share - self.chest) * min(dt / _LID_TIME, 1.0)
        for flash in self.flashes:
            flash.time_left -= dt
        self.flashes = [flash for flash in self.flashes if flash.time_left > 0]
        self._add_wakes(dt, world)
        for particle in self.particles:
            if particle.kind is not Kind.BUBBLE:
                particle.vz -= _SOLID_FALL * dt
            particle.x += particle.vx * dt
            particle.y += particle.vy * dt
            particle.z += particle.vz * dt
            particle.time_left -= dt
        self.particles = [
            particle for particle in self.particles if particle.time_left > 0 and particle.z > 0
        ]

    def _add_wakes(self, dt: float, world: World) -> None:
        for ball in world.balls:
            speed = math.hypot(ball.vx, ball.vy)
            if speed < _WAKE_SPEED or self._rng.random() > speed * dt / _WAKE_GAP:
                continue
            floor = world.ramp.height(ball.x, ball.y) if ball.on_ramp else 0.0
            self._add(Kind.BUBBLE, ball.x, ball.y, floor + 13.0, 0.15, _BUBBLE_RISE)

    def _hit(self, x: float, y: float, kind: Kind, count: int) -> None:
        self.flashes.append(Flash(kind, x, y, _FLASH_TIME))
        rise = _BUBBLE_RISE if kind is Kind.BUBBLE else _SOLID_RISE
        for _ in range(count):
            self._add(kind, x, y, 12.0, 1.0, rise * self._rng.uniform(0.6, 1.3))

    def _add(self, kind: Kind, x: float, y: float, z: float, spread: float, vz: float) -> None:
        angle = self._rng.uniform(0, math.tau)
        speed = self._rng.uniform(0.2, 1.0) * _SPREAD_SPEED * spread
        self.particles.append(
            Particle(
                kind=kind,
                x=x,
                y=y,
                z=z,
                vx=speed * math.cos(angle),
                vy=speed * math.sin(angle),
                vz=vz,
                radius=self._rng.uniform(1.5, 5.0),
                time_left=self._rng.uniform(0.3, 0.8),
            )
        )


def _depth(game: Game) -> float:
    """Return how deep the dive is. Each step of the mission goes deeper into the zone."""
    zone: ZoneConfig = game.zone
    steps = {
        Phase.EXPLORE: 0,
        Phase.START: 1,
        Phase.SALVAGE: 1 + game.shots_made,
        Phase.DESCEND: 1 + len(zone.shots),
    }
    share = (steps[game.phase] + 0.5) / (len(zone.shots) + 2)
    return game.config.zones.index(zone) + share
