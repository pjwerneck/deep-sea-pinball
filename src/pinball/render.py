"""Puts the picture of the game together from sprites that are made once."""

import math
import random
from collections.abc import Callable

import pygame

from pinball.canvas import Canvas, blur, gradient, lay_flat
from pinball.effects import Effects, Kind
from pinball.mesh import Color, Point, Sprite
from pinball.panel import Panel
from pinball.parts import (
    FLOODLIGHT_HEIGHT,
    FLOODLIGHTS,
    BallArt,
    ChestArt,
    Fixture,
    FlipperArt,
    HarpoonArt,
    Line,
    PlungerArt,
    SpinnerArt,
    build_apron,
    build_bell,
    build_bumper_light,
    build_crate,
    build_fixed_parts,
    build_hose,
    build_hull,
    build_pearl,
    shadow_outlines,
)
from pinball.physics import Ball, Bumper, Flipper, Lamp, Ramp, TableConfig, World
from pinball.playfield import (
    BALL_SAVE_LAMP,
    CHEST_LAMPS,
    KICKBACK_LAMP,
    LAMP_COLORS,
    PALETTES,
    ZONE_COLORS,
    ZONE_LAMPS,
    PlayfieldPainter,
    paint_arrow,
    paint_ball_save_lamp,
    paint_chest_lamp,
    paint_kickback_lamp,
    paint_zone_lamp,
)
from pinball.projection import Camera, CameraConfig
from pinball.rules import Game, RulesConfig, ZoneConfig
from pinball.table import CHEST_CENTER, LENGTH, WIDTH

WINDOW_SIZE = (1280, 960)
TABLE_AREA = pygame.Rect(0, 0, 852, 960)
_DESKTOP_SHARE = 0.9
"""The rest of the desktop is for the title bar and the system panels."""
CAMERA = CameraConfig(
    target=(WIDTH / 2, LENGTH / 2),
    distance=2000.0,
    tilt=math.radians(50),
    focal=2130.0,
    screen_center=(426.0, 414.0),
)

_BACKDROP = ((26, 66, 92), (16, 42, 68), (8, 22, 42), (4, 10, 22))
_EDGE = (4, 10, 20)
_WARM = (255, 226, 170)
_FLASH_COLORS = {
    Kind.BUBBLE: (150, 62, 138),
    Kind.SPLINTER: (170, 104, 40),
    Kind.COIN: (150, 110, 30),
}
_BALL_SAVE = (255, 84, 50)
_KICKBACK = (170, 255, 70)
_GOLD = (255, 200, 70)
_PEARL = (214, 190, 255)
_AMBIENT_LIGHT = (40, 46, 72)
_ROOM_LIGHT = (214, 218, 226)
_SHADOW_SHIFT = (0.54, -0.36)
"""Shift of a shadow on the floor for each millimeter of height."""

_BUBBLE_SIZES = range(2, 15)
_SOLID_TURNS = 8
_BLINK = 0.11
_PULSE_TIME = 0.9

_STREAK_LENGTH = 64
_STREAK_ROWS = 9
_STREAKS_PER_ROW = 4


def fit_window(desktop: tuple[int, int]) -> tuple[int, int]:
    """Return the window size. It is smaller than the picture if the desktop is too small."""
    shares = [_DESKTOP_SHARE * room / size for room, size in zip(desktop, WINDOW_SIZE)]
    scale = min(1.0, *shares)
    return int(WINDOW_SIZE[0] * scale), int(WINDOW_SIZE[1] * scale)


class Light:
    """A soft spot of light, in steps of strength."""

    _STEPS = 10

    def __init__(self, radius: int, color: Color) -> None:
        large = pygame.Surface((2 * radius, 2 * radius))
        for ring in range(radius, 0, -1):
            share = (1 - ring / radius) ** 2
            pygame.draw.circle(large, [round(c * share) for c in color], (radius, radius), ring)
        # The floor is tilted, so a round spot on it looks flatter.
        spot = pygame.transform.smoothscale(large, (2 * radius, round(1.6 * radius)))
        self._spots = []
        for step in range(self._STEPS + 1):
            shade = round(255 * step / self._STEPS)
            picture = spot.copy()
            picture.fill((shade, shade, shade), special_flags=pygame.BLEND_RGB_MULT)
            self._spots.append(picture)

    def add(self, target: pygame.Surface, center: Point, strength: float) -> None:
        spot = self._spots[round(strength * self._STEPS)]
        target.blit(spot, spot.get_rect(center=center), special_flags=pygame.BLEND_RGB_ADD)


class Renderer:
    def __init__(self, screen: pygame.Surface, table: TableConfig, rules: RulesConfig) -> None:
        self._screen = screen
        self._view = screen.subsurface(TABLE_AREA)
        self._table = table
        self._zones = rules.zones
        self._camera = Camera(CAMERA)
        self._ball_radius = table.physics.ball_radius
        ramp = Ramp(table.ramp)
        self._parts = build_fixed_parts(self._camera, table, ramp)
        self._bumper_lights = [build_bumper_light(self._camera, b) for b in table.bumpers]
        self._crates = [build_crate(self._camera, crate) for crate in table.crates]
        self._bell_hole, self._bell_rim = build_bell(self._camera, table.bell)
        self._hose = build_hose(self._camera, ramp)
        self._pearls = [
            {lit: build_pearl(self._camera, pearl, lit) for lit in (False, True)}
            for pearl in table.pearls
        ]
        self._chest = ChestArt(self._camera)
        self._spinner = SpinnerArt(self._camera, table.spinner)
        self._harpoon = HarpoonArt(self._camera, KICKBACK_LAMP[0])
        self._apron = build_apron(self._camera)
        self._plunger = PlungerArt(self._camera, table.plunger)
        self._left_flipper = FlipperArt(self._camera, table.left_flipper)
        self._right_flipper = FlipperArt(self._camera, table.right_flipper)
        self._ball = BallArt(self._camera)
        self._bubbles = {size: _build_bubble(size) for size in _BUBBLE_SIZES}
        self._solids = {Kind.SPLINTER: _build_splinters(), Kind.COIN: _build_coins()}
        self._streak = _build_streak()
        self._panel = Panel(rules)
        self._backgrounds = self._build_backgrounds(ramp)

        self._lamps = {
            lamp: self._build_lamp(
                lambda canvas, lamp=lamp: paint_arrow(canvas, table.lamps[lamp], LAMP_COLORS[lamp])
            )
            for lamp in table.lamps
        }
        self._zone_lamps = [
            self._build_lamp(lambda canvas, n=n: paint_zone_lamp(canvas, n, ZONE_COLORS[n]))
            for n in range(len(rules.zones))
        ]
        self._ball_save_lamp = self._build_lamp(
            lambda canvas: paint_ball_save_lamp(canvas, _BALL_SAVE)
        )
        self._kickback_lamp = self._build_lamp(
            lambda canvas: paint_kickback_lamp(canvas, _KICKBACK)
        )
        self._chest_lamps = [
            self._build_lamp(lambda canvas, n=n: paint_chest_lamp(canvas, n, _GOLD))
            for n in range(len(CHEST_LAMPS))
        ]
        self._kickback_light = Light(46, _KICKBACK)
        self._pearl_light = Light(48, _PEARL)
        self._gold_light = Light(110, _GOLD)
        self._lamp_lights = {lamp: Light(95, color) for lamp, color in LAMP_COLORS.items()}
        self._zone_lights = [Light(60, color) for color in ZONE_COLORS]
        self._ball_save_light = Light(70, _BALL_SAVE)
        self._flash_lights = {kind: Light(120, color) for kind, color in _FLASH_COLORS.items()}
        self._search_light = Light(240, (255, 250, 236))
        self._light_map = pygame.Surface(TABLE_AREA.size)

    def draw(self, world: World, game: Game, effects: Effects, scores: list[int]) -> None:
        self._draw_background(game.zone, effects)
        lit_lamps = self._find_lit_lamps(world, game, effects)
        self._draw_lamps(lit_lamps, world, game)
        if world.current:
            self._draw_current(world.current, game.time)
        self._draw_table(world, effects)
        self._draw_particles(effects)
        share = effects.last_zone_share
        darkness = game.zone.dark * (1 - share) + effects.last_zone.dark * share
        if darkness:
            self._draw_darkness(world, effects, lit_lamps, darkness)
        self._draw_lights(lit_lamps, world, game, effects)
        self._shift_table(effects.shake)
        self._panel.draw(self._screen, game, effects, scores)

    def _draw_background(self, zone: ZoneConfig, effects: Effects) -> None:
        self._screen.blit(self._backgrounds[zone.name], (0, 0))
        if effects.last_zone_share > 0:
            last = self._backgrounds[effects.last_zone.name]
            last.set_alpha(round(255 * effects.last_zone_share))
            self._view.blit(last, (0, 0))
            last.set_alpha(None)

    @staticmethod
    def _find_lit_lamps(world: World, game: Game, effects: Effects) -> frozenset[Lamp]:
        if not effects.light_show:
            return world.lit_lamps
        # Every second lamp is on, and then the other ones.
        phase = int(game.time / _BLINK) % 2
        return frozenset(lamp for number, lamp in enumerate(Lamp) if number % 2 == phase)

    def _draw_lamps(self, lit: frozenset[Lamp], world: World, game: Game) -> None:
        for lamp in lit:
            self._lamps[lamp].draw(self._view)
        self._zone_lamps[self._zones.index(game.zone)].draw(self._view)
        if game.ball_save_on:
            self._ball_save_lamp.draw(self._view)
        if world.kickback_ready:
            self._kickback_lamp.draw(self._view)
        for lamp in self._chest_lamps[: round(game.chest_share * len(self._chest_lamps))]:
            lamp.draw(self._view)

    def _draw_lights(
        self, lit: frozenset[Lamp], world: World, game: Game, effects: Effects
    ) -> None:
        pulse = 0.65 + 0.35 * math.sin(math.tau * game.time / _PULSE_TIME)
        for lamp in lit:
            config = self._table.lamps[lamp]
            self._lamp_lights[lamp].add(self._view, self._floor(config.x, config.y), pulse)
        zone = self._zones.index(game.zone)
        self._zone_lights[zone].add(self._view, self._floor(*ZONE_LAMPS[zone]), 0.7)
        if game.ball_save_on:
            self._ball_save_light.add(self._view, self._floor(*BALL_SAVE_LAMP), pulse)
        if world.kickback_ready:
            self._kickback_light.add(self._view, self._floor(*KICKBACK_LAMP), 0.6)
        for pearl, is_lit in zip(self._table.pearls, world.pearls_lit):
            if is_lit:
                center = self._camera.project(pearl.ax, (pearl.ay + pearl.by) / 2, 18.0)
                self._pearl_light.add(self._view, center, 0.8)
        chest = self._camera.project(*CHEST_CENTER, 20.0)
        self._gold_light.add(self._view, chest, effects.chest**2 * 0.9)
        for flash in effects.flashes:
            light = self._flash_lights[flash.kind]
            light.add(self._view, self._floor(flash.x, flash.y), flash.strength)

    def _draw_table(self, world: World, effects: Effects) -> None:
        for ball in world.balls:
            self._draw_ball_shadow(world, ball)
        self._plunger.sprite(world.plunger.y).draw(self._view)
        self._harpoon.sprite(effects.harpoon).draw(self._view)
        parts = self._spinner.part(world.spinner.turn), self._chest.part(effects.chest)
        for part in parts:
            part.sprite.draw(self._view)
        if world.held_balls:
            bell = self._table.bell
            self._draw_ball(bell.x, bell.y, -self._ball_radius)
            self._bell_rim.draw(self._view)
        flippers = (
            (world.left_flipper, self._left_flipper.sprite(world.left_flipper)),
            (world.right_flipper, self._right_flipper.sprite(world.right_flipper)),
        )
        fixtures = self._find_fixtures(world, effects)
        fixtures |= {flipper.config: sprite for flipper, sprite in flippers}
        for sprite in fixtures.values():
            sprite.draw(self._view)
        balls = sorted(world.balls, key=lambda ball: ball.y, reverse=True)
        for ball in balls:
            if ball.on_ramp:
                continue
            self._draw_ball(ball.x, ball.y, 0.0)
            for part in (*self._parts, *parts):
                if any(self._hides(line, ball) for line in part.lines):
                    part.sprite.draw(self._view)
                    for fixture in part.in_front:
                        if fixture in fixtures:
                            fixtures[fixture].draw(self._view)
            for flipper, sprite in flippers:
                if self._is_behind((_pivot(flipper), flipper.tip), ball):
                    sprite.draw(self._view)
        self._apron.draw(self._view)
        self._hose.back.draw(self._view)
        for ball in balls:
            if ball.on_ramp:
                self._draw_ball(ball.x, ball.y, world.ramp.height(ball.x, ball.y))
        self._hose.front.draw(self._view)

    def _find_fixtures(self, world: World, effects: Effects) -> dict[Fixture, Sprite]:
        """Return the pearls, the crates that stand and the bumpers that are lit, far to near."""
        table = self._table
        pearls = zip(table.pearls, self._pearls, world.pearls_lit)
        crates = zip(table.crates, self._crates, world.crates_up)
        return {
            **{pearl: sprites[lit] for pearl, sprites, lit in reversed(list(pearls))},
            **{crate: sprite for crate, sprite, up in reversed(list(crates)) if up},
            **{
                bumper: sprite
                for bumper, sprite in zip(table.bumpers, self._bumper_lights)
                if self._is_lit(bumper, effects)
            },
        }

    def _is_lit(self, bumper: Bumper, effects: Effects) -> bool:
        reach = bumper.radius + self._ball_radius + 1
        return any(
            math.dist((flash.x, flash.y), (bumper.x, bumper.y)) < reach for flash in effects.flashes
        )

    def _draw_ball(self, x: float, y: float, height: float) -> None:
        center = height + self._ball_radius
        diameter = 2 * self._ball_radius * self._camera.scale(y, center)
        self._ball.draw(self._view, self._camera.project(x, y, center), diameter)

    def _draw_ball_shadow(self, world: World, ball: Ball) -> None:
        """Draw the shadow on the surface that carries the ball."""
        height = world.ramp.height(ball.x, ball.y) if ball.on_ramp else 0.0
        reach = self._ball_radius * 0.6
        x, y = ball.x + _SHADOW_SHIFT[0] * reach, ball.y + _SHADOW_SHIFT[1] * reach
        diameter = 2 * self._ball_radius * self._camera.scale(y, height)
        self._ball.draw_shadow(self._view, self._camera.project(x, y, height), diameter)

    def _draw_particles(self, effects: Effects) -> None:
        for particle in effects.particles:
            center = self._camera.project(particle.x, particle.y, particle.z)
            if particle.kind is Kind.BUBBLE:
                size = 2 * particle.radius * self._camera.scale(particle.y, particle.z)
                image = self._bubbles[round(size)]
            else:
                image = self._solids[particle.kind][int(particle.time_left * 20) % _SOLID_TURNS]
            self._view.blit(
                image, image.get_rect(center=center), special_flags=pygame.BLEND_PREMULTIPLIED
            )

    def _shift_table(self, offset: tuple[int, int]) -> None:
        if offset == (0, 0):
            return
        picture = self._view.copy()
        self._view.fill(_EDGE)
        self._view.blit(picture, offset)

    def _draw_current(self, acceleration: float, time: float) -> None:
        """Draw streaks that move with the current."""
        area = self._table.current_area
        room = area.right - area.left - _STREAK_LENGTH
        for row in range(_STREAK_ROWS):
            y = area.bottom + (area.top - area.bottom) * (row + 0.5) / _STREAK_ROWS
            for column in range(_STREAKS_PER_ROW):
                start = room * (column / _STREAKS_PER_ROW + row * 0.37)
                x = area.left + (start + acceleration * (0.25 + 0.03 * (row % 3)) * time) % room
                self._view.blit(
                    self._streak, self._floor(x, y), special_flags=pygame.BLEND_PREMULTIPLIED
                )

    def _draw_darkness(
        self, world: World, effects: Effects, lit: frozenset[Lamp], strength: float
    ) -> None:
        """Dim the table, except around the balls, the lit lamps and the flashes."""
        self._light_map.fill([round(255 - (255 - c) * strength) for c in _AMBIENT_LIGHT])
        for ball in world.balls:
            height = world.ramp.height(ball.x, ball.y) if ball.on_ramp else 0.0
            center = self._camera.project(ball.x, ball.y, height)
            self._search_light.add(self._light_map, center, 1.0)
        for ball in world.held_balls:
            self._search_light.add(self._light_map, self._floor(ball.x, ball.y), 1.0)
        for name in lit:
            lamp = self._table.lamps[name]
            self._search_light.add(self._light_map, self._floor(lamp.x, lamp.y), 0.8)
        for flash in effects.flashes:
            center = self._floor(flash.x, flash.y)
            self._search_light.add(self._light_map, center, flash.strength)
        self._view.blit(self._light_map, (0, 0), special_flags=pygame.BLEND_RGB_MULT)

    def _floor(self, x: float, y: float) -> Point:
        return self._camera.project(x, y, 0.0)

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

    def _build_lamp(self, paint: Callable[[Canvas], None]) -> Sprite:
        canvas = Canvas(0.0, WIDTH, 0.0, LENGTH)
        paint(canvas)
        sprite = lay_flat(canvas, self._camera, 0.0)
        area = sprite.image.get_bounding_rect()
        x, y = sprite.position
        return Sprite(sprite.image.subsurface(area).copy(), (x + area.x, y + area.y))

    def _build_backgrounds(self, ramp: Ramp) -> dict[str, pygame.Surface]:
        painter = PlayfieldPainter(self._table)
        shadows = self._build_shadows(ramp)
        hull = build_hull(self._camera)
        backdrop = _build_backdrop()
        pictures = {}
        for zone in self._zones:
            picture = pygame.Surface(WINDOW_SIZE)
            picture.blit(backdrop, (0, 0))
            floor = painter.paint(PALETTES[zone.name])
            floor.add(shadows, pygame.BLEND_PREMULTIPLIED)
            lay_flat(floor, self._camera, 0.0).draw(picture)
            self._bell_hole.draw(picture)
            self._bell_rim.draw(picture)
            for sprite in hull:
                sprite.draw(picture)
            for part in self._parts:
                part.sprite.draw(picture)
            if not zone.dark:
                self._light_room(picture)
            self._panel.paint_background(picture)
            pictures[zone.name] = picture.convert(self._screen)
        return pictures

    def _build_shadows(self, ramp: Ramp) -> Canvas:
        shadows = Canvas(0.0, WIDTH, 0.0, LENGTH)
        for outline, low, high in shadow_outlines(self._table, ramp):
            for step in range(7):
                height = low + (high - low) * step / 6
                shift_x, shift_y = (height * shift for shift in _SHADOW_SHIFT)
                # The shadow of a high part is weaker, because light comes in below the part.
                shade = (0, 3, 10, 150 if low == 0 else 70)
                shadows.polygon([(x + shift_x, y + shift_y) for x, y in outline], shade)
        return shadows.blurred(3.0)

    def _light_room(self, picture: pygame.Surface) -> None:
        """Darken the corners and add the light of the two lamps on the frame."""
        light_map = pygame.Surface(TABLE_AREA.size)
        light_map.fill(_ROOM_LIGHT)
        Light(620, (110, 104, 90)).add(light_map, self._floor(WIDTH / 2, LENGTH * 0.52), 1.0)
        picture.blit(light_map, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        glow, halo = Light(300, (74, 66, 48)), Light(70, _WARM)
        for x, y in FLOODLIGHTS:
            center = self._camera.project(x, y, FLOODLIGHT_HEIGHT)
            glow.add(picture, center, 1.0)
            halo.add(picture, center, 0.8)


def _build_backdrop() -> pygame.Surface:
    """Return the dim water around the table."""
    width, height = TABLE_AREA.size
    picture = pygame.Surface(WINDOW_SIZE)
    picture.blit(gradient(WINDOW_SIZE, _BACKDROP), (0, 0))
    beams = pygame.Surface(WINDOW_SIZE)
    for x, spread in ((-10, 60), (70, 40), (150, 70), (700, 60), (790, 50)):
        ends = [(x - spread - 120, height), (x + spread - 90, height)]
        pygame.draw.polygon(beams, (20, 42, 50), [(x, -20), (x + 26, -20), *reversed(ends)])
    picture.blit(blur(beams, 14), (0, 0), special_flags=pygame.BLEND_RGB_ADD)
    rng = random.Random(6)
    for layer, color in enumerate(((10, 30, 52), (6, 18, 34))):
        weeds = pygame.Surface(WINDOW_SIZE, pygame.SRCALPHA)
        for _ in range(26):
            root, length = rng.uniform(-20, width + 20), rng.uniform(260, 640) - 130 * layer
            phase = rng.uniform(0, math.tau)
            for step in range(90):
                share = step / 90
                x = root + (8 + 26 * share) * math.sin(share * length / 70 + phase)
                size = (9 + 3 * layer) * (1 - share) + 2
                pygame.draw.circle(weeds, color, (x, height - share * length), size)
        weeds = blur(weeds, 5 - 3 * layer)
        picture.blit(weeds, (0, 0), special_flags=pygame.BLEND_PREMULTIPLIED)
    for _ in range(70):
        spot = rng.uniform(0, width), rng.uniform(0, height)
        pygame.draw.aacircle(picture, (44, 88, 110), spot, rng.uniform(1.5, 5), width=1)
    return picture


def _build_bubble(size: int) -> pygame.Surface:
    large = pygame.Surface((96, 96), pygame.SRCALPHA)
    pygame.draw.circle(large, (30, 60, 70, 60), (48, 48), 46)
    pygame.draw.circle(large, (150, 215, 235, 215), (48, 48), 46, 9)
    pygame.draw.circle(large, (255, 255, 255, 255), (33, 31), 10)
    return pygame.transform.smoothscale(large, (size, size))


def _build_splinters() -> list[pygame.Surface]:
    large = pygame.Surface((80, 80), pygame.SRCALPHA)
    pygame.draw.polygon(large, (92, 54, 28), [(6, 30), (70, 24), (76, 44), (10, 50)])
    pygame.draw.polygon(large, (226, 166, 98), [(12, 34), (66, 29), (70, 39), (14, 44)])
    return [
        pygame.transform.rotozoom(large, 360 * turn / _SOLID_TURNS, 0.17)
        for turn in range(_SOLID_TURNS)
    ]


def _build_coins() -> list[pygame.Surface]:
    """Return a coin that turns around its upright axis."""
    large = pygame.Surface((90, 90), pygame.SRCALPHA)
    for radius, color in (
        (44, (140, 84, 16)),
        (39, (255, 210, 80)),
        (29, (226, 156, 40)),
        (24, (255, 224, 120)),
    ):
        pygame.draw.circle(large, color, (45, 45), radius)
    widths = [
        max(round(10 * abs(math.cos(math.pi * turn / _SOLID_TURNS))), 2)
        for turn in range(_SOLID_TURNS)
    ]
    return [pygame.transform.smoothscale(large, (width, 10)) for width in widths]


def _build_streak() -> pygame.Surface:
    """Return a line of light that fades at both ends."""
    streak = pygame.Surface((_STREAK_LENGTH, 3), pygame.SRCALPHA)
    for x in range(_STREAK_LENGTH):
        shade = 0.55 * math.sin(math.pi * x / _STREAK_LENGTH) ** 2
        for y, share in enumerate((0.4, 1.0, 0.4)):
            level = shade * share
            color = [round(c * level) for c in (150, 200, 255)]
            streak.set_at((x, y), (*color, round(255 * level)))
    return streak


def _pivot(flipper: Flipper) -> Point:
    return flipper.config.pivot_x, flipper.config.pivot_y


def _side(line: Line, point: Point) -> float:
    (ax, ay), (bx, by) = line
    return (bx - ax) * (point[1] - ay) - (by - ay) * (point[0] - ax)
