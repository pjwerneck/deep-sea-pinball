"""The panel beside the table: title, messages, oxygen, depth and best scores."""

import math
import random

import pygame

from pinball.canvas import arc_points, blur, gradient, noise
from pinball.display import DotDisplay
from pinball.effects import Effects
from pinball.mesh import (
    BRASS,
    Color,
    Face,
    Material,
    Point,
    Sprite,
    glowing,
    lathe,
    matte,
    metal,
    mix,
    render,
)
from pinball.playfield import PALETTES, ZONE_COLORS
from pinball.projection import Camera, CameraConfig
from pinball.rules import Game, RulesConfig

AREA = pygame.Rect(852, 0, 428, 960)
_TITLE = pygame.Rect(868, 16, 396, 256)
_MESSAGES = pygame.Rect(868, 286, 396, 204)
_GAUGE = pygame.Rect(868, 504, 196, 196)
_SCORES = pygame.Rect(868, 714, 196, 230)
_DEPTH = pygame.Rect(1078, 504, 186, 440)

_AMBER = (255, 168, 52)
_AMBER_DIM = (196, 108, 28)
_AMBER_OFF = (38, 20, 8)
_SEA = (96, 244, 214)
_SEA_DIM = (48, 176, 154)
_SEA_OFF = (6, 26, 26)
_STEEL = (38, 62, 76)
_BRASS_DARK = (104, 66, 24)
_BRASS_LIGHT = (255, 228, 160)
_CREAM = (246, 236, 212)
_INK = (26, 24, 32)
_RED = (206, 48, 44)

_NEEDLE_START = math.radians(225)
_NEEDLE_SWEEP = math.radians(270)
_BLINK = 0.35


class Panel:
    def __init__(self, rules: RulesConfig) -> None:
        self._rules = rules
        self._messages = DotDisplay(128, 64, 3, _AMBER_OFF)
        self._scores = DotDisplay(88, 105, 2, _SEA_OFF)
        submarine = _build_submarine()
        self._marker = pygame.transform.smoothscale_by(submarine, 0.3)
        self._depth_pictures = [self._paint_depth(lit) for lit in range(len(rules.zones))]
        self._picture = self._paint(submarine)

    def paint_background(self, target: pygame.Surface) -> None:
        target.blit(self._picture, AREA)

    def draw(self, target: pygame.Surface, game: Game, effects: Effects, scores: list[int]) -> None:
        self._draw_messages(target, game, scores)
        self._draw_scores(target, game, scores)
        self._draw_needle(target, game, effects.oxygen)
        self._draw_depth(target, effects.depth)

    def _draw_messages(self, target: pygame.Surface, game: Game, scores: list[int]) -> None:
        display = self._messages
        display.clear()
        blink = game.time % (2 * _BLINK) < _BLINK
        if game.over:
            display.write_centered("GAME OVER", 4, 2, _AMBER)
            display.write_centered(f"{game.score:,}", 25, 2, _AMBER)
            if scores[0] == game.score and blink:
                display.write_centered("BEST DIVE!", 43, 1, _AMBER)
            if game.time % 2 < 1.4:
                display.write_centered("SPACE: NEW GAME", 54, 1, _AMBER)
        elif game.tilted:
            if blink:
                display.write_centered("TILT", 6, 4, _AMBER)
            display.write_centered("NO FLIPPERS UNTIL", 42, 1, _AMBER_DIM)
            display.write_centered("THE BALL DRAINS", 51, 1, _AMBER_DIM)
        else:
            self._write_status(display, game)
        display.draw(target, (_MESSAGES.x + 6, _MESSAGES.y + 6))

    def _write_status(self, display: DotDisplay, game: Game) -> None:
        display.write(f"BALL {game.ball}/{game.config.balls}", 2, 2, 1, _AMBER_DIM)
        display.write_right(f"SCORE X{game.zone.multiplier}", 126, 2, 1, _AMBER_DIM)
        display.write_centered(f"{game.score:,}", 12, 2, _AMBER)
        display.fill(_AMBER_DIM, (0, 29, 128, 1))
        if game.notice:
            display.fill(_AMBER, (0, 31, 128, 33))
            color, lines = _AMBER_OFF, display.wrap(game.notice)
        else:
            color, lines = _AMBER, display.wrap(game.objective)
        top = 48 - (9 * len(lines) - 2) // 2
        for row, line in enumerate(lines):
            display.write_centered(line, top + 9 * row, 1, color)

    def _draw_scores(self, target: pygame.Surface, game: Game, scores: list[int]) -> None:
        display = self._scores
        display.clear()
        display.write_centered("TOP DIVES", 5, 1, _SEA)
        display.fill(_SEA_DIM, (6, 16, 76, 1))
        for place, score in enumerate(scores):
            latest = game.over and score == game.score
            if latest and game.time % (2 * _BLINK) < _BLINK:
                continue
            color = _SEA if latest or place == 0 else _SEA_DIM
            display.write(f"{place + 1}", 7, 25 + 16 * place, 1, color)
            display.write_right(f"{score:,}", 82, 25 + 16 * place, 1, color)
        display.draw(target, (_SCORES.x + 10, _SCORES.y + 10))

    def _draw_needle(self, target: pygame.Surface, game: Game, oxygen: float) -> None:
        share = oxygen / self._rules.oxygen_tank
        angle = _NEEDLE_START - _NEEDLE_SWEEP * share
        center = _GAUGE.center
        low = oxygen < self._rules.low_oxygen
        if low and game.time % (2 * _BLINK) < _BLINK:
            pygame.draw.aacircle(target, (255, 70, 50), (center[0], center[1] + 38), 8)
        for shift, color in (((3, 4), (150, 140, 120)), ((0, 0), _RED)):
            pivot = center[0] + shift[0], center[1] + shift[1]
            outline = [
                _polar(pivot, 66, angle),
                _polar(pivot, 5, angle + math.pi / 2),
                _polar(pivot, 16, angle + math.pi),
                _polar(pivot, 5, angle - math.pi / 2),
            ]
            pygame.draw.polygon(target, color, outline)
            pygame.draw.aalines(target, color, True, outline)
        pygame.draw.aacircle(target, _BRASS_DARK, center, 10)
        pygame.draw.aacircle(target, BRASS, center, 8)
        pygame.draw.aacircle(target, _BRASS_LIGHT, (center[0] - 2, center[1] - 2), 3)

    def _draw_depth(self, target: pygame.Surface, depth: float) -> None:
        zones = len(self._rules.zones)
        inside = _DEPTH.inflate(-16, -16)
        target.blit(self._depth_pictures[min(int(depth), zones - 1)], inside)
        y = inside.top + inside.height * depth / zones
        pygame.draw.line(target, _CREAM, (inside.right - 62, y), (inside.right - 1, y), 2)
        area = self._marker.get_rect(center=(inside.right - 31, y)).clamp(inside)
        target.blit(self._marker, area, special_flags=pygame.BLEND_PREMULTIPLIED)

    def _paint_depth(self, lit: int) -> pygame.Surface:
        """Return the depth chart with one bright zone."""
        size = _DEPTH.width - 16, _DEPTH.height - 16
        picture = pygame.Surface(size)
        zones = self._rules.zones
        colors = [color for zone in zones for color in PALETTES[zone.name].water[:3]]
        picture.blit(gradient(size, colors), (0, 0))
        band = size[1] // len(zones)
        rng = random.Random(8)
        for _ in range(40):
            spot = rng.randrange(size[0]), rng.randrange(size[1])
            pygame.draw.aacircle(picture, (170, 220, 235), spot, rng.randint(1, 3), width=1)
        floor = [(x, size[1] - 16 - 8 * math.sin(x / 19)) for x in range(0, size[0] + 9, 8)]
        pygame.draw.polygon(picture, (26, 20, 48), [(0, size[1]), *floor, (size[0], size[1])])
        for index, zone in enumerate(zones):
            top = band * index
            if index != lit:
                shade = pygame.Surface((size[0], band))
                shade.fill((96, 96, 110))
                picture.blit(shade, (0, top), special_flags=pygame.BLEND_RGB_MULT)
            color = (
                mix(ZONE_COLORS[index], (255, 255, 255), 0.45) if index == lit else (128, 142, 160)
            )
            if index:
                pygame.draw.line(picture, color, (0, top), (size[0], top))
            _write(picture, zone.name.upper(), 26, color, (10, top + 10))
            _write(picture, f"{zone.top:,}-{zone.bottom:,} m", 20, color, (10, top + 31))
            _write(picture, f"X{zone.multiplier}", 44, color, (10, top + 52))
            for tick in range(1, 10):
                length = 14 if tick == 5 else 8
                y = top + band * tick // 10
                pygame.draw.line(picture, color, (size[0] - length, y), (size[0], y))
        return picture

    def _paint(self, submarine: pygame.Surface) -> pygame.Surface:
        window = pygame.Surface(AREA.bottomright)
        rng = random.Random(4)
        window.blit(
            gradient(AREA.size, (mix(_STEEL, (255, 255, 255), 0.16), _STEEL, (20, 34, 46))), AREA
        )
        for cells in ((5, 11), (60, 130)):
            window.blit(
                noise(AREA.size, cells, rng, 196), AREA, special_flags=pygame.BLEND_RGB_MULT
            )
        pygame.draw.rect(window, _BRASS_DARK, AREA, 7)
        pygame.draw.rect(window, BRASS, AREA, 5)
        pygame.draw.rect(window, _BRASS_LIGHT, AREA.inflate(-4, -4), 1)
        for area in (_TITLE, _MESSAGES, _SCORES, _DEPTH):
            _paint_bezel(window, area)
        window.blit(_paint_title(submarine), _TITLE.inflate(-8, -8))
        _paint_gauge(window)
        return window.subsurface(AREA).copy()


def _paint_title(submarine: pygame.Surface) -> pygame.Surface:
    width, height = _TITLE.width - 8, _TITLE.height - 8
    scene = pygame.Surface((width, height))
    scene.blit(
        gradient(scene.size, ((40, 156, 184), (14, 84, 128), (8, 40, 82), (6, 18, 46))), (0, 0)
    )
    beams = pygame.Surface(scene.size)
    for x, spread in ((60, 34), (150, 20), (235, 46), (330, 26)):
        beams.fill((0, 0, 0), special_flags=pygame.BLEND_RGB_ADD)
        pygame.draw.polygon(
            beams,
            (34, 74, 78),
            [(x, -10), (x + 18, -10), (x + spread - 30, height), (x - spread - 50, height)],
        )
    scene.blit(blur(beams, 9), (0, 0), special_flags=pygame.BLEND_RGB_ADD)
    rng = random.Random(2)
    for base, color in ((34, (10, 46, 78)), (18, (6, 26, 50))):
        phase = rng.uniform(0, math.tau)
        ridge = [
            (x, height - base - 9 * math.sin(x / 47 + phase) - 4 * math.sin(x / 15 + phase))
            for x in range(0, width + 9, 8)
        ]
        pygame.draw.polygon(scene, color, [(0, height), *ridge, (width, height)])
        if base == 34:
            _paint_wreck(scene, (86, height - 34), (7, 32, 58))
    lamp = 218, height - 74
    light = pygame.Surface(scene.size)
    pygame.draw.polygon(
        light, (150, 140, 92), [lamp, (30, height - 62), (48, height + 20), (110, height + 26)]
    )
    light = blur(light, 7)
    fade = pygame.transform.rotate(
        gradient((height, width), ((255, 255, 255), (150, 150, 150), (20, 20, 20))), -90
    )
    light.blit(
        pygame.transform.smoothscale(fade, scene.size), (0, 0), special_flags=pygame.BLEND_RGB_MULT
    )
    scene.blit(light, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
    area = submarine.get_rect(center=(286, height - 82))
    scene.blit(submarine, area, special_flags=pygame.BLEND_PREMULTIPLIED)
    for _ in range(26):
        spot = 366 + rng.gauss(0, 7), height - 78 - rng.uniform(0, 130)
        pygame.draw.aacircle(scene, (180, 226, 240), spot, rng.uniform(1, 4), width=1)
    _paint_logo(
        scene, "DEEP-SEA", 50, (width // 2, 34), ((255, 255, 255), (170, 240, 250), (70, 190, 220))
    )
    _paint_logo(
        scene, "SALVAGE", 96, (width // 2, 84), ((255, 250, 200), (255, 196, 70), (226, 96, 36))
    )
    return scene


def _paint_wreck(scene: pygame.Surface, base: Point, color: Color) -> None:
    """Draw the shadow of a sunken galleon."""
    x, y = base
    hull = [
        (-62, -26),
        (-50, -24),
        (-40, -12),
        (30, -10),
        (40, -30),
        (64, -36),
        (56, 12),
        (-40, 14),
    ]
    pygame.draw.polygon(scene, color, [(x + px, y + py) for px, py in hull])
    for mast, top, lean in ((-18, -74, -8), (18, -66, 6)):
        pygame.draw.line(scene, color, (x + mast, y - 10), (x + mast + lean, y + top), 4)
        for share in (0.55, 0.85):
            middle = x + mast + lean * share, y + (top + 10) * share - 10
            pygame.draw.line(
                scene, color, (middle[0] - 17, middle[1] + 3), (middle[0] + 17, middle[1] - 3), 3
            )


def _paint_logo(
    scene: pygame.Surface, text: str, size: int, center: Point, colors: tuple[Color, ...]
) -> None:
    """Write slanted letters with a dark edge, a side and a colored face."""
    oversample = 3
    font = pygame.font.Font(None, size * oversample)
    face = font.render(text, True, (255, 255, 255))
    width, height = face.get_size()
    slanted = pygame.Surface((width + height // 4, height), pygame.SRCALPHA)
    for row in range(height):
        slanted.blit(face, ((height - row) // 4, row), (0, row, width, 1))
    mask = pygame.mask.from_surface(slanted)
    border = 4 * oversample
    picture = pygame.Surface((slanted.width + 2 * border, height + 3 * border), pygame.SRCALPHA)
    dark = mask.to_surface(setcolor=(8, 14, 30), unsetcolor=None)
    side = mask.to_surface(setcolor=mix(colors[-1], (0, 0, 0), 0.5), unsetcolor=None)
    for drop in (0, border):
        for dx, dy in arc_points((0.0, 0.0), 2.6 * oversample, 0.0, math.tau):
            picture.blit(dark, (border + dx, border + dy + drop))
    for drop in range(border, 0, -1):
        picture.blit(side, (border, border + drop))
    fill = pygame.Surface(slanted.size, pygame.SRCALPHA)
    letters = slanted.get_bounding_rect()
    fill.blit(gradient(letters.size, colors), letters)
    slanted.blit(fill, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    picture.blit(slanted, (border, border))
    picture = pygame.transform.smoothscale_by(picture.premul_alpha(), 1 / oversample)
    scene.blit(picture, picture.get_rect(center=center), special_flags=pygame.BLEND_PREMULTIPLIED)


def _paint_bezel(window: pygame.Surface, area: pygame.Rect) -> None:
    shadow = area.inflate(8, 8).move(1, 3)
    pygame.draw.rect(window, (12, 20, 28), shadow, border_radius=9)
    for grow, color in (
        (6, _BRASS_DARK),
        (4, BRASS),
        (-2, _BRASS_LIGHT),
        (-4, _BRASS_DARK),
        (-8, (4, 8, 14)),
    ):
        pygame.draw.rect(window, color, area.inflate(grow, grow), border_radius=7)
    for corner in (area.topleft, area.topright, area.bottomleft, area.bottomright):
        x = corner[0] + (3 if corner[0] == area.left else -4)
        y = corner[1] + (3 if corner[1] == area.top else -4)
        pygame.draw.aacircle(window, _BRASS_DARK, (x + 1, y + 1), 5)
        pygame.draw.aacircle(window, _BRASS_LIGHT, (x, y), 4)
        pygame.draw.aaline(window, _BRASS_DARK, (x - 2, y - 2), (x + 2, y + 2))


def _paint_gauge(window: pygame.Surface) -> None:
    oversample = 3
    size = _GAUGE.width * oversample
    dial = pygame.Surface((size, size), pygame.SRCALPHA)
    center = size / 2, size / 2
    for radius, color in (
        (97, (12, 20, 28)),
        (95, _BRASS_DARK),
        (93, BRASS),
        (87, _BRASS_LIGHT),
        (85, _BRASS_DARK),
        (82, (222, 210, 184)),
        (78, _CREAM),
    ):
        pygame.draw.circle(dial, color, center, radius * oversample)
    for step in range(12):
        bolt = _polar(center, 89 * oversample, math.tau * step / 12)
        pygame.draw.circle(dial, _BRASS_DARK, bolt, 3.2 * oversample)
        pygame.draw.circle(dial, _BRASS_LIGHT, bolt, 2 * oversample)
    for start, end, color in (
        (0.0, 0.25, _RED),
        (0.25, 0.5, (232, 172, 60)),
        (0.5, 1.0, (70, 158, 116)),
    ):
        arc = [
            _polar(
                center,
                73 * oversample,
                _NEEDLE_START - _NEEDLE_SWEEP * (start + (end - start) * i / 60),
            )
            for i in range(61)
        ]
        for spot in arc:
            pygame.draw.circle(dial, color, spot, 3 * oversample)
    for tick in range(13):
        angle = _NEEDLE_START - _NEEDLE_SWEEP * tick / 12
        length, width = (14, 3) if tick % 2 == 0 else (8, 2)
        ends = (
            _polar(center, 66 * oversample, angle),
            _polar(center, (66 - length) * oversample, angle),
        )
        pygame.draw.line(dial, _INK, *ends, width * oversample)
        if tick % 4 == 0:
            font = pygame.font.Font(None, 19 * oversample)
            label = font.render(f"{tick * 5}", True, _INK)
            dial.blit(label, label.get_rect(center=_polar(center, 42 * oversample, angle)))
    font = pygame.font.Font(None, 17 * oversample)
    label = font.render("OXYGEN", True, _INK)
    dial.blit(label, label.get_rect(center=(center[0], center[1] + 60 * oversample)))
    pygame.draw.circle(
        dial, (110, 40, 36), (center[0], center[1] + 38 * oversample), 8 * oversample
    )
    window.blit(pygame.transform.smoothscale(dial, _GAUGE.size), _GAUGE)


def _build_submarine() -> pygame.Surface:
    """Return a yellow submarine that points to the left."""
    camera = Camera(
        CameraConfig(
            target=(0.0, 0.0), distance=900.0, tilt=0.22, focal=900.0, screen_center=(0.0, 0.0)
        )
    )
    yellow, dark = Material((255, 190, 40), 0.18, 0.15, 1.0), matte((226, 104, 36))

    def along(profile: list[Point], material: Material, lift: float = 0.0) -> list[Face]:
        """Turn a profile of (radius, x) points around the long axis."""
        return [
            Face(tuple((z, y, x + lift) for x, y, z in face.points), material)
            for face in lathe((0.0, 0.0), profile, material, 36)
        ]

    hull = along(
        [(33 * math.sqrt(max(1 - (x / 76) ** 2, 0)) ** 0.9, x) for x in range(-76, 77, 4)], yellow
    )
    bands = along([(32.4, -18), (34.6, -18), (34.6, -12), (32.4, -12)], metal(BRASS))
    bands += along([(32.4, 20), (34.6, 20), (34.6, 26), (32.4, 26)], metal(BRASS))
    nose = along([(13, -76), (17, -72), (17, -68)], metal(BRASS)) + along(
        [(0, -76.5), (13, -76)], glowing((255, 250, 214))
    )
    tower = lathe((8.0, 0.0), [(17, 26), (17, 46), (15, 50), (0, 50)], yellow, 30)
    tower += lathe((8.0, 0.0), [(18.5, 42), (18.5, 46)], metal(BRASS), 30)
    mast = lathe((14.0, 0.0), [(2.4, 50), (2.4, 70), (0, 71)], metal((190, 200, 210)), 12)
    windows = []
    for x in (-42.0, -3.0, 38.0):
        y = -33 * math.sqrt(1 - (x / 76) ** 2) - 1
        for radius, lift, material in (
            (10.5, 0.0, metal(BRASS)),
            (7.4, 0.6, glowing((150, 240, 255))),
        ):
            circle = arc_points((x, 4.0), radius, 0.0, math.tau)
            windows.append(Face(tuple((px, y - lift, pz) for px, pz in circle), material))
    tail = [
        Face(
            (
                (66, 0, 4),
                (92, 0, 30),
                (96, 0, 30),
                (84, 0, 0),
                (96, 0, -30),
                (92, 0, -30),
                (66, 0, -4),
            ),
            dark,
        )
    ]
    blades = along([(2, 84), (18, 88), (2, 92)], metal((214, 150, 60)))
    sprite: Sprite = render(camera, tail, blades, mast, tower, hull, bands, nose, windows)
    return sprite.image


def _polar(center: Point, radius: float, angle: float) -> Point:
    """Return a screen point. Angles go counterclockwise from the right."""
    return center[0] + radius * math.cos(angle), center[1] - radius * math.sin(angle)


def _write(target: pygame.Surface, text: str, size: int, color: Color, position: Point) -> None:
    font = pygame.font.Font(None, size)
    target.blit(font.render(text, True, (6, 12, 24)), (position[0] + 1, position[1] + 2))
    target.blit(font.render(text, True, color), position)
