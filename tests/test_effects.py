import pytest

from pinball.effects import Effects
from pinball.physics import Ball, BallKicked, BallLaunched, BumperHit, ChestHit, RampMade, World
from pinball.rules import RULES, Game, NudgeTable
from pinball.table import TABLE


@pytest.fixture
def effects() -> Effects:
    return Effects(RULES)


def advance(effects: Effects, seconds: float, world: World, game: Game) -> None:
    for _ in range(round(seconds * 100)):
        effects.advance(0.01, world, game)


def test_a_hit_makes_light_and_bubbles_that_go_away(effects):
    effects.show(BumperHit(200.0, 800.0))
    assert effects.particles and effects.flashes
    advance(effects, 1.0, World(TABLE), Game(RULES))
    assert effects.particles == effects.flashes == []


def test_a_nudge_shakes_the_picture_and_stops(effects):
    effects.show(NudgeTable(-220.0, 0.0))
    assert effects.shake[0] < 0
    advance(effects, 1.0, World(TABLE), Game(RULES))
    assert effects.shake == (0, 0)


def test_a_made_shot_starts_a_light_show_that_ends(effects):
    effects.show(RampMade())
    assert effects.light_show
    advance(effects, 1.0, World(TABLE), Game(RULES))
    assert not effects.light_show


def test_the_harpoon_shoots_out_and_goes_back(effects):
    effects.show(BallKicked(21.0, 230.0))
    assert effects.harpoon == 1.0
    advance(effects, 1.0, World(TABLE), Game(RULES))
    assert effects.harpoon == 0.0


def test_the_lid_of_the_chest_follows_the_hits(effects):
    game = Game(RULES)
    game.advance([BallLaunched(), *[ChestHit(290.0, 620.0)] * 3], 0.0)
    advance(effects, 0.05, World(TABLE), game)
    assert 0.0 < effects.chest < 3 / RULES.chest_hits
    advance(effects, 2.0, World(TABLE), game)
    assert effects.chest == pytest.approx(3 / RULES.chest_hits)


@pytest.mark.parametrize(("speed", "leaves_bubbles"), [(2000.0, True), (100.0, False)])
def test_only_a_fast_ball_leaves_bubbles(effects, speed, leaves_bubbles):
    world = World(TABLE)
    world.balls = [Ball(237.0, 500.0, speed, 0.0)]
    advance(effects, 0.2, world, Game(RULES))
    assert bool(effects.particles) == leaves_bubbles


def test_the_needle_follows_the_oxygen(effects):
    game = Game(RULES)
    game.oxygen = 20.0
    advance(effects, 0.1, World(TABLE), game)
    assert 20.0 < effects.oxygen < RULES.oxygen_tank
    advance(effects, 3.0, World(TABLE), game)
    assert effects.oxygen == pytest.approx(20.0, abs=0.1)
