"""Flat-table pinball physics. Units are millimeters, seconds and radians."""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum, auto
from itertools import combinations


def _require_positive(config: object, *names: str) -> None:
    for name in names:
        value = getattr(config, name)
        if value <= 0:
            raise ValueError(f"{type(config).__name__}.{name} must be positive, got {value}")


def _require_bounce(config: object, bounce: float) -> None:
    if not 0 <= bounce <= 1:
        raise ValueError(f"{type(config).__name__}.bounce must be from 0 to 1, got {bounce}")


@dataclass(frozen=True)
class PhysicsConfig:
    step: float
    gravity: float
    """Acceleration down the table slope."""
    height_gravity: float
    """Acceleration for a change in height, on the ramp."""
    ball_radius: float
    ball_bounce: float
    """Bounce of a ball against another ball."""
    rest_speed: float
    """Impacts slower than this do not bounce."""

    def __post_init__(self) -> None:
        _require_positive(
            self, "step", "gravity", "height_gravity", "ball_radius", "rest_speed"
        )
        _require_bounce(self, self.ball_bounce)


@dataclass(frozen=True)
class Wall:
    ax: float
    ay: float
    bx: float
    by: float
    bounce: float

    def __post_init__(self) -> None:
        _require_bounce(self, self.bounce)
        if (self.ax, self.ay) == (self.bx, self.by):
            raise ValueError(f"Wall must have two different ends, got ({self.ax}, {self.ay}) twice")

    def closest_point(self, x: float, y: float) -> tuple[float, float]:
        return _closest_on_segment(self.ax, self.ay, self.bx, self.by, x, y)


@dataclass(frozen=True)
class Arc:
    """A curved wall that goes counterclockwise from `start` for `sweep` radians."""

    x: float
    y: float
    radius: float
    start: float
    sweep: float
    bounce: float

    def __post_init__(self) -> None:
        _require_bounce(self, self.bounce)
        _require_positive(self, "radius", "sweep")

    def point_at(self, angle: float) -> tuple[float, float]:
        return self.x + self.radius * math.cos(angle), self.y + self.radius * math.sin(angle)

    def closest_point(self, x: float, y: float) -> tuple[float, float]:
        angle = math.atan2(y - self.y, x - self.x)
        if (angle - self.start) % math.tau <= self.sweep:
            return self.point_at(angle)
        ends = self.point_at(self.start), self.point_at(self.start + self.sweep)
        return min(ends, key=lambda end: math.dist(end, (x, y)))


@dataclass(frozen=True)
class Tripwire:
    """A line with a direction. A ball crosses it from the right side to the left side of a-b."""

    ax: float
    ay: float
    bx: float
    by: float

    @property
    def normal(self) -> tuple[float, float]:
        length = math.dist((self.ax, self.ay), (self.bx, self.by))
        return (self.ay - self.by) / length, (self.bx - self.ax) / length

    def distance(self, x: float, y: float) -> float:
        """Return the distance from the endless line. It is positive on the left side."""
        nx, ny = self.normal
        return (x - self.ax) * nx + (y - self.ay) * ny

    def spans(self, x: float, y: float) -> bool:
        """Return whether the point is beside the line and not past its ends."""
        dx, dy = self.bx - self.ax, self.by - self.ay
        return 0 <= (x - self.ax) * dx + (y - self.ay) * dy <= dx * dx + dy * dy

    def crossed(self, old: tuple[float, float], new: tuple[float, float]) -> bool:
        return self.distance(*old) <= 0 < self.distance(*new) and self.spans(*new)

    def crossed_either_way(self, old: tuple[float, float], new: tuple[float, float]) -> bool:
        changed = (self.distance(*old) <= 0) != (self.distance(*new) <= 0)
        return changed and self.spans(*new)


@dataclass(frozen=True)
class Bumper:
    x: float
    y: float
    radius: float
    kick: float

    def __post_init__(self) -> None:
        _require_positive(self, "radius", "kick")


@dataclass(frozen=True)
class Slingshot:
    face: Wall
    kick: float

    def __post_init__(self) -> None:
        _require_positive(self, "kick")


@dataclass(frozen=True)
class BellConfig:
    x: float
    y: float
    radius: float
    eject_vx: float
    eject_vy: float

    def __post_init__(self) -> None:
        _require_positive(self, "radius")
        if self.eject_vx == self.eject_vy == 0:
            raise ValueError("BellConfig eject velocity must not be zero")


@dataclass(frozen=True)
class RampPoint:
    x: float
    y: float
    height: float
    width: float

    def __post_init__(self) -> None:
        _require_positive(self, "width")


@dataclass(frozen=True)
class RampConfig:
    path: tuple[RampPoint, ...]
    """Center line. The first piece also blocks balls on the table."""
    bounce: float
    exit_speed: float
    """A stop at the exit slows every ball to this speed."""

    def __post_init__(self) -> None:
        _require_bounce(self, self.bounce)
        _require_positive(self, "exit_speed")
        if len(self.path) < 2:
            raise ValueError(f"RampConfig.path must have 2 or more points, got {len(self.path)}")


@dataclass(frozen=True)
class FlipperConfig:
    pivot_x: float
    pivot_y: float
    length: float
    """Distance from the pivot to the center of the round tip."""
    radius: float
    rest_angle: float
    raised_angle: float
    lift_acceleration: float
    drop_acceleration: float
    bounce: float

    def __post_init__(self) -> None:
        _require_bounce(self, self.bounce)
        _require_positive(self, "length", "radius", "lift_acceleration", "drop_acceleration")
        if self.rest_angle == self.raised_angle:
            raise ValueError(f"Flipper rest and raised angles must differ, got {self.rest_angle}")


@dataclass(frozen=True)
class PlungerConfig:
    left: float
    right: float
    rest_y: float
    travel: float
    pull_speed: float
    stiffness: float
    """Spring acceleration for each millimeter of pull."""

    def __post_init__(self) -> None:
        _require_positive(self, "travel", "pull_speed", "stiffness")
        if self.left >= self.right:
            raise ValueError(f"Plunger left must be less than right, got {self.left}, {self.right}")


@dataclass(frozen=True)
class SpinnerConfig:
    line: Tripwire
    radius: float
    """The edge of the flap is this far from the axle and gets the speed of the ball."""
    friction: float
    """Share of the speed that the spinner loses in a second."""
    lowest_speed: float
    """Turns in a second. At this speed, the spinner ends its turn and stops."""

    def __post_init__(self) -> None:
        _require_positive(self, "radius", "friction", "lowest_speed")


@dataclass(frozen=True)
class KickbackConfig:
    trigger: Tripwire
    speed: float
    """Speed of the ball up the table after the kick."""

    def __post_init__(self) -> None:
        _require_positive(self, "speed")


class Lamp(Enum):
    CRATES = auto()
    BELL = auto()
    ORBIT = auto()
    RAMP = auto()


@dataclass(frozen=True)
class LampConfig:
    x: float
    y: float
    angle: float
    """Direction of the arrow."""


@dataclass(frozen=True)
class CurrentArea:
    left: float
    right: float
    bottom: float
    top: float

    def __post_init__(self) -> None:
        if self.left >= self.right or self.bottom >= self.top:
            raise ValueError(f"CurrentArea must have a positive size, got {self}")

    def contains(self, x: float, y: float) -> bool:
        return self.left < x < self.right and self.bottom < y < self.top


@dataclass(frozen=True)
class TableConfig:
    physics: PhysicsConfig
    walls: tuple[Wall | Arc, ...]
    bumpers: tuple[Bumper, ...]
    slingshots: tuple[Slingshot, ...]
    crates: tuple[Wall, ...]
    pearls: tuple[Wall, ...]
    """Standing targets. When the last one gets its light, all of them go dark again."""
    chest: tuple[Wall, ...]
    spinner: SpinnerConfig
    kickback: KickbackConfig
    bell: BellConfig
    ramp: RampConfig
    orbit: Tripwire
    gate: Tripwire
    lamps: Mapping[Lamp, LampConfig]
    current_area: CurrentArea
    left_flipper: FlipperConfig
    right_flipper: FlipperConfig
    plunger: PlungerConfig
    ball_start: tuple[float, float]
    drain_y: float


@dataclass(frozen=True)
class BallLaunched:
    pass


@dataclass(frozen=True)
class BallDrained:
    pass


@dataclass(frozen=True)
class BumperHit:
    x: float
    y: float


@dataclass(frozen=True)
class SlingshotHit:
    x: float
    y: float


@dataclass(frozen=True)
class CrateHit:
    x: float
    y: float


@dataclass(frozen=True)
class CratesCleared:
    pass


@dataclass(frozen=True)
class PearlHit:
    x: float
    y: float


@dataclass(frozen=True)
class PearlsLit:
    pass


@dataclass(frozen=True)
class ChestHit:
    x: float
    y: float


@dataclass(frozen=True)
class SpinnerTurned:
    pass


@dataclass(frozen=True)
class BallKicked:
    x: float
    y: float


@dataclass(frozen=True)
class OrbitMade:
    pass


@dataclass(frozen=True)
class RampMade:
    pass


@dataclass(frozen=True)
class BellEntered:
    pass


type Event = (
    BallLaunched
    | BallDrained
    | BumperHit
    | SlingshotHit
    | CrateHit
    | CratesCleared
    | PearlHit
    | PearlsLit
    | ChestHit
    | SpinnerTurned
    | BallKicked
    | OrbitMade
    | RampMade
    | BellEntered
)


@dataclass(slots=True)
class Ball:
    x: float
    y: float
    vx: float
    vy: float
    on_ramp: bool = False
    in_lane: bool = False
    """The ball is in the plunger lane, or not yet fully through the gate."""


class Flipper:
    def __init__(self, config: FlipperConfig) -> None:
        self.config = config
        self.angle = config.rest_angle
        self.speed = 0.0
        self.pressed = False

    @property
    def tip(self) -> tuple[float, float]:
        return (
            self.config.pivot_x + self.config.length * math.cos(self.angle),
            self.config.pivot_y + self.config.length * math.sin(self.angle),
        )

    def advance(self, dt: float) -> None:
        config = self.config
        if self.pressed:
            target, acceleration = config.raised_angle, config.lift_acceleration
        else:
            target, acceleration = config.rest_angle, config.drop_acceleration
        if self.angle == target:
            return
        self.speed += math.copysign(acceleration * dt, target - self.angle)
        low, high = sorted((config.rest_angle, config.raised_angle))
        self.angle += self.speed * dt
        if not low < self.angle < high:
            self.angle = min(max(self.angle, low), high)
            self.speed = 0.0


class Plunger:
    def __init__(self, config: PlungerConfig) -> None:
        self.config = config
        self.y = config.rest_y
        self.speed = 0.0
        self.pulled = False

    def advance(self, dt: float) -> None:
        config = self.config
        lowest = config.rest_y - config.travel
        if self.pulled:
            self.speed = -config.pull_speed if self.y > lowest else 0.0
            self.y = max(self.y + self.speed * dt, lowest)
        elif self.y < config.rest_y:
            self.speed += config.stiffness * (config.rest_y - self.y) * dt
            self.y += self.speed * dt
            if self.y >= config.rest_y:
                self.y = config.rest_y
                self.speed = 0.0


class Spinner:
    def __init__(self, config: SpinnerConfig) -> None:
        self.config = config
        self.turn = 0.0
        """Position of the flap, from 0 to 1. The flap hangs down at 0."""
        self.speed = 0.0
        """Turns in a second."""

    def push(self, ball_speed: float) -> None:
        self.speed = max(self.speed, ball_speed / (math.tau * self.config.radius))

    def advance(self, dt: float) -> bool:
        """Return whether the spinner ends a turn in this step."""
        if not self.speed:
            return False
        lowest = self.config.lowest_speed
        self.speed = max(self.speed * (1 - self.config.friction * dt), lowest)
        self.turn += self.speed * dt
        if self.turn < 1:
            return False
        self.turn -= 1
        if self.speed == lowest:
            self.turn = self.speed = 0.0
        return True


class Ramp:
    def __init__(self, config: RampConfig) -> None:
        self.config = config
        left, right = self._side(1), self._side(-1)
        self.sides = left, right
        self.walls = tuple(
            Wall(*a, *b, config.bounce) for side in self.sides for a, b in zip(side, side[1:])
        )
        self.entry = Tripwire(*left[0], *right[0])
        before, end = config.path[-2:]
        speed = config.exit_speed / math.dist((before.x, before.y), (end.x, end.y))
        self.exit_velocity = (end.x - before.x) * speed, (end.y - before.y) * speed
        self.base_walls = tuple(
            Wall(*a, *b, config.bounce)
            for a, b in ((left[0], left[1]), (right[0], right[1]), (left[1], right[1]))
        )

    def _side(self, direction: int) -> list[tuple[float, float]]:
        """Return the left edge for direction 1, or the right edge for direction -1."""
        edge = []
        for point, (nx, ny) in zip(
            self.config.path, corner_normals([(point.x, point.y) for point in self.config.path])
        ):
            offset = direction * point.width / 2
            edge.append((point.x + nx * offset, point.y + ny * offset))
        return edge

    def locate(self, x: float, y: float) -> tuple[int, float]:
        """Return the nearest piece of the path and the fraction along it.

        The fraction is below 0 before the entry and above 1 after the exit.
        """
        path = self.config.path
        nearest = 0, 0.0
        shortest = math.inf
        for index, (a, b) in enumerate(zip(path, path[1:])):
            distance = math.dist((x, y), _closest_on_segment(a.x, a.y, b.x, b.y, x, y))
            if distance < shortest:
                shortest = distance
                nearest = index, _fraction_along(a.x, a.y, b.x, b.y, x, y)
        return nearest

    def height(self, x: float, y: float) -> float:
        index, fraction = self.locate(x, y)
        low, high = self.config.path[index].height, self.config.path[index + 1].height
        return low + (high - low) * min(max(fraction, 0.0), 1.0)

    def slope(self, index: int) -> tuple[float, float]:
        """Return the change in height for each millimeter in x and in y."""
        a, b = self.config.path[index : index + 2]
        dx, dy = b.x - a.x, b.y - a.y
        rise = (b.height - a.height) / (dx * dx + dy * dy)
        return rise * dx, rise * dy


class World:
    def __init__(self, config: TableConfig) -> None:
        self.config = config
        self.balls: list[Ball] = []
        self.held_balls: list[Ball] = []
        self.crates_up = [True] * len(config.crates)
        self.pearls_lit = [False] * len(config.pearls)
        self.kickback_ready = False
        """The kickback works once. Then it is not ready."""
        self.lit_lamps: frozenset[Lamp] = frozenset()
        self.current = 0.0
        """Sideways acceleration in the current area. A positive value pushes to the right."""
        self.left_flipper = Flipper(config.left_flipper)
        self.right_flipper = Flipper(config.right_flipper)
        self.plunger = Plunger(config.plunger)
        self.spinner = Spinner(config.spinner)
        self.ramp = Ramp(config.ramp)
        self._table_walls = config.walls + self.ramp.base_walls

    def add_ball(self) -> None:
        x, y = self.config.ball_start
        self.balls.append(Ball(x, y, 0.0, 0.0, in_lane=True))

    def load_bell(self) -> None:
        """Add a new ball to the bell."""
        self.held_balls.append(Ball(self.config.bell.x, self.config.bell.y, 0.0, 0.0))

    def eject_ball(self) -> None:
        assert self.held_balls, "the bell holds no ball"
        ball, bell = self.held_balls.pop(0), self.config.bell
        # The ball starts on the rim, so the bell does not catch it again.
        rim = bell.radius / math.hypot(bell.eject_vx, bell.eject_vy)
        ball.x, ball.y = bell.x + bell.eject_vx * rim, bell.y + bell.eject_vy * rim
        ball.vx, ball.vy = bell.eject_vx, bell.eject_vy
        self.balls.append(ball)

    def nudge(self, vx: float, vy: float) -> None:
        for ball in self.balls:
            if not ball.on_ramp:
                ball.vx += vx
                ball.vy += vy

    def reset_crates(self) -> None:
        self.crates_up = [True] * len(self.crates_up)

    def step(self) -> list[Event]:
        """Advance one physics step. Drained balls leave the world."""
        physics = self.config.physics
        dt = physics.step
        self.left_flipper.advance(dt)
        self.right_flipper.advance(dt)
        self.plunger.advance(dt)

        events: list[Event] = []
        if self.spinner.advance(dt):
            events.append(SpinnerTurned())
        for ball in self.balls[:]:
            old = ball.x, ball.y
            ball.vy -= physics.gravity * dt
            if not ball.on_ramp and self.config.current_area.contains(ball.x, ball.y):
                ball.vx += self.current * dt
            travel = math.hypot(ball.vx, ball.vy) * dt
            assert travel < physics.ball_radius, f"ball moved {travel} mm in one step"
            ball.x += ball.vx * dt
            ball.y += ball.vy * dt
            if ball.on_ramp:
                self._step_on_ramp(ball, events)
            else:
                self._step_on_table(ball, old, events)
        for first, second in combinations(self.balls, 2):
            if first.on_ramp == second.on_ramp:
                self._collide_balls(first, second)
        return events

    def _step_on_ramp(self, ball: Ball, events: list[Event]) -> None:
        physics = self.config.physics
        for wall in self.ramp.walls:
            self._collide_wall(ball, wall)
        index, fraction = self.ramp.locate(ball.x, ball.y)
        slope_x, slope_y = self.ramp.slope(index)
        ball.vx -= physics.height_gravity * slope_x * physics.step
        ball.vy -= physics.height_gravity * slope_y * physics.step
        if index == 0 and fraction < 0:
            ball.on_ramp = False
        elif index == len(self.config.ramp.path) - 2 and fraction > 1:
            ball.on_ramp = False
            ball.vx, ball.vy = self.ramp.exit_velocity
            events.append(RampMade())

    def _step_on_table(self, ball: Ball, old: tuple[float, float], events: list[Event]) -> None:
        config = self.config
        for wall in self._table_walls:
            self._collide_wall(ball, wall)
        for bumper in config.bumpers:
            normal = _push_out(ball, bumper.x, bumper.y, bumper.radius + config.physics.ball_radius)
            if normal and _kick(ball, *normal, bumper.kick):
                events.append(BumperHit(ball.x, ball.y))
        for slingshot in config.slingshots:
            normal = self._touch(ball, slingshot.face)
            if normal and _kick(ball, *normal, slingshot.kick):
                events.append(SlingshotHit(ball.x, ball.y))
        self._collide_crates(ball, events)
        self._collide_pearls(ball, events)
        for side in config.chest:
            if self._hit_target(ball, side):
                events.append(ChestHit(ball.x, ball.y))
        self._collide_flipper(ball, self.left_flipper)
        self._collide_flipper(ball, self.right_flipper)
        self._collide_plunger(ball)
        self._pass_gate(ball, events)

        new = ball.x, ball.y
        if config.orbit.crossed(old, new):
            events.append(OrbitMade())
        if config.spinner.line.crossed_either_way(old, new):
            self.spinner.push(math.hypot(ball.vx, ball.vy))
        if self.kickback_ready and config.kickback.trigger.crossed(old, new):
            self.kickback_ready = False
            ball.vx, ball.vy = 0.0, config.kickback.speed
            events.append(BallKicked(ball.x, ball.y))
        if self.ramp.entry.crossed(old, new):
            ball.on_ramp = True
        elif math.dist(new, (config.bell.x, config.bell.y)) < config.bell.radius:
            self.balls.remove(ball)
            self.held_balls.append(ball)
            events.append(BellEntered())
        elif ball.y <= config.drain_y:
            self.balls.remove(ball)
            events.append(BallDrained())

    def _collide_balls(self, first: Ball, second: Ball) -> None:
        physics = self.config.physics
        dx, dy = second.x - first.x, second.y - first.y
        distance = math.hypot(dx, dy)
        overlap = 2 * physics.ball_radius - distance
        if overlap <= 0:
            return
        nx, ny = dx / distance, dy / distance
        first.x, first.y = first.x - nx * overlap / 2, first.y - ny * overlap / 2
        second.x, second.y = second.x + nx * overlap / 2, second.y + ny * overlap / 2
        impact = (first.vx - second.vx) * nx + (first.vy - second.vy) * ny
        if impact <= 0:
            return
        if impact > physics.rest_speed:
            impact *= 1 + physics.ball_bounce
        # Both balls have the same mass, so each one takes half of the change.
        first.vx, first.vy = first.vx - nx * impact / 2, first.vy - ny * impact / 2
        second.vx, second.vy = second.vx + nx * impact / 2, second.vy + ny * impact / 2

    def _touch(self, ball: Ball, wall: Wall | Arc) -> tuple[float, float] | None:
        px, py = wall.closest_point(ball.x, ball.y)
        return _push_out(ball, px, py, self.config.physics.ball_radius)

    def _collide_wall(self, ball: Ball, wall: Wall | Arc) -> None:
        normal = self._touch(ball, wall)
        if normal:
            self._bounce(ball, *normal, 0.0, wall.bounce)

    def _collide_crates(self, ball: Ball, events: list[Event]) -> None:
        for index, crate in enumerate(self.config.crates):
            if not self.crates_up[index]:
                continue
            normal = self._touch(ball, crate)
            if normal and self._bounce(ball, *normal, 0.0, crate.bounce):
                self.crates_up[index] = False
                events.append(CrateHit(ball.x, ball.y))
                if not any(self.crates_up):
                    events.append(CratesCleared())

    def _collide_pearls(self, ball: Ball, events: list[Event]) -> None:
        for index, pearl in enumerate(self.config.pearls):
            if not self._hit_target(ball, pearl):
                continue
            if self.pearls_lit[index]:
                # A player cannot aim at one pearl, so this hit lights a dark one.
                index = self.pearls_lit.index(False)
            self.pearls_lit[index] = True
            events.append(PearlHit(ball.x, ball.y))
            if all(self.pearls_lit):
                self.pearls_lit = [False] * len(self.pearls_lit)
                events.append(PearlsLit())

    def _hit_target(self, ball: Ball, target: Wall) -> bool:
        """Bounce the ball and return whether the hit counts. A ball that rolls along does not."""
        normal = self._touch(ball, target)
        if not normal:
            return False
        impact = -(ball.vx * normal[0] + ball.vy * normal[1])
        self._bounce(ball, *normal, 0.0, target.bounce)
        return impact > self.config.physics.rest_speed

    def _collide_flipper(self, ball: Ball, flipper: Flipper) -> None:
        config = flipper.config
        pivot_x, pivot_y = config.pivot_x, config.pivot_y
        px, py = _closest_on_segment(pivot_x, pivot_y, *flipper.tip, ball.x, ball.y)
        normal = _push_out(ball, px, py, self.config.physics.ball_radius + config.radius)
        if normal:
            nx, ny = normal
            surface_speed = flipper.speed * ((px - pivot_x) * ny - (py - pivot_y) * nx)
            self._bounce(ball, nx, ny, surface_speed, config.bounce)

    def _collide_plunger(self, ball: Ball) -> None:
        plunger = self.plunger
        reach = self.config.physics.ball_radius
        over_plunger = plunger.config.left < ball.x < plunger.config.right
        if over_plunger and ball.y < plunger.y + reach:
            ball.y = plunger.y + reach
            self._bounce(ball, 0.0, 1.0, plunger.speed, 0.0)

    def _pass_gate(self, ball: Ball, events: list[Event]) -> None:
        """Let a ball out of the plunger lane, but not back in."""
        gate, radius = self.config.gate, self.config.physics.ball_radius
        closest = _closest_on_segment(gate.ax, gate.ay, gate.bx, gate.by, ball.x, ball.y)
        if not ball.in_lane:
            normal = _push_out(ball, *closest, radius)
            if normal:
                self._bounce(ball, *normal, 0.0, 0.0)
        elif gate.distance(ball.x, ball.y) > 0 and math.dist(closest, (ball.x, ball.y)) >= radius:
            # A ball that is only halfway through must be able to fall back to the plunger.
            ball.in_lane = False
            events.append(BallLaunched())

    def _bounce(
        self, ball: Ball, nx: float, ny: float, surface_speed: float, bounce: float
    ) -> bool:
        """Reflect the ball and return whether it hit the surface.

        `surface_speed` is the speed of the surface along the normal.
        """
        impact = surface_speed - (ball.vx * nx + ball.vy * ny)
        if impact <= 0:
            return False
        if impact > self.config.physics.rest_speed:
            impact *= 1 + bounce
        ball.vx += impact * nx
        ball.vy += impact * ny
        return True


def corner_normals(path: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    """Return the offset to the left of each point that moves the whole path by 1 mm."""
    normals = [Tripwire(*a, *b).normal for a, b in zip(path, path[1:])]
    return [
        ((ax + bx) / (1 + ax * bx + ay * by), (ay + by) / (1 + ax * bx + ay * by))
        for (ax, ay), (bx, by) in zip([normals[0], *normals], [*normals, normals[-1]])
    ]


def _push_out(ball: Ball, px: float, py: float, reach: float) -> tuple[float, float] | None:
    """Move an overlapping ball to the surface.

    Return the surface normal, or None if the ball does not touch the surface.
    """
    nx, ny = ball.x - px, ball.y - py
    if nx * nx + ny * ny >= reach * reach:
        return None
    distance = math.hypot(nx, ny)
    nx, ny = nx / distance, ny / distance
    ball.x, ball.y = px + nx * reach, py + ny * reach
    return nx, ny


def _kick(ball: Ball, nx: float, ny: float, speed: float) -> bool:
    """Send an approaching ball away at `speed`. Return whether it was approaching."""
    approach = ball.vx * nx + ball.vy * ny
    if approach >= 0:
        return False
    ball.vx += (speed - approach) * nx
    ball.vy += (speed - approach) * ny
    return True


def _fraction_along(ax: float, ay: float, bx: float, by: float, x: float, y: float) -> float:
    dx, dy = bx - ax, by - ay
    return ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)


def _closest_on_segment(
    ax: float, ay: float, bx: float, by: float, x: float, y: float
) -> tuple[float, float]:
    along = _fraction_along(ax, ay, bx, by, x, y)
    if along <= 0:
        return ax, ay
    if along >= 1:
        return bx, by
    return ax + along * (bx - ax), ay + along * (by - ay)
