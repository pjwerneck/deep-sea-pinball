import pygame
import pytest

from pinball.effects import Effects
from pinball.physics import Ball, BallDrained, BallLaunched, BumperHit, World
from pinball.render import WINDOW_SIZE, Renderer
from pinball.rules import RULES, Game, NudgeTable
from pinball.table import TABLE


@pytest.fixture
def renderer() -> Renderer:
    pygame.font.init()
    return Renderer(pygame.Surface(WINDOW_SIZE), TABLE, RULES)


def finished_game() -> Game:
    game = Game(RULES)
    while not game.over:
        game.advance([BallLaunched()], 0.0)
        game.advance([BallDrained()], RULES.ball_save)
    return game


def test_every_part_of_the_table_can_be_drawn(renderer):
    world, effects = World(TABLE), Effects()
    world.balls = [Ball(237.0, 700.0, 0.0, 0.0), Ball(61.0, 500.0, 0.0, 0.0, on_ramp=True)]
    world.load_bell()
    effects.show(BumperHit(240.0, 815.0))
    effects.show(NudgeTable(220.0, 0.0))
    renderer.draw(world, Game(RULES), effects, [])


def test_game_over_with_a_score_outside_the_best_five(renderer):
    renderer.draw(World(TABLE), finished_game(), Effects(), [500, 400, 300, 200, 100])
