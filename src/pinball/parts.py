"""The solid parts of the table, as sprites."""

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass, replace

import pygame

from pinball.canvas import Canvas, arc_points, gradient, lay_flat, noise, turned
from pinball.mesh import (
    BRASS,
    Color,
    Face,
    Material,
    Point,
    Point3,
    Sprite,
    flat,
    glass,
    glowing,
    lathe,
    matte,
    metal,
    mix,
    prism_sides,
    rail,
    reflect,
    render,
    skin,
    unit,
)
from pinball.physics import (
    BellConfig,
    Bumper,
    Flipper,
    FlipperConfig,
    PlungerConfig,
    Ramp,
    SpinnerConfig,
    TableConfig,
    Wall,
    corner_normals,
)
from pinball.projection import Camera
from pinball.table import (
    CHEST,
    CHEST_ANGLE,
    CHEST_CENTER,
    CHEST_SIZE,
    CLAMS,
    DOCK,
    LANE_X,
    LENGTH,
    ORBIT_ARC,
    ORBIT_RAIL,
    RAILS,
    REEF,
    TOP_ARC,
    WIDTH,
)

type Line = tuple[Point, Point]
type Fixture = Wall | Bumper | FlipperConfig
"""A pearl, a crate, a bumper or a flipper."""

_STEEL = (176, 190, 204)
_HULL = (58, 96, 112)
_RUBBER = (196, 40, 44)
_WOOD = (176, 118, 62)
_CREAM = (246, 236, 212)
_INK = (28, 24, 30)

_HULL_HEIGHT = 30.0
_HULL_WIDTH = 34.0
_APRON_HEIGHT = 26.0
_RAIL_HEIGHT = 15.0
_CLAM_HEIGHT = 19.0
_BLOCK_HEIGHT = 14.0
_CHEST_HEIGHT = 20.0
_LID_HEIGHT = 13.0
_CRATE_HEIGHT = 27.0
_CRATE_DEPTH = 24.0
_FLIPPER_HEIGHT = 17.0
_BALL_PICTURE = 144
_BALL_SIZES = range(20, 42)

FLOODLIGHTS = ((20.0, 1046.0), (WIDTH - 20.0, 1046.0))
FLOODLIGHT_HEIGHT = _HULL_HEIGHT + 8.0


@dataclass(frozen=True)
class Part:
    """A fixed part. A ball behind one of the lines is behind the part."""

    lines: tuple[Line, ...]
    sprite: Sprite
    in_front: tuple[Fixture, ...] = ()
    """Fixtures with their own sprites. Draw them again after the part, far to near."""


def build_fixed_parts(camera: Camera, table: TableConfig, ramp: Ramp) -> list[Part]:
    """Return the fixed parts that can hide a ball, from far to near."""
    orbit = [
        *reversed(ORBIT_RAIL),
        *reversed(
            arc_points(
                (ORBIT_ARC.x, ORBIT_ARC.y), ORBIT_ARC.radius, ORBIT_ARC.start, ORBIT_ARC.sweep
            )[:-1]
        ),
    ]
    gate = (table.gate.ax, table.gate.ay), (table.gate.bx, table.gate.by)
    lane = _rail_part(camera, [(LANE_X, 0.0), (LANE_X, 420.0), (LANE_X, gate[0][1])], _STEEL)
    parts = [
        _rail_part(camera, orbit, BRASS),
        lane,
        _rail_part(camera, RAILS[0], _STEEL, (table.left_flipper,)),
        _rail_part(camera, RAILS[1], _STEEL, (table.right_flipper,)),
        *(_clam_part(camera, clam) for clam in CLAMS),
        *(_bumper_part(camera, bumper) for bumper in table.bumpers),
        _ramp_part(camera, ramp),
        _block_part(camera, DOCK, (96, 88, 92), BRASS, table.crates[::-1]),
    ]
    parts.sort(key=lambda part: _distance(camera, part), reverse=True)
    # These two touch the lane rail on the near side, so they also go above each ball behind it.
    gate_part = _gate_part(camera, gate)
    reef = _block_part(camera, REEF, (176, 84, 96), (255, 170, 150), table.pearls[::-1])
    return [*parts, *(replace(part, lines=part.lines + lane.lines) for part in (gate_part, reef))]


def build_hull(camera: Camera) -> list[Sprite]:
    """Return the frame around the table, and the two lights on it."""
    arc = list(reversed(arc_points((TOP_ARC.x, TOP_ARC.y), TOP_ARC.radius, 0.0, math.pi)))
    inside = [(0.0, 0.0), (0.0, 400.0), *arc, (WIDTH, 400.0), (WIDTH, 0.0)]
    walls = skin(
        [[(x, y, z) for z in (0.0, 10.0, 20.0, _HULL_HEIGHT)] for x, y in inside],
        metal((60, 92, 108)),
    )
    left, right, top = -_HULL_WIDTH, WIDTH + _HULL_WIDTH, LENGTH + _HULL_WIDTH
    plate = Canvas(left, right, -24.0, top)
    plate.polygon(
        [
            (left, -24.0),
            (left, top),
            (right, top),
            (right, -24.0),
            (WIDTH, -24.0),
            *reversed(inside),
            (0.0, -24.0),
        ],
        _HULL,
    )
    plate.polygon([(left, -24.0), (right, -24.0), (right, 0.0), (left, 0.0)], _HULL)
    _weather(plate, 21)
    for y in range(60, int(LENGTH), 168):
        for start, end in ((left, 0.0), (WIDTH, right)):
            plate.stroke([(start, y), (end, y)], 1.4, (16, 30, 38))
            plate.stroke([(start, y - 1.6), (end, y - 1.6)], 0.8, (96, 134, 150))
    border = [
        (left + 1.5, -24.0),
        (left + 1.5, top - 1.5),
        (right - 1.5, top - 1.5),
        (right - 1.5, -24.0),
    ]
    plate.stroke(border, 3.0, (104, 146, 160))
    edge = [(x - 3.0 if x <= 0 else x + 3.0 if x >= WIDTH else x, y) for x, y in inside]
    plate.stroke(edge, 6.5, (104, 66, 24))
    plate.stroke(edge, 5.0, BRASS)
    plate.stroke([(x - 0.8, y + 0.8) for x, y in edge], 1.4, (255, 232, 168))
    for y in range(34, int(LENGTH) + 30, 42):
        for x in (left + 13.0, right - 13.0):
            _rivet(plate, (x, float(y)))
    for x in range(90, int(WIDTH) - 60, 42):
        _rivet(plate, (float(x), top - 11.0))
    lights = [
        render(
            camera,
            lathe(center, [(27, _HULL_HEIGHT), (26, 36), (21, 40), (19, 36)], metal(BRASS)),
            [flat(arc_points(center, 19.0, 0.0, math.tau), 36.0, glowing((255, 246, 214)))],
        )
        for center in FLOODLIGHTS
    ]
    return [render(camera, walls), lay_flat(plate, camera, _HULL_HEIGHT), *lights]


def build_apron(camera: Camera) -> Sprite:
    """Return the plate that covers the drain, with the instruction cards."""
    apron = Canvas(0.0, LANE_X - 2.0, -4.0, 116.0)
    edge = [
        (0.0, 112.0),
        (56.0, 102.0),
        (150.0, 78.0),
        (324.0, 78.0),
        (416.0, 102.0),
        (472.0, 112.0),
    ]
    apron.polygon([(0.0, -4.0), *edge, (472.0, -4.0)], (34, 60, 74))
    _weather(apron, 9)
    apron.stroke(edge, 5.0, (104, 66, 24))
    apron.stroke(edge, 3.4, BRASS)
    for x in (12.0, 460.0):
        for y in (14.0, 52.0, 90.0):
            _rivet(apron, (x, y))
    _card(
        apron, 26.0, "CONTROLS", ("SHIFT KEYS: FLIPPERS", "HOLD SPACE: LAUNCH", "Z  X  UP: NUDGE")
    )
    _card(
        apron,
        280.0,
        "ORDERS",
        ("CRATES LIGHT THE BELL", "BELL STARTS A SALVAGE", "RAMP ADDS OXYGEN"),
    )
    for radius, color in ((27.0, (104, 66, 24)), (25.0, BRASS), (19.0, (20, 36, 48))):
        apron.circle((236.0, 42.0), radius, color)
    for step in range(8):
        angle = math.tau * step / 8
        _rivet(apron, (236.0 + 22 * math.cos(angle), 42.0 + 22 * math.sin(angle)), 2.0)
    apron.stroke([(236.0, 33.0), (236.0, 51.0)], 3.0, _CREAM)
    apron.stroke([(229.0, 47.0), (243.0, 47.0)], 2.6, _CREAM)
    apron.stroke(
        [(226.0, 39.0), (230.0, 32.0), (236.0, 30.0), (242.0, 32.0), (246.0, 39.0)], 3.0, _CREAM
    )
    return lay_flat(apron, camera, _APRON_HEIGHT)


def build_bumper_light(camera: Camera, bumper: Bumper) -> Sprite:
    """Return the bumper at the moment that it kicks."""
    return render(camera, *_bumper_faces(bumper, 1.12, 1.1))


def build_bell(camera: Camera, bell: BellConfig) -> tuple[Sprite, Sprite]:
    """Return the hole, which goes below the ball, and the rim, which goes above it."""
    center = bell.x, bell.y
    hole = Canvas(bell.x - 30, bell.x + 30, bell.y - 30, bell.y + 30)
    for step in range(12):
        shade = step / 12
        hole.circle(
            (bell.x, bell.y - 3 * shade),
            bell.radius + 2 - 1.3 * step,
            (round(70 * (1 - shade)), round(58 * (1 - shade)), round(40 * (1 - shade) + 8)),
        )
    rim = lathe(
        center,
        [
            (bell.radius, 0.5),
            (bell.radius + 1, 4),
            (bell.radius + 5, 5.5),
            (bell.radius + 9, 4),
            (bell.radius + 10, 0),
        ],
        metal(BRASS),
    )
    bolts = [
        face
        for step in range(10)
        for face in lathe(
            (
                center[0] + (bell.radius + 5.5) * math.cos(math.tau * step / 10),
                center[1] + (bell.radius + 5.5) * math.sin(math.tau * step / 10),
            ),
            [(2.4, 5), (2.0, 7.2), (0, 7.8)],
            metal((255, 214, 130)),
            8,
        )
    ]
    return lay_flat(hole, camera, 0.0), render(camera, rim, bolts)


def build_crate(camera: Camera, crate: Wall) -> Sprite:
    low, high = crate.ay, crate.by
    back, front = crate.ax - _CRATE_DEPTH, crate.ax
    boards = 3
    faces = []
    for board in range(boards):
        bottom = _CRATE_HEIGHT * board / boards + 0.8
        top = _CRATE_HEIGHT * (board + 1) / boards - 0.4
        wood = matte(mix(_WOOD, (110, 66, 34), 0.18 * (board % 2)))
        faces += skin(
            [[(back, low, z), (front, low, z), (front, high, z)] for z in (bottom, top)], wood
        )
    outline = [(back, low), (front, low), (front, high), (back, high)]
    lid = Canvas(back, front, low, high)
    for board in range(5):
        y = low + (high - low) * board / 5
        tone = mix((222, 160, 92), _WOOD, (0.1, 0.6, 0.3, 0.75, 0.2)[board])
        lid.polygon([(back, y + 0.5), (front, y + 0.5), (front, y + 7.5), (back, y + 7.5)], tone)
    for start, end in (((back, low), (front, high)), ((back, high), (front, low))):
        lid.stroke([start, end], 4.4, (92, 54, 28))
        lid.stroke([start, end], 3.0, (238, 184, 116))
    for a, b in zip(outline, [*outline[1:], outline[0]]):
        lid.stroke([a, b], 5.0, (92, 54, 28))
        lid.stroke([a, b], 3.4, (238, 184, 116))
    for corner in outline:
        lid.circle(corner, 5.0, (96, 104, 116))
    sides = render(camera, prism_sides(outline, 0.0, _CRATE_HEIGHT, matte((84, 50, 28))), faces)
    return _stack(sides, lay_flat(lid, camera, _CRATE_HEIGHT))


def build_pearl(camera: Camera, pearl: Wall, lit: bool) -> Sprite:
    """Return an open oyster with its pearl."""
    x, y, radius = pearl.ax + 3.0, (pearl.ay + pearl.by) / 2, 8.0
    ribs = 7
    rim, shell = [], []
    for rib in range(ribs):
        ends = [math.pi * (rib + step) / ribs for step in (0, 1)]
        inner = (255, 204, 224) if rib % 2 else (236, 138, 184)
        for layer, size, color in ((rim, 17.0, (150, 58, 112)), (shell, 14.5, inner)):
            edge = [
                (x + size * math.cos(a), y + 9 + 5 * math.sin(a), 11 + size * 1.25 * math.sin(a))
                for a in ends
            ]
            layer.append(Face(((x, y + 9, 11.0), *edge), matte(color)))
    material = glowing((255, 246, 255)) if lit else Material((132, 126, 156), 0.35, 0.0, 1.0)
    angles = [math.pi * step / 10 - math.pi / 2 for step in range(11)]
    ball = lathe(
        (x, y), [(radius * math.cos(a), 18 + radius * math.sin(a)) for a in angles], material, 24
    )
    return render(camera, rim, shell, ball)


class FlipperArt:
    """Sprites of one flipper for all its angles."""

    _STEPS = 36

    def __init__(self, camera: Camera, config: FlipperConfig) -> None:
        self._config = config
        swing = config.raised_angle - config.rest_angle
        self._sprites = [
            render(camera, *_flipper_faces(config, config.rest_angle + swing * step / self._STEPS))
            for step in range(self._STEPS + 1)
        ]

    def sprite(self, flipper: Flipper) -> Sprite:
        config = self._config
        share = (flipper.angle - config.rest_angle) / (config.raised_angle - config.rest_angle)
        return self._sprites[round(share * self._STEPS)]


class ChestArt:
    """Sprites of the treasure chest for all positions of its lid."""

    _STEPS = 18

    def __init__(self, camera: Camera) -> None:
        self._parts = [
            Part(_lines([*CHEST, CHEST[0]]), render(camera, *_chest_faces(step / self._STEPS)))
            for step in range(self._STEPS + 1)
        ]

    def part(self, share: float) -> Part:
        return self._parts[round(share * self._STEPS)]


class SpinnerArt:
    """Sprites of the spinner. Both sides of the flap are the same, so half a turn is enough."""

    _STEPS = 14

    def __init__(self, camera: Camera, config: SpinnerConfig) -> None:
        line = (config.line.ax, config.line.ay), (config.line.bx, config.line.by)
        self._parts = [
            Part((line,), render(camera, *_spinner_faces(line, math.pi * step / self._STEPS)))
            for step in range(self._STEPS)
        ]

    def part(self, turn: float) -> Part:
        return self._parts[int(turn * 2 * self._STEPS) % self._STEPS]


class HarpoonArt:
    """Sprites of the harpoon in the left outlane, from its slot to all the way out."""

    _STEPS = 10

    def __init__(self, camera: Camera, x: float) -> None:
        self._sprites = [
            render(camera, *_harpoon_faces(x, 236.0 + 70.0 * step / self._STEPS))
            for step in range(self._STEPS + 1)
        ]

    def sprite(self, share: float) -> Sprite:
        return self._sprites[round(share * self._STEPS)]


class PlungerArt:
    """Sprites of the plunger for all its positions."""

    _STEP = 2.5

    def __init__(self, camera: Camera, config: PlungerConfig) -> None:
        self._lowest = config.rest_y - config.travel
        steps = math.ceil(config.travel / self._STEP)
        self._sprites = [
            render(camera, *_plunger_faces(config, self._lowest + config.travel * step / steps))
            for step in range(steps + 1)
        ]
        self._scale = steps / config.travel

    def sprite(self, y: float) -> Sprite:
        return self._sprites[round((y - self._lowest) * self._scale)]


@dataclass(frozen=True)
class HoseArt:
    back: Sprite
    """The part of the glass below the ball."""
    front: Sprite


def build_hose(camera: Camera, ramp: Ramp) -> HoseArt:
    """Return the glass tube that carries the ball from the top of the ramp."""
    path = [(p.x, p.y, p.height, p.width) for p in ramp.config.path[1:]]
    for _ in range(2):
        path = _round_corners(path)
    normals = corner_normals([(x, y) for x, y, _, _ in path])
    sides = 20
    shells: tuple[list[Face], list[Face]] = ([], [])
    rings: tuple[list[Face], list[Face]] = ([], [])

    def section(index: int, grow: float, shift: float) -> list[tuple[float, float, float]]:
        x, y, height, width = path[index]
        nx, ny = normals[index]
        half = width / 2 + grow
        return [
            (
                x + nx * half * math.cos(a) + ny * shift,
                y + ny * half * math.cos(a) - nx * shift,
                height + 15 + (15 + grow) * math.sin(a),
            )
            for a in (math.tau * i / sides for i in range(sides + 1))
        ]

    def sort_faces(faces: list[Face], index: int, into: tuple[list[Face], list[Face]]) -> None:
        x, y, height, _ = path[index]
        view = unit((camera.x - x, camera.y - y, camera.z - height))
        for face in faces:
            mx, my, mz = (sum(axis) / len(axis) for axis in zip(*face.points))
            toward = (mx - x) * view[0] + (my - y) * view[1] + (mz - height - 15) * view[2]
            into[toward > 0].append(face)

    tube = glass((150, 226, 246), 0.16)
    for index in range(len(path) - 1):
        sort_faces(skin([section(index, 0, 0), section(index + 1, 0, 0)], tube), index, shells)
    travelled, last = 0.0, len(path) - 1
    for index in range(len(path)):
        if index:
            travelled += math.dist(path[index][:2], path[index - 1][:2])
        if index not in (0, last) and travelled < 58:
            continue
        travelled = 0.0
        wide = 4.0 if index in (0, last) else 2.2
        band = [
            section(index, 0, -wide),
            section(index, 2, -wide),
            section(index, 2, wide),
            section(index, 0, wide),
        ]
        sort_faces(skin(band, metal(BRASS)), index, rings)
    return HoseArt(render(camera, shells[0], rings[0]), render(camera, shells[1], rings[1]))


class BallArt:
    """Sprites of the chrome ball for all its sizes on the screen."""

    def __init__(self, camera: Camera) -> None:
        picture = _ball_picture(camera.config.tilt)
        self._sprites = {
            size: pygame.transform.smoothscale(picture, (size, size)) for size in _BALL_SIZES
        }
        shade = pygame.Surface((96, 96), pygame.SRCALPHA)
        for ring in range(48, 0, -1):
            pygame.draw.circle(
                shade, (0, 0, 0, round(190 * (1 - ring / 48) ** 0.8)), (48, 48), ring
            )
        self._shadows = {
            size: pygame.transform.smoothscale(shade, (round(size * 1.7), round(size * 1.35)))
            for size in _BALL_SIZES
        }

    def draw(self, target: pygame.Surface, center: Point, diameter: float) -> None:
        self._blit(target, self._sprites[round(diameter)], center)

    def draw_shadow(self, target: pygame.Surface, center: Point, diameter: float) -> None:
        self._blit(target, self._shadows[round(diameter)], center)

    @staticmethod
    def _blit(target: pygame.Surface, image: pygame.Surface, center: Point) -> None:
        position = round(center[0] - image.width / 2), round(center[1] - image.height / 2)
        target.blit(image, position, special_flags=pygame.BLEND_PREMULTIPLIED)


def shadow_outlines(table: TableConfig, ramp: Ramp) -> list[tuple[Sequence[Point], float, float]]:
    """Return (outline, low, high) for each part that throws a shadow on the floor."""
    shadows = [(clam, 0.0, _CLAM_HEIGHT) for clam in CLAMS]
    shadows += [(block, 0.0, _BLOCK_HEIGHT) for block in (DOCK, REEF)]
    shadows.append((CHEST, 0.0, _CHEST_HEIGHT + _LID_HEIGHT))
    for bumper in table.bumpers:
        shadows.append((arc_points((bumper.x, bumper.y), 29.0, 0.0, math.tau), 0.0, 30.0))
    orbit = arc_points(
        (ORBIT_ARC.x, ORBIT_ARC.y), ORBIT_ARC.radius, ORBIT_ARC.start, ORBIT_ARC.sweep
    )
    lane = (LANE_X, 0.0), (LANE_X, table.gate.ay)
    for path in (*RAILS, ORBIT_RAIL, orbit, lane):
        for a, b in zip(path, path[1:]):
            shadows.append(((a, b, (b[0] + 1.5, b[1]), (a[0] + 1.5, a[1])), 0.0, _RAIL_HEIGHT))
    left, right = ramp.sides
    for index, (a, b) in enumerate(zip(ramp.config.path, ramp.config.path[1:])):
        quad = left[index], left[index + 1], right[index + 1], right[index]
        low = 0.0 if index == 0 else min(a.height, b.height)
        shadows.append((quad, low, max(a.height, b.height) + 6))
    arc = arc_points((TOP_ARC.x, TOP_ARC.y), TOP_ARC.radius, 0.0, math.pi)
    frame = [
        (WIDTH, 0.0),
        *arc,
        (0.0, 0.0),
        (-60.0, 0.0),
        (-60.0, LENGTH + 60),
        (WIDTH + 60, LENGTH + 60),
        (WIDTH + 60, 0.0),
    ]
    shadows.append((frame, 0.0, _HULL_HEIGHT))
    shadows.append((((0, 0), (0, 100), (150, 82), (324, 82), (472, 100), (472, 0)), 20.0, 26.0))
    return shadows


def _rail_part(
    camera: Camera, path: Sequence[Point], color: Color, in_front: tuple[Fixture, ...] = ()
) -> Part:
    posts = [
        face
        for end in (path[0], path[-1])
        for face in lathe(
            end, [(3.6, 0), (3.6, 14), (4.4, 15), (4.0, 18), (0, 19.5)], metal(color), 16
        )
    ]
    faces = rail(path, corner_normals(path), _RAIL_HEIGHT, 2.3, color)
    return Part(_lines(path), render(camera, [*faces, *posts]), in_front)


def _gate_part(camera: Camera, gate: Line) -> Part:
    flap = rail(gate, corner_normals(gate), 20.0, 1.6, (120, 230, 120))
    post = lathe(gate[0], [(4.5, 0), (4.5, 22), (3, 25), (0, 26)], metal(BRASS), 16)
    return Part((gate,), render(camera, [*flap, *post]))


def _clam_part(camera: Camera, clam: Sequence[Point]) -> Part:
    """Return a giant clam. Its hinge is at the middle corner and its lip is the slingshot."""
    top, hinge, bottom = clam
    sides = prism_sides(clam, 0.0, _CLAM_HEIGHT, matte((120, 44, 92)))
    band = _inflate(clam, 1.2)
    rubber = prism_sides(band, 7.0, 12.0, matte((240, 236, 226)))
    xs, ys = zip(*clam)
    shell = Canvas(min(xs) - 8, max(xs) + 8, min(ys) - 8, max(ys) + 8)
    shell.stroke([*clam, clam[0]], 7.0, (70, 18, 58))
    shell.polygon(clam, (70, 18, 58))
    ribs = 7
    for rib in range(ribs):
        ends = [_mix_point(top, bottom, (rib + share) / ribs) for share in (0.04, 0.5, 0.96)]
        out = _mix_point(hinge, ends[1], 1.06)
        for share, color in (
            (1.0, (196, 82, 150)),
            (0.82, (236, 128, 184)),
            (0.6, (255, 178, 214)),
        ):
            shell.polygon(
                [hinge, *(_mix_point(hinge, end, share) for end in (ends[0], out, ends[2]))], color
            )
        shell.stroke([hinge, ends[0]], 1.2, (112, 34, 88))
    posts = []
    for corner in clam:
        shell.circle(corner, 5.0, (70, 18, 58))
        posts += lathe(corner, [(3.8, _CLAM_HEIGHT), (3.4, 22), (0, 24)], metal(BRASS), 12)
    body = _stack(render(camera, sides, rubber), lay_flat(shell, camera, _CLAM_HEIGHT))
    return Part(_lines([*clam, top]), _stack(body, render(camera, posts)))


def _bumper_part(camera: Camera, bumper: Bumper) -> Part:
    line = (bumper.x - bumper.radius, bumper.y), (bumper.x + bumper.radius, bumper.y)
    return Part((line,), render(camera, *_bumper_faces(bumper, 1.0, 0.12)), (bumper,))


def _bumper_faces(bumper: Bumper, puff: float, glow: float) -> list[list[Face]]:
    """Return a jellyfish: a brass foot, glowing arms, a frill and a round cap."""
    center = bumper.x, bumper.y
    foot = lathe(center, [(bumper.radius, 0), (bumper.radius, 4), (19, 6)], metal(BRASS))
    body = lathe(center, [(17, 5), (14, 12), (17, 20)], glowing((150, 90, 230)))
    wave = [math.tau * i / 72 for i in range(73)]
    frill = skin(
        [
            [
                (center[0] + r * math.cos(a), center[1] + r * math.sin(a), z)
                for r, z in ((20, 20), ((29 + 2.4 * math.cos(12 * a)) * puff, 15), (28 * puff, 20))
            ]
            for a in wave
        ],
        glowing((236, 150, 255)),
    )
    cap = []
    rings, slices = 14, 64
    for piece in range(slices):
        ends = [math.tau * (piece + share) / slices for share in (0, 1)]
        stripe = piece % 8 < 2
        for ring in range(rings):
            # The cap is a quarter of an ellipse, from the edge to the middle.
            low, high = (math.pi / 2 * (ring + share) / rings for share in (0, 1))
            rise = ring / rings
            color = mix((255, 120, 226), (112, 50, 196), min(rise * 1.5, 1.0))
            if stripe and ring < rings - 3:
                color = mix(color, (255, 214, 255), 0.55)
            points = [
                (
                    center[0] + 28 * puff * math.cos(t) * math.cos(a),
                    center[1] + 28 * puff * math.cos(t) * math.sin(a),
                    19 + 21 * math.sin(t),
                )
                for t, a in ((low, ends[0]), (low, ends[1]), (high, ends[1]), (high, ends[0]))
            ]
            cap.append(Face(tuple(points), Material(color, 0.3, glow, 1.0)))
    return [foot, body, frill, cap]


def _ramp_part(camera: Camera, ramp: Ramp) -> Part:
    """Return the steel plate that leads up to the hose."""
    (left_low, left_high), (right_low, right_high) = (side[:2] for side in ramp.sides)
    low, high = (point.height for point in ramp.config.path[:2])
    steps = 8
    plate = []
    for step in range(steps):
        rows = []
        for share in (step / steps, (step + 1) / steps):
            z = low + (high - low) * share + 0.5
            rows.append(
                [
                    (*_mix_point(a, b, share), z)
                    for a, b in ((left_low, left_high), (right_low, right_high))
                ]
            )
        plate += skin(rows, metal((150, 170, 184) if step % 2 else (196, 212, 222)))
    arrows = []
    for step in range(3):
        share = 0.16 + 0.27 * step
        points = []
        for along, across in (
            (0.2, 0.5),
            (0.0, 0.26),
            (0.08, 0.26),
            (0.28, 0.5),
            (0.08, 0.74),
            (0.0, 0.74),
        ):
            at = share + along
            spot = _mix_point(
                _mix_point(left_low, left_high, at), _mix_point(right_low, right_high, at), across
            )
            points.append((*spot, low + (high - low) * at + 1.0))
        half = len(points) // 2
        arrows.append(Face((points[0], points[1], points[2], points[3]), glowing((70, 220, 110))))
        arrows.append(
            Face(
                (points[0], points[3], points[half + 1], points[half + 2]), glowing((70, 220, 110))
            )
        )
    sides = []
    for a, b in ((left_low, left_high), (right_low, right_high)):
        sides += skin(
            [[(*a, 0.0), (*a, low + 12)], [(*b, 0.0), (*b, high + 12)]], metal((110, 130, 146))
        )
        sides += skin(
            [
                [(x - 2, y, z), (x - 1, y, z + 2), (x + 1, y, z + 2), (x + 2, y, z)]
                for (x, y), z in ((a, low + 12), (b, high + 12))
            ],
            metal(BRASS),
        )
    lines = (left_low, left_high), (right_low, right_high), (left_high, right_high)
    return Part(lines, render(camera, sides, plate, arrows))


def _block_part(
    camera: Camera,
    outline: Sequence[Point],
    color: Color,
    trim: Color,
    targets: tuple[Wall, ...],
) -> Part:
    """Return the low block behind a row of targets."""
    sides = prism_sides(outline, 0.0, _BLOCK_HEIGHT, matte(mix(color, (0, 0, 0), 0.15)))
    xs, ys = zip(*outline)
    deck = Canvas(min(xs), max(xs), min(ys), max(ys))
    deck.polygon(outline, color)
    _weather(deck, 4)
    deck.stroke(outline, 4.0, trim)
    block = _stack(render(camera, sides), lay_flat(deck, camera, _BLOCK_HEIGHT))
    return Part(_lines(outline), block, targets)


def _chest_faces(share: float) -> list[list[Face]]:
    """Return a wooden chest with gold in it. The share tells how far the lid is open."""
    half_width, half_depth = CHEST_SIZE[0] / 2, CHEST_SIZE[1] / 2
    wood, dark_wood = matte((170, 92, 44)), matte((132, 68, 34))

    def place(*points: Point3) -> list[Point3]:
        flat_points = turned([(x, y) for x, y, _ in points], CHEST_CENTER, CHEST_ANGLE)
        return [(x, y, z) for (x, y), (_, _, z) in zip(flat_points, points)]

    def wall(start: Point, end: Point) -> list[Face]:
        faces = []
        for board in range(3):
            low, high = (_CHEST_HEIGHT * (board + step) / 3 for step in (0.04, 1))
            rows = [place((*start, z), (*end, z)) for z in (low, high)]
            faces += skin(rows, dark_wood if board % 2 else wood)
        return faces

    left, right, front, back = -half_width, half_width, -half_depth, half_depth
    body = [
        *wall((left, back), (right, back)),
        *wall((left, front), (left, back)),
        *wall((right, front), (right, back)),
    ]
    face = wall((left, front), (right, front))

    def strap(x: float) -> Face:
        y = front - 0.5
        corners = (
            (x - 2.4, y, 0.0),
            (x + 2.4, y, 0.0),
            (x + 2.4, y, _CHEST_HEIGHT),
            (x - 2.4, y, _CHEST_HEIGHT),
        )
        return Face(tuple(place(*corners)), metal(BRASS))

    strap_places = left + 3, left + 15, right - 15, right - 3
    straps = [strap(x) for x in strap_places]

    rng = random.Random(3)
    bed = place(
        *((x, y, 15.0) for x, y in ((left, front), (right, front), (right, back), (left, back)))
    )
    gold = [Face(tuple(bed), matte((150, 96, 20)))]
    for _ in range(60):
        x, y = rng.uniform(left + 4, right - 4), rng.uniform(front + 3, back - 3)
        rise = 15.5 + 5.5 * (1 - (x / right) ** 2) * (1 - (y / back) ** 2)
        coin = place(
            *((x + px, y + py, rise) for px, py in arc_points((0.0, 0.0), 3.4, 0.0, math.tau))
        )
        gold.append(Face(tuple(coin), Material((255, rng.randint(180, 220), 60), 0.35, 0.35, 1.0)))

    swing = math.radians(112) * share
    cos, sin = math.cos(swing), math.sin(swing)

    def lid_section(x: float, grow: float) -> list[Point3]:
        """Return the curve of the lid from the front to the hinge, after the swing."""
        points = []
        for step in range(13):
            angle = math.pi * step / 12
            y = -(half_depth + grow) * math.cos(angle) - back
            z = (_LID_HEIGHT + grow) * math.sin(angle)
            points.append((x, back + y * cos + z * sin, _CHEST_HEIGHT - y * sin + z * cos))
        return place(*points)

    lid = []
    for board in range(6):
        ends = [left + CHEST_SIZE[0] * (board + step) / 6 for step in (0, 1)]
        lid += skin([lid_section(x, 0.0) for x in ends], dark_wood if board % 2 else wood)
    lid += [Face(tuple(lid_section(x, 0.0)), dark_wood) for x in (left, right)]
    for x in strap_places:
        lid += skin([lid_section(x - 2.4, 0.7), lid_section(x + 2.4, 0.7)], metal(BRASS))
    if swing > math.pi / 2:
        return [lid, body, gold, face, straps]
    return [body, gold, face, straps, lid]


def _flipper_faces(config: FlipperConfig, angle: float) -> list[list[Face]]:
    pivot = config.pivot_x, config.pivot_y
    tip = pivot[0] + config.length * math.cos(angle), pivot[1] + config.length * math.sin(angle)

    def outline(radius: float) -> list[Point]:
        quarter = math.pi / 2
        return [
            *arc_points(tip, radius, angle - quarter, math.pi),
            *arc_points(pivot, radius + 1.5, angle + quarter, math.pi),
        ]

    rubber = prism_sides(outline(config.radius), 2.0, _FLIPPER_HEIGHT - 2, matte(_RUBBER))
    lip = [flat(outline(config.radius), _FLIPPER_HEIGHT - 2, matte((232, 74, 70)))]
    body = prism_sides(outline(config.radius - 2), 0.0, _FLIPPER_HEIGHT, matte(_CREAM))
    top = [flat(outline(config.radius - 2), _FLIPPER_HEIGHT, matte(_CREAM))]
    stripe_start, stripe_end = _mix_point(pivot, tip, 0.3), _mix_point(pivot, tip, 0.92)
    nx, ny = -math.sin(angle) * 1.5, math.cos(angle) * 1.5
    stripe = [
        flat(
            [
                (stripe_start[0] + nx, stripe_start[1] + ny),
                (stripe_end[0] + nx, stripe_end[1] + ny),
                (stripe_end[0] - nx, stripe_end[1] - ny),
                (stripe_start[0] - nx, stripe_start[1] - ny),
            ],
            _FLIPPER_HEIGHT + 0.2,
            matte((214, 60, 58)),
        )
    ]
    hub = lathe(pivot, [(6.2, _FLIPPER_HEIGHT), (5.6, 20), (3, 21.5), (0, 22)], metal(BRASS), 20)
    return [body, rubber, lip, top, stripe, hub]


def _spinner_faces(line: Line, angle: float) -> list[list[Face]]:
    (left, y), (right, _) = line
    axle, reach, stripes = 21.0, 17.0, 7
    posts = [
        face
        for x in (left + 2, right)
        for face in lathe(
            (x, y), [(3.4, 0), (3.4, 23), (4.4, 24), (3, 28), (0, 29)], metal(BRASS), 14
        )
    ]
    rise, shift = reach * math.cos(angle), reach * math.sin(angle)
    start, width = left + 9, (right - left - 18) / stripes
    flap = []
    for stripe in range(stripes):
        ends = start + width * stripe, start + width * (stripe + 1)
        rows = [[(x, y + shift * side, axle + rise * side) for x in ends] for side in (-1, 1)]
        flap += skin(rows, Material((176, 44, 48) if stripe % 2 else (255, 196, 84), 0.3, 0.2, 1.0))
    rod = skin([[(x, y, axle - 1.6), (x, y, axle + 1.6)] for x in (left, right)], metal(_STEEL))
    return [posts, flap, rod]


def _harpoon_faces(x: float, tip: float) -> list[list[Face]]:
    height = 5.0
    shaft = _tube(x, height, 2.4, tip - 78, tip - 14, metal(_STEEL), 10)
    rings = [
        face
        for at in (66, 40)
        for face in _tube(x, height, 3.6, tip - at, tip - at + 5, metal(BRASS), 12)
    ]
    head = [
        flat([(x, tip), (x + side * 7.5, tip - 20), (x, tip - 13)], height + 2, metal(color))
        for side, color in ((-1, (236, 242, 248)), (1, (150, 164, 178)))
    ]
    return [shaft, rings, head]


def _tube(
    x: float, height: float, radius: float, start: float, end: float, material: Material, sides: int
) -> list[Face]:
    """Return a tube that lies along the table."""
    angles = [math.tau * i / sides for i in range(sides + 1)]
    return skin(
        [
            [(x + radius * math.cos(a), y, height + radius * math.sin(a)) for a in angles]
            for y in (start, end)
        ],
        material,
    )


def _plunger_faces(config: PlungerConfig, y: float) -> list[list[Face]]:
    middle, height = (config.left + config.right) / 2, 13.5
    rod = _tube(middle, height, 3.4, 0.0, y - 8, metal(_STEEL), 10)
    coils, count = [], 9
    for coil in range(count):
        at = (y - 10) * (coil + 0.5) / count
        coils += _tube(middle, height, 10.0, at - 1.3, at + 1.3, metal((210, 216, 226)), 16)
    head = [
        *_tube(middle, height, 12.5, y - 9, y - 1, metal((226, 70, 60)), 20),
        *_tube(middle, height, 10.5, y - 1, y, metal(_CREAM), 20),
    ]
    return [[*rod, *coils], head]


def _ball_picture(tilt: float) -> pygame.Surface:
    """Return a chrome ball that mirrors the room above and the floor below."""
    size, radius = _BALL_PICTURE, _BALL_PICTURE / 2 - 1
    picture = pygame.Surface((size, size), pygame.SRCALPHA)
    view = 0.0, -math.cos(tilt), math.sin(tilt)
    up = 0.0, math.sin(tilt), math.cos(tilt)
    for row in range(size):
        for column in range(size):
            sx, sy = (column + 0.5 - size / 2) / radius, (size / 2 - row - 0.5) / radius
            reach = sx * sx + sy * sy
            if reach >= 1:
                continue
            depth = math.sqrt(1 - reach)
            normal = sx, sy * up[1] + depth * view[1], sy * up[2] + depth * view[2]
            color = _ball_mirror(reflect(normal, view), normal[2])
            rim = 1 - 0.5 * (1 - depth) ** 4
            picture.set_at((column, row), tuple(round(min(c * rim, 255)) for c in color))
    return picture


def _ball_mirror(direction: Point3, normal_z: float) -> tuple[float, ...]:
    """Return the color that the ball shows for this direction."""
    x, y, z = direction
    if z < 0:
        light = 0.25 + 0.75 * max(normal_z + 0.55, 0.0)
        return 60 * light, 128 * light, 146 * light
    sky = min(z * 1.25, 1.0)
    horizon = min(z / 0.16, 1.0)
    lamps = sum(
        math.exp((x * lx + y * ly + z * lz - 1) * 60)
        for lx, ly, lz in (unit((-0.55, 0.45, 0.8)), unit((0.6, 0.3, 0.8)))
    )
    low, high = (92, 116, 136), (226, 238, 248)
    return tuple(
        (a + (b - a) * sky) * (0.35 + 0.65 * horizon) + 190 * lamps for a, b in zip(low, high)
    )


def _card(canvas: Canvas, left: float, title: str, lines: tuple[str, ...]) -> None:
    right, low, high = left + 166.0, 2.0, 68.0
    for grow, color in ((2.0, (16, 26, 34)), (0.0, _CREAM)):
        canvas.polygon(
            [
                (left - grow, low - grow),
                (left - grow, high + grow),
                (right + grow, high + grow),
                (right + grow, low - grow),
            ],
            color,
        )
    canvas.polygon(
        [(left, high - 16), (left, high), (right, high), (right, high - 16)], (176, 44, 46)
    )
    middle = (left + right) / 2
    canvas.text(title, (middle, high - 8.5), 9.0, _CREAM, 0.0)
    for row, line in enumerate(lines):
        canvas.text(line, (middle, high - 25 - 15 * row), 8.6, _INK, 0.0)


def _rivet(canvas: Canvas, center: Point, radius: float = 3.2) -> None:
    x, y = center
    canvas.circle((x + 0.6, y - 0.8), radius + 0.8, (14, 24, 30))
    canvas.circle(center, radius, (112, 140, 152))
    canvas.circle((x - 0.25 * radius, y + 0.3 * radius), radius * 0.5, (206, 226, 232))


def _weather(canvas: Canvas, seed: int) -> None:
    """Give a flat plate uneven paint and light that falls from the far end."""
    size, rng = canvas.image.get_size(), random.Random(seed)
    cells = max(size[0] // 90, 2), max(size[1] // 90, 2)
    for layer in (
        noise(size, cells, rng, 150),
        noise(size, (cells[0] * 9, cells[1] * 9), rng, 205),
        gradient(size, ((255, 255, 255), (225, 225, 225), (190, 190, 190))),
    ):
        canvas.image.blit(layer, (0, 0), special_flags=pygame.BLEND_RGB_MULT)


def _stack(below: Sprite, above: Sprite) -> Sprite:
    """Return one sprite that shows both sprites."""
    area = pygame.Rect(below.position, below.image.get_size()).union(
        (above.position, above.image.get_size())
    )
    image = pygame.Surface(area.size, pygame.SRCALPHA)
    for sprite in (below, above):
        x, y = sprite.position
        image.blit(sprite.image, (x - area.x, y - area.y), special_flags=pygame.BLEND_PREMULTIPLIED)
    return Sprite(image, area.topleft)


def _lines(path: Sequence[Point]) -> tuple[Line, ...]:
    return tuple(zip(path, path[1:]))


def _distance(camera: Camera, part: Part) -> float:
    points = [point for line in part.lines for point in line]
    return sum(math.dist(point, (camera.x, camera.y)) for point in points) / len(points)


def _round_corners(path: list[tuple[float, ...]]) -> list[tuple[float, ...]]:
    """Cut each corner. The ends stay where they are."""
    result = [path[0]]
    for a, b in zip(path, path[1:]):
        result.append(tuple(p * 0.75 + q * 0.25 for p, q in zip(a, b)))
        result.append(tuple(p * 0.25 + q * 0.75 for p, q in zip(a, b)))
    return [*result, path[-1]]


def _inflate(outline: Sequence[Point], distance: float) -> list[Point]:
    cx, cy = (sum(axis) / len(outline) for axis in zip(*outline))
    return [
        (
            x + (x - cx) / math.dist((x, y), (cx, cy)) * distance * 1.6,
            y + (y - cy) / math.dist((x, y), (cx, cy)) * distance * 1.6,
        )
        for x, y in outline
    ]


def _mix_point(a: Point, b: Point, share: float) -> Point:
    return a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share
