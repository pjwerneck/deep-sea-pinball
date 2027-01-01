"""The painted floor of the table."""

import math
import random
from dataclasses import dataclass

import pygame

from pinball.canvas import (
    PIXELS_PER_MM,
    Canvas,
    blur,
    gradient,
    noise,
    turned,
)
from pinball.mesh import BRASS, Color, Point, mix
from pinball.physics import Lamp, LampConfig, TableConfig
from pinball.table import (
    CHEST_ANGLE,
    CHEST_CENTER,
    LANE_X,
    LENGTH,
    ORBIT_ARC,
    TOP_ARC,
    WIDTH,
)

LAMP_COLORS = {
    Lamp.CRATES: (255, 150, 50),
    Lamp.BELL: (255, 215, 70),
    Lamp.ORBIT: (70, 205, 255),
    Lamp.RAMP: (90, 255, 130),
}
_LAMP_LABELS = {
    Lamp.CRATES: "CRATES",
    Lamp.BELL: "BELL",
    Lamp.ORBIT: "LEFT LANE",
    Lamp.RAMP: "RAMP",
}
BALL_SAVE_LAMP = (237.0, 178.0)
KICKBACK_LAMP = (21.0, 268.0)
CHEST_LAMPS = tuple(
    turned([(-25.0 + 10.0 * number, -32.0)], CHEST_CENTER, CHEST_ANGLE)[0] for number in range(6)
)
"""One lamp for each hit that the chest needs."""
ZONE_LAMPS = ((168.0, 342.0), (237.0, 326.0), (306.0, 342.0))
ZONE_COLORS = ((90, 235, 220), (110, 150, 255), (215, 110, 255))
_ZONE_LAMP_RADIUS = 19.0
_RING_CENTER = (237.0, 420.0)
_KRAKEN = (237.0, 430.0)

_ARROW = (
    (30.0, 0.0),
    (0.0, 20.0),
    (0.0, 9.0),
    (-26.0, 9.0),
    (-26.0, -9.0),
    (0.0, -9.0),
    (0.0, -20.0),
)
"""An arrow that points along x."""
_DARK = (5, 10, 18)
_CREAM = (244, 232, 200)


@dataclass(frozen=True)
class Palette:
    water: tuple[Color, ...]
    """Colors of the floor, from the far end to the near end."""
    ripples: float
    """Strength of the light on the floor."""
    skin: Color
    skin_light: Color
    skin_dark: Color
    sucker: Color
    plant: Color
    plant_light: Color
    sand: Color
    line: Color


PALETTES = {
    "Sunlight": Palette(
        water=((92, 214, 214), (30, 150, 176), (12, 100, 138), (8, 66, 102), (10, 46, 76)),
        ripples=0.55,
        skin=(214, 76, 62),
        skin_light=(255, 146, 104),
        skin_dark=(98, 22, 44),
        sucker=(255, 214, 178),
        plant=(16, 110, 92),
        plant_light=(70, 190, 120),
        sand=(206, 168, 108),
        line=(190, 244, 240),
    ),
    "Twilight": Palette(
        water=((58, 112, 206), (30, 70, 164), (20, 44, 122), (16, 28, 88), (14, 18, 60)),
        ripples=0.2,
        skin=(134, 66, 190),
        skin_light=(206, 130, 250),
        skin_dark=(44, 16, 84),
        sucker=(246, 196, 255),
        plant=(22, 56, 120),
        plant_light=(70, 120, 210),
        sand=(112, 104, 158),
        line=(160, 190, 255),
    ),
    # Darkness covers this floor, so its own colors are bright.
    "Midnight": Palette(
        water=((66, 96, 176), (52, 78, 158), (44, 62, 140), (40, 50, 122), (38, 42, 104)),
        ripples=0.16,
        skin=(30, 168, 168),
        skin_light=(150, 255, 226),
        skin_dark=(10, 46, 74),
        sucker=(214, 255, 242),
        plant=(104, 54, 170),
        plant_light=(230, 120, 255),
        sand=(150, 136, 204),
        line=(150, 240, 255),
    ),
}


class PlayfieldPainter:
    def __init__(self, table: TableConfig) -> None:
        self._table = table
        rng = random.Random(7)
        size = Canvas(0.0, WIDTH, 0.0, LENGTH).image.get_size()
        self._clouds = noise(size, (6, 11), rng, 150)
        self._clouds.blit(noise(size, (60, 120), rng, 205), (0, 0), None, pygame.BLEND_RGB_MULT)
        self._ripples = _ripples(size)

    def paint(self, palette: Palette) -> Canvas:
        canvas = Canvas(0.0, WIDTH, 0.0, LENGTH)
        canvas.image.blit(gradient(canvas.image.get_size(), palette.water), (0, 0))
        canvas.image.blit(self._clouds, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        self._paint_ripples(canvas, palette)
        _paint_sunbeams(canvas, palette)
        _paint_ring(canvas, palette)
        _paint_seabed(canvas, palette)
        _paint_plants(canvas, palette)
        _paint_bumper_stars(canvas, palette, self._table)
        _paint_kraken(canvas, palette)
        _paint_lanes(canvas, palette)
        for lamp, config in self._table.lamps.items():
            _paint_lamp_label(canvas, config, _LAMP_LABELS[lamp])
            paint_arrow(canvas, config, _dim(LAMP_COLORS[lamp], 0.3))
        for number, color in enumerate(ZONE_COLORS):
            paint_zone_lamp(canvas, number, _dim(color, 0.3))
        paint_ball_save_lamp(canvas, (84, 30, 20))
        _paint_harpoon_slot(canvas)
        paint_kickback_lamp(canvas, (44, 70, 22))
        for number in range(len(CHEST_LAMPS)):
            paint_chest_lamp(canvas, number, (92, 66, 20))
        _paint_label(canvas, "PEARLS", (436.0, 450.0), math.pi / 2)
        return canvas

    def _paint_ripples(self, canvas: Canvas, palette: Palette) -> None:
        light = self._ripples.copy()
        shade = round(255 * palette.ripples)
        light.fill((shade, shade, shade), special_flags=pygame.BLEND_RGB_MULT)
        canvas.image.blit(light, (0, 0), special_flags=pygame.BLEND_RGB_ADD)


def paint_arrow(canvas: Canvas, lamp: LampConfig, color: Color) -> None:
    center = lamp.x, lamp.y
    outline = turned(_ARROW, center, lamp.angle)
    closed = [*outline, outline[0]]
    canvas.stroke(closed, 8.0, _DARK)
    canvas.stroke(closed, 4.5, _CREAM)
    canvas.polygon(outline, color)
    inner = turned([(x * 0.62 + 1.0, y * 0.55) for x, y in _ARROW], center, lamp.angle)
    canvas.polygon(inner, mix(color, (255, 255, 255), 0.35))


def paint_zone_lamp(canvas: Canvas, number: int, color: Color) -> None:
    center = ZONE_LAMPS[number]
    _paint_round_lamp(canvas, center, _ZONE_LAMP_RADIUS, color)
    canvas.text(f"{number + 1}X", center, 13.0, _DARK, 0.0)


def paint_ball_save_lamp(canvas: Canvas, color: Color) -> None:
    _paint_round_lamp(canvas, BALL_SAVE_LAMP, 22.0, color)
    x, y = BALL_SAVE_LAMP
    canvas.text("BALL", (x, y + 6.0), 8.0, _DARK, 0.0)
    canvas.text("SAVE", (x, y - 6.0), 8.0, _DARK, 0.0)


def paint_kickback_lamp(canvas: Canvas, color: Color) -> None:
    _paint_round_lamp(canvas, KICKBACK_LAMP, 12.5, color)
    canvas.text("KICK", KICKBACK_LAMP, 7.0, _DARK, 0.0)


def paint_chest_lamp(canvas: Canvas, number: int, color: Color) -> None:
    for radius, shade in ((4.6, _DARK), (3.8, _CREAM), (2.9, color)):
        canvas.circle(CHEST_LAMPS[number], radius, shade)


def _paint_harpoon_slot(canvas: Canvas) -> None:
    slot = [(KICKBACK_LAMP[0], 120.0), (KICKBACK_LAMP[0], 236.0)]
    for width, color in ((17.0, _DARK), (14.5, BRASS), (11.0, (12, 20, 30))):
        canvas.stroke(slot, width, color)


def _paint_round_lamp(canvas: Canvas, center: Point, radius: float, color: Color) -> None:
    canvas.circle(center, radius + 4.0, _DARK)
    canvas.circle(center, radius + 2.5, _CREAM)
    canvas.circle(center, radius, color)
    canvas.circle(center, radius * 0.72, mix(color, (255, 255, 255), 0.35))


def _paint_lamp_label(canvas: Canvas, lamp: LampConfig, text: str) -> None:
    center = turned([(-43.0, 0.0)], (lamp.x, lamp.y), lamp.angle)[0]
    _paint_label(canvas, text, center, lamp.angle - math.pi / 2)


def _paint_label(canvas: Canvas, text: str, center: Point, angle: float) -> None:
    x, y = center
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (0.8, -1.6)):
        canvas.text(text, (x + dx, y + dy), 10.0, _DARK, angle)
    canvas.text(text, (x, y), 10.0, _CREAM, angle)


def _paint_sunbeams(canvas: Canvas, palette: Palette) -> None:
    """Draw light that comes in at the far end."""
    beams = canvas.blank()
    shade = _dim(palette.water[0], 0.35 * palette.ripples)
    for angle, width in (
        (-0.62, 0.07),
        (-0.4, 0.05),
        (-0.18, 0.1),
        (0.1, 0.06),
        (0.34, 0.1),
        (0.6, 0.05),
    ):
        ends = [
            (200 + 1100 * math.sin(a), 1150 - 1100 * math.cos(a)) for a in (angle, angle + width)
        ]
        beams.polygon([(200.0, 1150.0), *ends], shade)
    canvas.add(beams.blurred(7.0), pygame.BLEND_RGB_ADD)


def _paint_ring(canvas: Canvas, palette: Palette) -> None:
    """Draw the depth dial behind the kraken."""
    dial = canvas.blank()
    color = _dim(palette.line, 0.34)
    for radius, width in ((146.0, 2.0), (138.0, 0.8), (104.0, 0.8)):
        dial.ring(_RING_CENTER, radius, width, color)
    for tick in range(72):
        length = 12.0 if tick % 6 == 0 else 6.0
        dial.stroke(
            turned([(138.0 - length, 0.0), (138.0, 0.0)], _RING_CENTER, math.tau * tick / 72),
            1.0,
            color,
        )
    for number in range(16):
        reach = 102.0 if number % 4 == 0 else 72.0 if number % 2 == 0 else 46.0
        angle = math.tau * number / 16
        for side, share in ((9.0, 0.5), (-9.0, 0.25)):
            dial.polygon(
                turned([(0.0, 0.0), (18.0, side), (reach, 0.0)], _RING_CENTER, angle),
                _dim(palette.line, share * 0.5),
            )
    canvas.add(dial, pygame.BLEND_RGB_ADD)


def _paint_seabed(canvas: Canvas, palette: Palette) -> None:
    rng = random.Random(3)
    for height, share in ((262.0, 0.36), (228.0, 0.56), (186.0, 0.8)):
        phase = rng.uniform(0, math.tau)
        ridge = [
            (x, height + 13 * math.sin(x / 61 + phase) + 6 * math.sin(x / 23 + phase))
            for x in range(0, int(WIDTH) + 9, 8)
        ]
        canvas.polygon(
            [(0.0, 0.0), *ridge, (WIDTH, 0.0)], mix(palette.water[-1], palette.sand, share)
        )
        canvas.stroke(ridge, 2.0, mix(palette.water[-1], palette.sand, min(share + 0.3, 1.0)))
    for _ in range(260):
        x, y = rng.uniform(0, LANE_X), rng.uniform(60, 180)
        shade = rng.uniform(0.35, 0.95)
        canvas.circle((x, y), rng.uniform(0.5, 1.4), mix(palette.water[-1], palette.sand, shade))
    _paint_anchor(canvas, (237.0, 250.0), palette)
    for x, y, radius in ((300.0, 232.0, 10.0), (168.0, 214.0, 8.0), (318.0, 196.0, 7.0)):
        _paint_starfish(canvas, (x, y), radius, palette)


def _paint_anchor(canvas: Canvas, center: Point, palette: Palette) -> None:
    def at(*points: Point) -> list[Point]:
        return turned(points, center, 0.32)

    arms = [
        (22 * math.sin(a), 4 - 24 * math.cos(a)) for a in (i / 10 * 1.25 for i in range(-10, 11))
    ]
    for grow, color in ((4.0, palette.skin_dark), (0.0, mix(palette.sand, BRASS, 0.5))):
        canvas.stroke(at((0.0, -20.0), (0.0, 26.0)), 5.0 + grow, color)
        canvas.stroke(at((-12.0, 19.0), (12.0, 19.0)), 4.5 + grow, color)
        canvas.stroke(at(*arms), 5.0 + grow, color)
        canvas.ring(at((0.0, 32.0))[0], 7.5 + grow / 2, 3.5 + grow, color)
        for side in (-1, 1):
            tip = arms[10 + 10 * side]
            canvas.stroke(
                at((tip[0] - 5 * side, tip[1] - 2), (tip[0] + 2 * side, tip[1] + 7)),
                4 + grow,
                color,
            )


def _paint_starfish(canvas: Canvas, center: Point, radius: float, palette: Palette) -> None:
    for size, color in (
        (radius + 2.0, palette.skin_dark),
        (radius, palette.skin),
        (radius * 0.55, palette.skin_light),
    ):
        canvas.polygon(_star(center, size, size * 0.42, 5, 0.4), color)


def _paint_plants(canvas: Canvas, palette: Palette) -> None:
    rng = random.Random(12)
    stems = [(x, 250.0, rng.uniform(190, 370)) for x in (392.0, 410.0, 424.0, 438.0, 450.0, 460.0)]
    stems += [(x, 190.0, rng.uniform(70, 130)) for x in (10.0, 24.0, 450.0, 464.0)]
    for x, base, length in stems:
        phase, bend = rng.uniform(0, math.tau), rng.uniform(5, 10)
        stem = [
            (x + bend * math.sin(length * t / 34 + phase) * (0.3 + t), base + length * t)
            for t in (i / 26 for i in range(27))
        ]
        for index, (px, py) in enumerate(stem[1:-1]):
            side = 1 if index % 2 else -1
            size = 15 * (1 - index / 30)
            leaf = [(0.0, 0.0), (size * 0.5, 3.6), (size, 0.0), (size * 0.5, -3.0)]
            angle = math.pi / 2 - side * 0.85
            canvas.polygon(
                turned(leaf, (px, py), angle),
                palette.plant if side > 0 else mix(palette.plant, palette.plant_light, 0.4),
            )
        canvas.stroke(stem, 2.6, mix(palette.plant, palette.plant_light, 0.65))
    for x, y, size in ((440.0, 256.0, 30.0), (20.0, 196.0, 24.0), (448.0, 180.0, 22.0)):
        _paint_coral(canvas, (x, y), size, math.pi / 2, 5, palette, rng)


def _paint_coral(
    canvas: Canvas,
    base: Point,
    length: float,
    angle: float,
    depth: int,
    palette: Palette,
    rng: random.Random,
) -> None:
    tip = base[0] + length * math.cos(angle), base[1] + length * math.sin(angle)
    color = mix(palette.skin, palette.skin_light, 1 - depth / 5)
    canvas.stroke([base, tip], 1.5 + depth * 1.3, color)
    if depth == 1:
        return
    for turn in (-0.5, 0.42):
        _paint_coral(
            canvas,
            tip,
            length * rng.uniform(0.62, 0.8),
            angle + turn * rng.uniform(0.7, 1.2),
            depth - 1,
            palette,
            rng,
        )


def _paint_bumper_stars(canvas: Canvas, palette: Palette, table: TableConfig) -> None:
    for bumper in table.bumpers:
        center = bumper.x, bumper.y
        canvas.polygon(_star(center, 55.0, 38.0, 14, 0.1), _dim(palette.skin_dark, 0.9))
        canvas.polygon(_star(center, 50.0, 35.0, 14, 0.1), palette.skin)
        canvas.polygon(_star(center, 44.0, 33.0, 14, 0.1), palette.skin_light)
        canvas.circle(center, 33.0, palette.skin_dark)


def _paint_kraken(canvas: Canvas, palette: Palette) -> None:
    x, y = _KRAKEN
    shadow = canvas.blank()
    figure = canvas.blank()
    arms = (
        # Start, heading, length, bend, curl at the tip, width.
        ((x - 20, y + 2), 2.5, 250.0, 0.5, -7.0, 15.0),
        ((x + 20, y + 2), 0.62, 240.0, -0.5, 7.0, 15.0),
        ((x - 24, y - 6), 3.3, 210.0, -1.3, -5.5, 14.0),
        ((x + 24, y - 6), -0.16, 215.0, 1.3, 5.5, 14.0),
        ((x - 20, y - 14), 3.9, 205.0, 0.5, 6.5, 14.0),
        ((x + 20, y - 14), -0.76, 205.0, -0.5, -6.5, 14.0),
        ((x - 10, y - 18), 4.5, 190.0, -1.2, 6.0, 13.0),
        ((x + 10, y - 18), -1.36, 190.0, 1.2, -6.0, 13.0),
    )
    for arm in arms:
        _paint_arm(figure, palette, *arm)
    _paint_head(figure, palette)
    alpha = pygame.mask.from_surface(figure.image, 10)
    alpha.to_surface(shadow.image, setcolor=(0, 0, 0, 150), unsetcolor=(0, 0, 0, 0))
    offset = Canvas(canvas.left, canvas.right, canvas.bottom, canvas.top)
    offset.image.blit(shadow.blurred(5.0).image, (5 * PIXELS_PER_MM, 6 * PIXELS_PER_MM))
    canvas.add(offset, pygame.BLEND_PREMULTIPLIED)
    canvas.add(figure, pygame.BLEND_PREMULTIPLIED)


def _paint_arm(
    canvas: Canvas,
    palette: Palette,
    start: Point,
    heading: float,
    length: float,
    bend: float,
    curl: float,
    width: float,
) -> None:
    steps = 110
    x, y = start
    joints = []
    for step in range(steps):
        t = step / steps
        angle = heading + bend * t + curl * t**4
        x += length / steps * math.cos(angle)
        y += length / steps * math.sin(angle)
        joints.append(((x, y), angle, width * (1 - t) ** 0.75 + 1.6))
    side = math.copysign(1.0, curl)
    for center, _, radius in joints:
        canvas.circle(center, radius + 1.6, palette.skin_dark)
    for share, spread, color in (
        (1.0, 0.0, mix(palette.skin_dark, palette.skin, 0.45)),
        (0.86, 0.12, palette.skin),
        (0.42, 0.42, mix(palette.skin, palette.skin_light, 0.55)),
        (0.16, 0.55, palette.skin_light),
    ):
        for (px, py), angle, radius in joints:
            shift = -side * spread * radius
            center = px - math.sin(angle) * shift, py + math.cos(angle) * shift
            canvas.circle(center, radius * share, color)
    travelled = 0.0
    for (px, py), angle, radius in joints[8:-8]:
        travelled += length / steps
        if travelled < radius * 1.05:
            continue
        travelled = 0.0
        shift = side * 0.62 * radius
        center = px - math.sin(angle) * shift, py + math.cos(angle) * shift
        canvas.circle(center, radius * 0.36, palette.sucker)
        canvas.circle(center, radius * 0.17, palette.skin_dark)


def _paint_head(canvas: Canvas, palette: Palette) -> None:
    x, y = _KRAKEN

    def mantle(grow: float, dx: float, dy: float) -> list[Point]:
        points = []
        for step in range(60):
            angle = math.tau * step / 60
            rise = math.sin(angle)
            half = (34 + 13 * max(rise, 0) - 4 * max(-rise, 0)) * grow
            points.append(
                (
                    x + dx + half * math.cos(angle),
                    y + dy + 34 + rise * (68 if rise > 0 else 44) * grow,
                )
            )
        return points

    canvas.polygon(mantle(1.05, 0.0, 0.0), palette.skin_dark)
    canvas.polygon(mantle(1.0, 0.0, 0.0), mix(palette.skin_dark, palette.skin, 0.55))
    canvas.polygon(mantle(0.9, -2.0, 3.0), palette.skin)
    light = canvas.blank()
    light.polygon(mantle(0.5, -12.0, 26.0), palette.skin_light)
    canvas.add(light.blurred(7.0), pygame.BLEND_PREMULTIPLIED)
    rng = random.Random(5)
    for _ in range(26):
        angle, reach = rng.uniform(0, math.pi), rng.uniform(0.3, 0.85)
        spot = x + 40 * reach * math.cos(angle), y + 46 + 56 * reach * math.sin(angle)
        canvas.circle(spot, rng.uniform(1.2, 3.6), mix(palette.skin, palette.skin_dark, 0.45))
    for side in (-1, 1):
        eye = x + side * 18.0, y + 20.0
        tilt = side * 0.35
        socket = [
            (13 * math.cos(a), 10 * math.sin(a)) for a in (math.tau * i / 24 for i in range(24))
        ]
        canvas.polygon(turned(socket, eye, tilt), palette.skin_dark)
        canvas.polygon(
            turned([(px * 0.76, py * 0.72) for px, py in socket], eye, tilt), (255, 206, 70)
        )
        canvas.polygon(
            turned([(px * 0.5, py * 0.5) for px, py in socket], eye, tilt), (255, 244, 170)
        )
        canvas.polygon(turned([(px * 0.17, py * 0.66) for px, py in socket], eye, tilt), _DARK)
        canvas.circle((eye[0] - 3.0, eye[1] + 3.0), 1.7, (255, 255, 255))
        brow = [(-15.0, 4.0), (-8.0, 11.0), (4.0, 12.0), (15.0, 8.0)]
        canvas.stroke(
            turned([(px * -side, py) for px, py in brow], eye, tilt * 1.4), 5.0, palette.skin_dark
        )


def _paint_lanes(canvas: Canvas, palette: Palette) -> None:
    """Draw the marks on the plunger lane and on the left lane."""
    lane = canvas.blank()
    lane.polygon([(LANE_X, 0.0), (WIDTH, 0.0), (WIDTH, 830.0), (LANE_X, 840.0)], (0, 0, 0, 120))
    canvas.add(lane, pygame.BLEND_PREMULTIPLIED)
    middle = (LANE_X + WIDTH) / 2
    marks = [((middle, 190.0 + 62 * i), math.pi / 2) for i in range(10)]
    radius = (TOP_ARC.radius + ORBIT_ARC.radius) / 2
    for step in range(6):
        angle = math.pi - 0.06 - step * 0.2
        center = ORBIT_ARC.x + radius * math.cos(angle), ORBIT_ARC.y + radius * math.sin(angle)
        marks.append((center, angle - math.pi / 2))
    marks += [((38.0, 712.0 + 36 * i), math.pi / 2) for i in range(3)]
    chevron = ((8.0, 0.0), (-3.0, 12.0), (-9.0, 12.0), (2.0, 0.0), (-9.0, -12.0), (-3.0, -12.0))
    for index, (center, angle) in enumerate(marks):
        color = mix(palette.water[2], palette.line, 0.45 + 0.4 * (index % 3) / 2)
        canvas.polygon(turned(chevron, center, angle), color)


def _ripples(size: tuple[int, int]) -> pygame.Surface:
    """Return the net of light that waves draw on a seabed."""
    cells, time, strength = 80, 23.0, 0.005
    tile = pygame.Surface((cells, cells))
    for row in range(cells):
        for column in range(cells):
            px = math.tau * column / cells - 250.0
            py = math.tau * row / cells - 250.0
            x, y, total = px, py, 1.0
            for number in range(1, 5):
                t = time * (1 - 3.5 / number)
                x, y = (
                    px + math.cos(t - x) + math.sin(t + y),
                    py + math.sin(t - y) + math.cos(t + x),
                )
                total += 1 / math.hypot(
                    px * strength / math.sin(x + t), py * strength / math.cos(y + t)
                )
            level = abs(1.17 - (total / 4) ** 1.4) ** 8
            shade = round(255 * min(level, 1.0))
            tile.set_at((column, row), (shade, shade, shade))
    side = 190 * PIXELS_PER_MM
    tile = pygame.transform.smoothscale(tile, (side, side))
    picture = pygame.Surface(size)
    for x in range(0, size[0], side):
        for y in range(0, size[1], side):
            picture.blit(tile, (x, y))
    fade = gradient(size, ((255, 255, 255), (170, 170, 170), (90, 90, 90), (40, 40, 40)))
    picture.blit(fade, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
    return blur(picture, 2)


def _star(center: Point, outer: float, inner: float, points: int, turn: float) -> list[Point]:
    return [
        (
            center[0] + (inner if i % 2 else outer) * math.cos(turn + math.pi * i / points),
            center[1] + (inner if i % 2 else outer) * math.sin(turn + math.pi * i / points),
        )
        for i in range(2 * points)
    ]


def _dim(color: Color, share: float) -> Color:
    return tuple(round(channel * share) for channel in color)
