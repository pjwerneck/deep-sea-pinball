"""Game rules. World events come in and commands for the world go out."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum, auto

from pinball.physics import (
    BallDrained,
    BallKicked,
    BallLaunched,
    BellEntered,
    BumperHit,
    ChestHit,
    CrateHit,
    CratesCleared,
    Event,
    Lamp,
    OrbitMade,
    PearlHit,
    PearlsLit,
    RampMade,
    SlingshotHit,
    SpinnerTurned,
)

_SHOT_LAMPS = {OrbitMade: Lamp.ORBIT, RampMade: Lamp.RAMP, CratesCleared: Lamp.CRATES}
_SHOT_TEXTS = {
    OrbitMade: "Shoot the left lane",
    RampMade: "Shoot the ramp",
    CratesCleared: "Knock down all the crates",
}


@dataclass(frozen=True)
class ZoneConfig:
    name: str
    top: int
    bottom: int
    multiplier: int
    current: float
    dark: bool
    mission: str
    shots: tuple[type, ...]

    def __post_init__(self) -> None:
        if not self.shots or not set(self.shots) <= set(_SHOT_LAMPS):
            raise ValueError(f"ZoneConfig.shots must be from {set(_SHOT_LAMPS)}, got {self.shots}")


@dataclass(frozen=True)
class RulesConfig:
    balls: int
    ball_save: float
    bell_hold: float
    eject_gap: float
    """Shortest time between two balls from the bell."""
    crate_reset_delay: float
    notice_time: float
    oxygen_tank: float
    low_oxygen: float
    ramp_oxygen: float
    pearl_save: float
    """Ball save time for all the pearls."""
    chest_hits: int
    """Hits that open the chest."""
    chest_open_time: float
    nudge_speed: float
    nudges_allowed: int
    """One more nudge than this in the nudge window tilts the table."""
    nudge_window: float
    points: Mapping[type, int]
    chest_bonus: int
    mission_points: int
    surfacing_bonus: int
    zones: tuple[ZoneConfig, ...]

    def __post_init__(self) -> None:
        if self.balls < 1:
            raise ValueError(f"RulesConfig.balls must be 1 or more, got {self.balls}")
        if self.chest_hits < 1:
            raise ValueError(f"RulesConfig.chest_hits must be 1 or more, got {self.chest_hits}")
        if self.oxygen_tank <= 0:
            raise ValueError(f"RulesConfig.oxygen_tank must be positive, got {self.oxygen_tank}")
        if not self.zones:
            raise ValueError("RulesConfig.zones must have 1 or more zones, got none")
        for name in (
            "ball_save",
            "bell_hold",
            "eject_gap",
            "crate_reset_delay",
            "notice_time",
            "low_oxygen",
            "ramp_oxygen",
            "pearl_save",
            "chest_open_time",
            "nudge_speed",
            "nudges_allowed",
            "nudge_window",
        ):
            if getattr(self, name) < 0:
                raise ValueError(
                    f"RulesConfig.{name} must not be negative, got {getattr(self, name)}"
                )


RULES = RulesConfig(
    balls=3,
    ball_save=10.0,
    bell_hold=1.0,
    eject_gap=0.7,
    crate_reset_delay=1.0,
    notice_time=4.0,
    oxygen_tank=60.0,
    low_oxygen=15.0,
    ramp_oxygen=20.0,
    pearl_save=8.0,
    chest_hits=6,
    chest_open_time=3.0,
    nudge_speed=220.0,
    nudges_allowed=3,
    nudge_window=6.0,
    points={
        SlingshotHit: 10,
        BumperHit: 100,
        SpinnerTurned: 50,
        ChestHit: 250,
        CrateHit: 500,
        PearlHit: 500,
        OrbitMade: 1_000,
        RampMade: 2_000,
        CratesCleared: 5_000,
    },
    chest_bonus=10_000,
    mission_points=25_000,
    surfacing_bonus=100_000,
    zones=(
        ZoneConfig(
            name="Sunlight",
            top=0,
            bottom=200,
            multiplier=1,
            current=0.0,
            dark=False,
            mission="Harbor barge",
            shots=(OrbitMade, OrbitMade),
        ),
        ZoneConfig(
            name="Twilight",
            top=200,
            bottom=1_000,
            multiplier=2,
            current=600.0,
            dark=False,
            mission="Cargo plane",
            shots=(RampMade, RampMade, OrbitMade),
        ),
        ZoneConfig(
            name="Midnight",
            top=1_000,
            bottom=4_000,
            multiplier=3,
            current=0.0,
            dark=True,
            mission="Treasure galleon",
            shots=(OrbitMade, RampMade, CratesCleared),
        ),
    ),
)


class Cue(Enum):
    """A sound that does not come from a world event."""

    FLIPPER = auto()
    SALVAGE = auto()
    TREASURE = auto()
    LOW_OXYGEN = auto()
    NO_OXYGEN = auto()
    TILT = auto()
    GAME_OVER = auto()


@dataclass(frozen=True)
class ServeBall:
    pass


@dataclass(frozen=True)
class LoadBell:
    pass


@dataclass(frozen=True)
class EjectBall:
    pass


@dataclass(frozen=True)
class ResetCrates:
    pass


@dataclass(frozen=True)
class SetKickback:
    ready: bool


@dataclass(frozen=True)
class SetLamps:
    lit: frozenset[Lamp]


@dataclass(frozen=True)
class SetCurrent:
    acceleration: float


@dataclass(frozen=True)
class NudgeTable:
    vx: float
    vy: float


@dataclass(frozen=True)
class PlayCue:
    cue: Cue


type Command = (
    ServeBall
    | LoadBell
    | EjectBall
    | ResetCrates
    | SetKickback
    | SetLamps
    | SetCurrent
    | NudgeTable
    | PlayCue
)


class Phase(Enum):
    EXPLORE = auto()
    """The crates light the bell."""
    START = auto()
    """The bell starts the mission."""
    SALVAGE = auto()
    """The mission shots count."""
    DESCEND = auto()
    """The bell collects the salvage."""


class Game:
    def __init__(self, config: RulesConfig) -> None:
        self.config = config
        self.score = 0
        self.ball = 1
        self.over = False
        self.tilted = False
        self.time = 0.0
        self.oxygen = config.oxygen_tank
        self._rolling = 0
        """Balls in play, without the balls in the bell or in the plunger lane."""
        self._held = 0
        self._next_eject = 0.0
        self._nudges: list[float] = []
        self._save_ends: float | None = None
        """End of the ball save, or None before the first launch of the ball."""
        self._chest_hits = 0
        self._chest_closes = 0.0
        self._notice = ""
        self._notice_ends = 0.0
        self._scheduled: list[tuple[float, Command]] = []
        self._schedule(0.0, ServeBall())
        self._schedule(0.0, SetKickback(True))
        self._go_to(0, Phase.EXPLORE)

    @property
    def zone(self) -> ZoneConfig:
        return self.config.zones[self._zone_index]

    @property
    def ball_save_on(self) -> bool:
        started = self._save_ends is not None
        return started and self.time < self._save_ends and not self.tilted

    @property
    def chest_share(self) -> float:
        """Return how far the chest is open, from 0 to 1."""
        if self.time < self._chest_closes:
            return 1.0
        return self._chest_hits / self.config.chest_hits

    @property
    def notice(self) -> str | None:
        """The news to show now, or None if there is no recent news."""
        return self._notice if self.time < self._notice_ends else None

    @property
    def objective(self) -> str:
        match self.phase:
            case Phase.EXPLORE:
                return "Knock down all the crates to light the diving bell"
            case Phase.START:
                return f"Shoot the diving bell to start the mission: {self.zone.mission}"
            case Phase.SALVAGE:
                shots = self.zone.shots
                text = _SHOT_TEXTS[shots[self.shots_made]]
                return f"{self.zone.mission}: {text} (shot {self.shots_made + 1} of {len(shots)})"
            case Phase.DESCEND:
                return "Shoot the diving bell to collect the salvage"

    def advance(self, events: list[Event], dt: float) -> list[Command]:
        """Apply the events of one step and return the commands that are due."""
        self.time += dt
        if self._rolling:
            self._use_oxygen(dt)
        for event in events:
            self._apply(event)
            assert self._rolling >= 0, f"{event} left {self._rolling} balls in play"
        due = [command for time, command in self._scheduled if time <= self.time]
        self._scheduled = [entry for entry in self._scheduled if entry[0] > self.time]
        ejected = due.count(EjectBall())
        self._held -= ejected
        self._rolling += ejected
        return due

    def nudge(self, dx: int, dy: int) -> None:
        """Push the table in a direction. Too many nudges in a short time tilt it."""
        if self.tilted or not self._rolling:
            return
        self._schedule(
            0.0, NudgeTable(dx * self.config.nudge_speed, dy * self.config.nudge_speed)
        )
        window_start = self.time - self.config.nudge_window
        self._nudges = [time for time in self._nudges if time > window_start] + [self.time]
        if len(self._nudges) > self.config.nudges_allowed:
            self.tilted = True
            self._schedule(0.0, PlayCue(Cue.TILT))
            self._schedule(0.0, SetKickback(False))
        elif len(self._nudges) == self.config.nudges_allowed:
            self._announce("Careful! One more nudge tilts the table")

    def _use_oxygen(self, dt: float) -> None:
        was_low = self.oxygen < self.config.low_oxygen
        self.oxygen -= dt
        if self.oxygen < self.config.low_oxygen and not was_low:
            self._schedule(0.0, PlayCue(Cue.LOW_OXYGEN))
        if self.oxygen <= 0:
            self._schedule(0.0, PlayCue(Cue.NO_OXYGEN))
            self.oxygen = self.config.oxygen_tank
            self._go_to(max(self._zone_index - 1, 0), Phase.EXPLORE)
            self._announce(f"Out of oxygen! Back to {self.zone.name}")

    def _apply(self, event: Event) -> None:
        match event:
            case BallLaunched():
                self._rolling += 1
                if self._save_ends is None:
                    self._save_ends = self.time + self.config.ball_save
            case BellEntered():
                self._rolling -= 1
                self._hold_ball()
            case CratesCleared():
                self._schedule(self.config.crate_reset_delay, ResetCrates())
            case BallDrained():
                self._rolling -= 1
                if not self._rolling and not self._held:
                    self._end_ball()
                return
        # The spinner can still turn after the last ball.
        if not self.tilted and not self.over:
            self._reward(event)
            self._advance_mission(event)

    def _hold_ball(self) -> None:
        self._held += 1
        eject_time = max(self.time + self.config.bell_hold, self._next_eject)
        self._next_eject = eject_time + self.config.eject_gap
        self._scheduled.append((eject_time, EjectBall()))

    def _reward(self, event: Event) -> None:
        if type(event) in self.config.points:
            self.score += self.config.points[type(event)] * self.zone.multiplier
        match event:
            case RampMade():
                self.oxygen = min(self.oxygen + self.config.ramp_oxygen, self.config.oxygen_tank)
            case PearlsLit():
                self._save_ends = max(self._save_ends, self.time + self.config.pearl_save)
                self._announce("All pearls lit! Ball save is on")
            case BallKicked():
                self._announce("Harpoon! The ball stays in play")
            case ChestHit() if self.time >= self._chest_closes:
                self._hit_chest()

    def _hit_chest(self) -> None:
        self._chest_hits += 1
        if self._chest_hits < self.config.chest_hits:
            return
        bonus = self.config.chest_bonus * self.zone.multiplier
        self.score += bonus
        self._chest_hits = 0
        self._chest_closes = self.time + self.config.chest_open_time
        self._schedule(0.0, PlayCue(Cue.TREASURE))
        self._announce(f"Treasure! Bonus {bonus:,}")

    def _advance_mission(self, event: Event) -> None:
        match self.phase, event:
            case Phase.EXPLORE, CratesCleared():
                self._go_to(self._zone_index, Phase.START)
            case Phase.START, BellEntered():
                self._go_to(self._zone_index, Phase.SALVAGE)
            case Phase.SALVAGE, _ if type(event) is self.zone.shots[self.shots_made]:
                made = self.shots_made + 1
                if made == len(self.zone.shots):
                    self._go_to(self._zone_index, Phase.DESCEND)
                else:
                    self._go_to(self._zone_index, Phase.SALVAGE, made)
            case Phase.DESCEND, BellEntered():
                self._collect_salvage()

    def _collect_salvage(self) -> None:
        self.score += self.config.mission_points * self.zone.multiplier
        self.oxygen = self.config.oxygen_tank
        self._schedule(0.0, PlayCue(Cue.SALVAGE))
        self._schedule(0.0, LoadBell())
        self._hold_ball()
        if self._zone_index + 1 < len(self.config.zones):
            self._go_to(self._zone_index + 1, Phase.EXPLORE)
            self._announce(f"Salvage collected! Down to {self.zone.name}")
        else:
            self.score += self.config.surfacing_bonus
            self._go_to(0, Phase.EXPLORE)
            self._announce(f"Back to the surface! Bonus {self.config.surfacing_bonus:,}")

    def _go_to(self, zone_index: int, phase: Phase, shots_made: int = 0) -> None:
        self._zone_index = zone_index
        self.phase = phase
        self.shots_made = shots_made
        match phase:
            case Phase.EXPLORE:
                lamp = Lamp.CRATES
            case Phase.START | Phase.DESCEND:
                lamp = Lamp.BELL
            case Phase.SALVAGE:
                lamp = _SHOT_LAMPS[self.zone.shots[shots_made]]
        self._schedule(0.0, SetLamps(frozenset({lamp})))
        self._schedule(0.0, SetCurrent(self.zone.current))

    def _end_ball(self) -> None:
        if not self.ball_save_on:
            if self.ball == self.config.balls:
                self.over = True
                self._schedule(0.0, PlayCue(Cue.GAME_OVER))
                return
            self.ball += 1
            self.oxygen = self.config.oxygen_tank
            self._save_ends = None
            self._schedule(0.0, SetKickback(True))
        self.tilted = False
        self._nudges = []
        self._schedule(0.0, ServeBall())

    def _announce(self, text: str) -> None:
        self._notice = text
        self._notice_ends = self.time + self.config.notice_time

    def _schedule(self, delay: float, command: Command) -> None:
        self._scheduled.append((self.time + delay, command))
