import pygame
import pytest

from pinball.effects import Effects, Kind, Particle
from pinball.physics import (
    Ball,
    BallDrained,
    BallKicked,
    BallLaunched,
    BumperHit,
    CrateHit,
    Lamp,
    World,
)
from pinball.playfield import CHEST_LAMPS, KICKBACK_LAMP
from pinball.projection import Camera
from pinball.render import CAMERA, WINDOW_SIZE, Renderer, fit_window
from pinball.rules import RULES, Cue, Game, NudgeTable, Phase, PlayCue
from pinball.table import TABLE


@pytest.fixture(scope="module")
def screen() -> pygame.Surface:
    return pygame.Surface(WINDOW_SIZE)


@pytest.fixture(scope="module")
def renderer(screen) -> Renderer:
    pygame.font.init()
    return Renderer(screen, TABLE, RULES)


def finished_game() -> Game:
    game = Game(RULES)
    while not game.over:
        game.advance([BallLaunched()], 0.0)
        game.advance([BallDrained()], RULES.ball_save)
    return game


def brightness(screen: pygame.Surface, x: float, y: float, z: float) -> float:
    spot = pygame.Rect(0, 0, 9, 9)
    spot.center = Camera(CAMERA).project(x, y, z)
    return sum(pygame.transform.average_color(screen, spot)[:3]) / 3


@pytest.mark.parametrize("zone", range(len(RULES.zones)))
def test_every_part_of_the_table_can_be_drawn(renderer, zone):
    world, game, effects = World(TABLE), Game(RULES), Effects(RULES)
    game._go_to(zone, Phase.SALVAGE)
    world.balls = [Ball(237.0, 700.0, 0.0, 0.0), Ball(61.0, 500.0, 0.0, 0.0, on_ramp=True)]
    world.load_bell()
    world.lit_lamps = frozenset(Lamp)
    world.current = RULES.zones[zone].current
    for item in (BumperHit(240.0, 850.0), CrateHit(44.0, 580.0), NudgeTable(220.0, 0.0)):
        effects.show(item)
    effects.advance(0.01, world, game)
    renderer.draw(world, game, effects, [])


@pytest.mark.parametrize("zone", range(len(RULES.zones)))
def test_the_ball_is_bright_in_every_zone(renderer, screen, zone):
    world, game = World(TABLE), Game(RULES)
    game._go_to(zone, Phase.EXPLORE)
    world.balls = [Ball(300.0, 600.0, 0.0, 0.0)]
    renderer.draw(world, game, Effects(RULES), [])
    assert brightness(screen, 300.0, 600.0, 15.0) > 150


def test_a_bumper_lights_up_when_the_ball_hits_it(renderer, screen):
    world, game, effects = World(TABLE), Game(RULES), Effects(RULES)
    bumper = TABLE.bumpers[0]
    renderer.draw(world, game, effects, [])
    before = brightness(screen, bumper.x, bumper.y, 38.0)
    effects.show(BumperHit(bumper.x, bumper.y - bumper.radius - TABLE.physics.ball_radius))
    renderer.draw(world, game, effects, [])
    assert brightness(screen, bumper.x, bumper.y, 38.0) > before + 30


def test_a_lit_bumper_stays_lit_in_front_of_the_ball(renderer, screen):
    world, effects, bumper = World(TABLE), Effects(RULES), TABLE.bumpers[2]
    behind = bumper.x, bumper.y + bumper.radius + TABLE.physics.ball_radius
    effects.show(BumperHit(*behind))
    levels = []
    for world.balls in ([], [Ball(*behind, 0.0, 0.0)]):
        renderer.draw(world, Game(RULES), effects, [])
        levels.append(brightness(screen, bumper.x, bumper.y, 38.0))
    assert levels[1] == pytest.approx(levels[0], abs=1)


@pytest.mark.parametrize(
    "spot",
    [
        (20.0, 712.0),
        (43.5, 580.0),
        (494.0, 113.5),
        (494.0, 600.0),
        (460.0, 545.0),
        (41.0, 198.0),
        (437.0, 198.0),
    ],
)
def test_a_ball_changes_the_picture_only_around_itself(renderer, screen, spot):
    world = World(TABLE)
    renderer.draw(world, Game(RULES), Effects(RULES), [])
    before = screen.copy()
    world.balls = [Ball(*spot, 0.0, 0.0)]
    renderer.draw(world, Game(RULES), Effects(RULES), [])
    around = pygame.Rect(0, 0, 110, 110)
    around.center = Camera(CAMERA).project(*spot, TABLE.physics.ball_radius)
    for picture in (before, screen):
        picture.fill((0, 0, 0), around)
    same = pygame.mask.from_threshold(screen, (0, 0, 0), (60, 60, 60, 255), before)
    assert same.count() > WINDOW_SIZE[0] * WINDOW_SIZE[1] - 15


@pytest.mark.parametrize("y", [-20.0, 1067.0])
@pytest.mark.parametrize("radius", [1.5, 5.0])
def test_the_largest_and_smallest_bubbles_can_be_drawn(renderer, y, radius):
    effects = Effects(RULES)
    effects.particles = [Particle(Kind.BUBBLE, 237.0, y, 110.0, 0.0, 0.0, 0.0, radius, 1.0)]
    renderer.draw(World(TABLE), Game(RULES), effects, [])


@pytest.mark.parametrize(
    ("desktop", "size"),
    [
        ((1920, 1080), (1280, 960)),
        ((3840, 2160), (1280, 960)),
        ((1366, 768), (921, 691)),
        ((1000, 2000), (900, 675)),
    ],
)
def test_the_window_fits_on_the_desktop(desktop, size):
    assert fit_window(desktop) == size


def test_tilt_can_be_drawn(renderer):
    game = Game(RULES)
    game.tilted = True
    renderer.draw(World(TABLE), game, Effects(RULES), [])


def test_game_over_with_a_score_outside_the_best_five(renderer):
    renderer.draw(World(TABLE), finished_game(), Effects(RULES), [500, 400, 300, 200, 100])


def test_a_lit_pearl_is_brighter_than_a_dark_one(renderer, screen):
    world, pearl = World(TABLE), TABLE.pearls[1]
    spot = pearl.ax + 3.0, (pearl.ay + pearl.by) / 2, 18.0
    renderer.draw(world, Game(RULES), Effects(RULES), [])
    before = brightness(screen, *spot)
    world.pearls_lit[1] = True
    renderer.draw(world, Game(RULES), Effects(RULES), [])
    assert brightness(screen, *spot) > before + 50


def test_the_kickback_lamp_shows_if_the_harpoon_is_ready(renderer, screen):
    world, levels = World(TABLE), []
    for world.kickback_ready in (False, True):
        renderer.draw(world, Game(RULES), Effects(RULES), [])
        levels.append(brightness(screen, *KICKBACK_LAMP, 0.0))
    assert levels[1] > levels[0] + 50


@pytest.mark.parametrize("step", range(11))
def test_the_moving_parts_can_be_drawn_in_every_position(renderer, step):
    world, effects = World(TABLE), Effects(RULES)
    world.spinner.turn = step / 11
    effects.show(BallKicked(21.0, 230.0))
    effects.show(PlayCue(Cue.TREASURE))
    effects.advance(0.04 * step, world, Game(RULES))
    effects.chest = step / 10
    renderer.draw(world, Game(RULES), effects, [])


def test_the_chest_has_a_lamp_for_each_hit():
    assert len(CHEST_LAMPS) == RULES.chest_hits
