"""All drawing."""

import math
from collections.abc import Callable
from functools import partial

import pygame

from pinball.effects import Effects
from pinball.physics import (
    Arc,
    Ball,
    Bumper,
    Flipper,
    LampConfig,
    Plunger,
    Ramp,
    TableConfig,
    Wall,
    World,
)
from pinball.projection import Camera, CameraConfig
from pinball.rules import Game, RulesConfig
from pinball.table import LENGTH, TOP_ARC, WIDTH

WINDOW_SIZE = (1280, 960)
TABLE_AREA = pygame.Rect(0, 0, 860, 960)
CAMERA = CameraConfig(
    target=(WIDTH / 2, LENGTH / 2),
    distance=2000.0,
    tilt=math.radians(50),
    focal=2130.0,
    screen_center=(430.0, 414.0),
)

_BACKGROUND = (2, 4, 9)
_FLOORS = {"Sunlight": (14, 58, 86), "Twilight": (10, 34, 62), "Midnight": (12, 24, 48)}
_LAMP_OFF = (40, 74, 96)
_LAMP_ON = (255, 236, 110)
_CURRENT = (60, 110, 150)
_AMBIENT_LIGHT = (38, 42, 58)
_WALL_FACE = (18, 74, 98)
_WALL_EDGE = (90, 220, 230)
_KICKER_FACE = (120, 40, 90)
_KICKER_EDGE = (255, 120, 190)
_GATE_FACE = (60, 90, 40)
_GATE_EDGE = (170, 230, 110)
_CRATE_SIDE = (130, 90, 40)
_CRATE_TOP = (240, 190, 100)
_BUMPER_SIDE = (110, 50, 150)
_BUMPER_TOP = (200, 130, 255)
_BELL_RIM = (240, 210, 90)
_BELL_HOLE = (2, 6, 12)
_HOSE = (120, 200, 255, 45)
_HOSE_EDGE = (170, 225, 255, 230)
_FLIPPER_SIDE = (150, 70, 20)
_FLIPPER_TOP = (255, 160, 60)
_PLUNGER = (200, 90, 90)
_SHADOW = (3, 12, 24)
_BALL = (205, 215, 225)
_SHINE = (255, 255, 255)
_BUBBLE = (190, 235, 255)
_LABEL = (110, 150, 175)
_TEXT = (225, 240, 250)
_ALERT = (255, 160, 60)
_GAUGE = (70, 200, 220)
_GAUGE_EMPTY = (20, 40, 58)

_PART_HEIGHT = 12.0
_BUMPER_HEIGHT = 24.0
_CRATE_HEIGHT = 24.0
_CRATE_DEPTH = 24.0
_LAYERS = 4
_ARC_PIECES = 32
_PANEL_X = 910
_PANEL_WIDTH = 330

_LAMP_ARROW = ((26.0, 0.0), (-2.0, 17.0), (-2.0, 7.0), (-22.0, 7.0))
"""Upper half of an arrow that points along x."""
_BALL_LIGHT = 150
_LAMP_LIGHT = 120

_STREAK_LENGTH = 36.0
_STREAK_ROWS = 7
_STREAKS_PER_ROW = 4

type Point = tuple[float, float]
type Line = tuple[Point, Point]
type Color = tuple[int, ...]
type Part = tuple[Line, Callable[[pygame.Surface], None]]
"""A solid part: the line that it stands on, and the function that draws it."""


class Renderer:
    def __init__(self, screen: pygame.Surface, table: TableConfig, rules: RulesConfig) -> None:
        self._screen = screen
        self._table = table
        self._ramp = Ramp(table.ramp)
        self._camera = Camera(CAMERA)
        self._ball_radius = table.physics.ball_radius
        self._label_font = pygame.font.Font(None, 34)
        self._text_font = pygame.font.Font(None, 42)
        self._value_font = pygame.font.Font(None, 72)
        self._parts = sorted(self._build_parts(), key=self._camera_distance, reverse=True)
        self._backgrounds = {
            zone.name: self._build_background(_FLOORS[zone.name]) for zone in rules.zones
        }
        hose = self._build_hose()
        self._hose_area = hose.get_bounding_rect()
        self._hose = hose.subsurface(self._hose_area)
        self._light_map = pygame.Surface(TABLE_AREA.size)
        self._ball_light = _build_light(_BALL_LIGHT)
        self._lamp_light = _build_light(_LAMP_LIGHT)

    def draw(self, world: World, game: Game, effects: Effects, scores: list[int]) -> None:
        self._screen.blit(self._backgrounds[game.zone.name], (0, 0))
        for lamp, config in self._table.lamps.items():
            self._draw_lamp(config, _LAMP_ON if lamp in world.lit_lamps else _LAMP_OFF)
        if world.current:
            self._draw_current(world.current, game.time)
        self._draw_table(world)
        self._draw_bubbles(effects)
        if game.zone.dark:
            self._draw_darkness(world)
        self._shift_table(effects.shake)
        self._draw_panel(game, scores)

    def _draw_table(self, world: World) -> None:
        flippers = world.left_flipper, world.right_flipper
        self._draw_plunger(world.plunger)
        for crate, up in zip(self._table.crates, world.crates_up):
            if up:
                self._draw_crate(crate)
        for ball in world.held_balls:
            self._draw_ball(ball, 0.0)
        for flipper in flippers:
            self._draw_flipper(flipper)
        balls = sorted(world.balls, key=lambda ball: ball.y, reverse=True)
        for ball in balls:
            if ball.on_ramp:
                continue
            self._draw_ball(ball, 0.0)
            for line, draw in self._parts:
                if self._hides(line, ball):
                    draw(self._screen)
            for flipper in flippers:
                if self._is_behind((_pivot(flipper), flipper.tip), ball):
                    self._draw_flipper(flipper)
        self._screen.blit(self._hose, self._hose_area)
        for ball in balls:
            if ball.on_ramp:
                self._draw_ball(ball, world.ramp.height(ball.x, ball.y))

    def _draw_bubbles(self, effects: Effects) -> None:
        for bubble in effects.bubbles:
            center = self._camera.project(bubble.x, bubble.y, bubble.z)
            size = bubble.radius * self._camera.scale(bubble.y, bubble.z)
            pygame.draw.aacircle(self._screen, _BUBBLE, center, size, width=1)

    def _shift_table(self, offset: tuple[int, int]) -> None:
        if offset == (0, 0):
            return
        view = self._screen.subsurface(TABLE_AREA)
        picture = view.copy()
        view.fill(_BACKGROUND)
        view.blit(picture, offset)

    def _draw_lamp(self, lamp: LampConfig, color: Color) -> None:
        cos, sin = math.cos(lamp.angle), math.sin(lamp.angle)
        arrow = [*_LAMP_ARROW, *((x, -y) for x, y in reversed(_LAMP_ARROW))]
        points = [(lamp.x + x * cos - y * sin, lamp.y + x * sin + y * cos) for x, y in arrow]
        pygame.draw.polygon(self._screen, color, self._project(points, 0.0))

    def _draw_current(self, acceleration: float, time: float) -> None:
        """Draw streaks that move with the current."""
        area = self._table.current_area
        room = area.right - area.left - _STREAK_LENGTH
        for row in range(_STREAK_ROWS):
            y = area.bottom + (area.top - area.bottom) * (row + 0.5) / _STREAK_ROWS
            for column in range(_STREAKS_PER_ROW):
                start = room * (column / _STREAKS_PER_ROW + row * 0.37)
                x = area.left + (start + acceleration * 0.3 * time) % room
                streak = self._project([(x, y), (x + _STREAK_LENGTH, y)], 0.0)
                pygame.draw.line(self._screen, _CURRENT, *streak, width=2)

    def _draw_darkness(self, world: World) -> None:
        """Dim the table, except around the balls and the lit lamps."""
        self._light_map.fill(_AMBIENT_LIGHT)
        for ball in world.balls:
            height = world.ramp.height(ball.x, ball.y) if ball.on_ramp else 0.0
            self._add_light(self._ball_light, ball.x, ball.y, height)
        for ball in world.held_balls:
            self._add_light(self._ball_light, ball.x, ball.y, 0.0)
        for name in world.lit_lamps:
            lamp = self._table.lamps[name]
            self._add_light(self._lamp_light, lamp.x, lamp.y, 0.0)
        self._screen.blit(self._light_map, TABLE_AREA, special_flags=pygame.BLEND_RGB_MULT)

    def _add_light(self, light: pygame.Surface, x: float, y: float, z: float) -> None:
        area = light.get_rect(center=self._camera.project(x, y, z))
        self._light_map.blit(light, area, special_flags=pygame.BLEND_RGB_ADD)

    def _draw_panel(self, game: Game, scores: list[int]) -> None:
        zone = game.zone
        best = f" (best {scores[0]:,})" if scores else ""
        self._draw_text(self._label_font, f"SCORE{best}", _LABEL, 60)
        self._draw_text(self._value_font, f"{game.score:,}", _TEXT, 90)
        self._draw_text(self._label_font, "BALL", _LABEL, 175)
        self._draw_text(self._value_font, f"{game.ball} / {game.config.balls}", _TEXT, 205)
        self._draw_text(self._label_font, "DEPTH", _LABEL, 290)
        self._draw_text(self._value_font, zone.name, _TEXT, 320)
        details = f"{zone.top:,}-{zone.bottom:,} m, score x{zone.multiplier}"
        self._draw_text(self._label_font, details, _LABEL, 375)
        self._draw_text(self._label_font, "OXYGEN", _LABEL, 440)
        self._draw_oxygen(game)
        if game.over:
            self._draw_text(self._value_font, "GAME OVER", _ALERT, 550)
            self._draw_text(self._label_font, "Press Space for a new game", _TEXT, 610)
            self._draw_scores(game.score, scores)
            return
        if game.tilted:
            self._draw_text(self._value_font, "TILT", _ALERT, 550)
            self._draw_text(self._text_font, "No flippers until the ball drains", _TEXT, 610)
            return
        self._draw_text(self._text_font, game.objective, _TEXT, 550)
        if game.notice:
            self._draw_text(self._text_font, game.notice, _ALERT, 700)
        if game.ball_save_on:
            self._draw_text(self._label_font, "BALL SAVE", _ALERT, 850)

    def _draw_scores(self, latest: int, scores: list[int]) -> None:
        self._draw_text(self._label_font, "TOP SCORES", _LABEL, 690)
        for place, score in enumerate(scores):
            color = _ALERT if score == latest else _TEXT
            self._draw_text(self._text_font, f"{place + 1}.  {score:,}", color, 725 + 36 * place)

    def _draw_oxygen(self, game: Game) -> None:
        gauge = pygame.Rect(_PANEL_X, 470, _PANEL_WIDTH, 28)
        pygame.draw.rect(self._screen, _GAUGE_EMPTY, gauge)
        gauge.width = round(_PANEL_WIDTH * game.oxygen / game.config.oxygen_tank)
        color = _ALERT if game.oxygen < game.config.low_oxygen else _GAUGE
        pygame.draw.rect(self._screen, color, gauge)

    def _draw_text(self, font: pygame.font.Font, text: str, color: Color, y: int) -> None:
        image = font.render(text, True, color, wraplength=_PANEL_WIDTH)
        self._screen.blit(image, (_PANEL_X, y))

    def _camera_distance(self, part: Part) -> float:
        (ax, ay), (bx, by) = part[0]
        return math.dist(((ax + bx) / 2, (ay + by) / 2), (self._camera.x, self._camera.y))

    def _is_behind(self, line: Line, ball: Ball) -> bool:
        """Return whether the ball and the camera are on opposite sides of the endless line."""
        camera_side = _side(line, (self._camera.x, self._camera.y))
        return camera_side * _side(line, (ball.x, ball.y)) < 0

    def _hides(self, line: Line, ball: Ball) -> bool:
        """Return whether the line passes between the camera and a part of the ball."""
        if not self._is_behind(line, ball):
            return False
        camera, center = (self._camera.x, self._camera.y), (ball.x, ball.y)
        sight_length = math.dist(camera, center)
        offsets = [_side((camera, center), end) / sight_length for end in line]
        return min(offsets) < self._ball_radius and max(offsets) > -self._ball_radius

    def _build_parts(self) -> list[Part]:
        table = self._table
        gate = (table.gate.ax, table.gate.ay), (table.gate.bx, table.gate.by)
        colored_lines = [
            *(
                (line, _WALL_FACE, _WALL_EDGE)
                for wall in table.walls + self._ramp.base_walls
                for line in _wall_lines(wall)
            ),
            *(
                (line, _KICKER_FACE, _KICKER_EDGE)
                for slingshot in table.slingshots
                for line in _wall_lines(slingshot.face)
            ),
            (gate, _GATE_FACE, _GATE_EDGE),
        ]
        parts: list[Part] = [
            (line, partial(self._draw_wall, line=line, face=face, edge=edge))
            for line, face, edge in colored_lines
        ]
        for bumper in table.bumpers:
            left, right = bumper.x - bumper.radius, bumper.x + bumper.radius
            line = (left, bumper.y), (right, bumper.y)
            parts.append((line, partial(self._draw_bumper, bumper=bumper)))
        return parts

    def _build_background(self, floor_color: Color) -> pygame.Surface:
        background = pygame.Surface(WINDOW_SIZE)
        background.fill(_BACKGROUND)
        top = [end for line in _wall_lines(TOP_ARC) for end in line]
        floor = [(0.0, 0.0), (WIDTH, 0.0), *top]
        pygame.draw.polygon(background, floor_color, self._project(floor, 0.0))
        bell = self._table.bell
        for radius, color in ((bell.radius + 6, _BELL_RIM), (bell.radius, _BELL_HOLE)):
            pygame.draw.polygon(background, color, self._circle((bell.x, bell.y), radius, 0.0))
        for _, draw in self._parts:
            draw(background)
        return background

    def _build_hose(self) -> pygame.Surface:
        hose = pygame.Surface(WINDOW_SIZE, pygame.SRCALPHA)
        heights = [point.height for point in self._table.ramp.path]
        left, right = (
            [self._camera.project(x, y, z) for (x, y), z in zip(side, heights)]
            for side in self._ramp.sides
        )
        pygame.draw.polygon(hose, _HOSE, [*left, *reversed(right)])
        for side in (left, right):
            pygame.draw.lines(hose, _HOSE_EDGE, False, side, width=3)
        return hose

    def _project(self, points: list[Point], z: float) -> list[Point]:
        return [self._camera.project(x, y, z) for x, y in points]

    def _circle(self, center: Point, radius: float, z: float) -> list[Point]:
        return self._project(_arc_points(center, radius, 0.0, math.tau), z)

    def _draw_wall(self, surface: pygame.Surface, line: Line, face: Color, edge: Color) -> None:
        base = self._project(list(line), 0.0)
        top = self._project(list(line), _PART_HEIGHT)
        pygame.draw.polygon(surface, face, [*base, *reversed(top)])
        pygame.draw.line(surface, edge, *top, width=3)

    def _draw_solid(
        self, surface: pygame.Surface, outline: list[Point], height: float, side: Color, top: Color
    ) -> None:
        for layer in range(_LAYERS):
            pygame.draw.polygon(surface, side, self._project(outline, height * layer / _LAYERS))
        pygame.draw.polygon(surface, top, self._project(outline, height))

    def _draw_bumper(self, surface: pygame.Surface, bumper: Bumper) -> None:
        outline = _arc_points((bumper.x, bumper.y), bumper.radius, 0.0, math.tau)
        self._draw_solid(surface, outline, _BUMPER_HEIGHT, _BUMPER_SIDE, _BUMPER_TOP)

    def _draw_crate(self, crate: Wall) -> None:
        back = crate.ax - _CRATE_DEPTH
        outline = [(crate.ax, crate.ay), (crate.bx, crate.by), (back, crate.by), (back, crate.ay)]
        self._draw_solid(self._screen, outline, _CRATE_HEIGHT, _CRATE_SIDE, _CRATE_TOP)

    def _draw_flipper(self, flipper: Flipper) -> None:
        outline = _capsule(_pivot(flipper), flipper.tip, flipper.config.radius)
        self._draw_solid(self._screen, outline, _PART_HEIGHT, _FLIPPER_SIDE, _FLIPPER_TOP)

    def _draw_plunger(self, plunger: Plunger) -> None:
        left, right = plunger.config.left, plunger.config.right
        head = [(left, 0.0), (right, 0.0), (right, plunger.y), (left, plunger.y)]
        pygame.draw.polygon(self._screen, _PLUNGER, self._project(head, 0.0))

    def _draw_ball(self, ball: Ball, height: float) -> None:
        radius = self._ball_radius
        pygame.draw.polygon(self._screen, _SHADOW, self._circle((ball.x, ball.y), radius, 0.0))
        center = height + radius
        x, y = self._camera.project(ball.x, ball.y, center)
        size = radius * self._camera.scale(ball.y, center)
        pygame.draw.aacircle(self._screen, _BALL, (x, y), size)
        pygame.draw.aacircle(self._screen, _SHINE, (x - size * 0.3, y - size * 0.35), size * 0.25)


def _build_light(radius: int) -> pygame.Surface:
    """Return a white spot that fades to black at the radius."""
    light = pygame.Surface((2 * radius, 2 * radius))
    for ring in range(radius, 0, -1):
        shade = round(255 * (1 - ring / radius))
        pygame.draw.circle(light, (shade, shade, shade), (radius, radius), ring)
    return light


def _pivot(flipper: Flipper) -> Point:
    return flipper.config.pivot_x, flipper.config.pivot_y


def _side(line: Line, point: Point) -> float:
    (ax, ay), (bx, by) = line
    return (bx - ax) * (point[1] - ay) - (by - ay) * (point[0] - ax)


def _wall_lines(wall: Wall | Arc) -> list[Line]:
    if isinstance(wall, Arc):
        points = _arc_points((wall.x, wall.y), wall.radius, wall.start, wall.sweep)
        return list(zip(points, points[1:]))
    return [((wall.ax, wall.ay), (wall.bx, wall.by))]


def _arc_points(center: Point, radius: float, start: float, sweep: float) -> list[Point]:
    angles = [start + sweep * i / _ARC_PIECES for i in range(_ARC_PIECES + 1)]
    return [(center[0] + radius * math.cos(a), center[1] + radius * math.sin(a)) for a in angles]


def _capsule(a: Point, b: Point, radius: float) -> list[Point]:
    angle = math.atan2(b[1] - a[1], b[0] - a[0])
    quarter = math.pi / 2
    return [
        *_arc_points(b, radius, angle - quarter, math.pi),
        *_arc_points(a, radius, angle + quarter, math.pi),
    ]
