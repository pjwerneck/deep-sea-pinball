import dataclasses
import math
import random

import pytest

from pinball.physics import (
    Arc,
    Ball,
    BallDrained,
    BallKicked,
    BallLaunched,
    BellEntered,
    BumperHit,
    ChestHit,
    CrateHit,
    CratesCleared,
    Event,
    OrbitMade,
    PearlHit,
    PearlsLit,
    RampMade,
    SlingshotHit,
    SpinnerTurned,
    TableConfig,
    Wall,
    World,
)
from pinball.table import CHEST, LANE_X, LENGTH, TABLE, WIDTH

RADIUS = TABLE.physics.ball_radius
GRAVITY = TABLE.physics.gravity


EMPTY_TABLE = dataclasses.replace(
    TABLE, walls=(), bumpers=(), slingshots=(), crates=(), pearls=(), chest=()
)


def run(world: World, seconds: float) -> list[Event]:
    steps = round(seconds / TABLE.physics.step)
    return [event for _ in range(steps) for event in world.step()]


def run_until(world: World, kind: type) -> None:
    for _ in range(3000):
        if kind in map(type, world.step()):
            return
    pytest.fail(f"no {kind.__name__} in 3000 steps")


def world_with_ball(ball: Ball, table: TableConfig = TABLE) -> World:
    world = World(table)
    world.balls.append(ball)
    return world


def trapped_ball(side: str = "left", table: TableConfig = TABLE) -> World:
    x = {"left": 150.0, "right": 324.0}[side]
    world = world_with_ball(Ball(x, 260.0, 0.0, 0.0), table)
    getattr(world, f"{side}_flipper").pressed = True
    run(world, 3.0)
    return world


def flip_after(delay: float, side: str = "left", table: TableConfig = TABLE) -> World:
    """Drop a trapped ball down the flipper, then flip."""
    world = trapped_ball(side, table)
    flipper = getattr(world, f"{side}_flipper")
    flipper.pressed = False
    run(world, delay)
    flipper.pressed = True
    return world


def shot_angle(delay: float) -> float:
    world = flip_after(delay)
    run(world, 0.06)
    ball = world.balls[0]
    return math.degrees(math.atan2(ball.vy, ball.vx))


def launch(pull: float) -> World:
    world = World(TABLE)
    world.add_ball()
    world.plunger.pulled = True
    run(world, pull)
    world.plunger.pulled = False
    return world


def random_play(seed: int, seconds: int, balls: int = 1) -> list[tuple[float, float]]:
    rng = random.Random(seed)
    world = World(TABLE)
    world.balls = [Ball(100.0 + 90.0 * index, 450.0, 0.0, 0.0) for index in range(balls - 1)]
    world.add_ball()
    world.kickback_ready = True
    path = []
    for step in range(round(seconds / TABLE.physics.step)):
        if step % 50 == 0:
            world.left_flipper.pressed = rng.random() < 0.3
            world.right_flipper.pressed = rng.random() < 0.3
            world.plunger.pulled = step // 1000 % 2 == 0
        for event in world.step():
            match event:
                case BallDrained() if balls == 1:
                    world.add_ball()
                case BallDrained():
                    world.balls.append(Ball(rng.uniform(100.0, 370.0), 450.0, 0.0, 0.0))
                case BellEntered():
                    world.eject_ball()
                case BallLaunched():
                    world.kickback_ready = True
                case CratesCleared():
                    world.reset_crates()
        path += [(ball.x, ball.y) for ball in world.balls]
    return path


def test_ball_accelerates_down_an_empty_slope():
    world = world_with_ball(Ball(237.0, 1000.0, 0.0, 0.0), EMPTY_TABLE)
    run(world, 1.0)
    ball = world.balls[0]
    assert ball.vy == pytest.approx(-GRAVITY)
    assert ball.y == pytest.approx(1000.0 - GRAVITY / 2, abs=1.0)


@pytest.mark.parametrize(
    "wall",
    [Wall(100.0, 300.0, 400.0, 300.0, 1.0), Arc(237.0, 500.0, 200.0, math.pi, math.pi, 1.0)],
)
def test_ball_gains_no_energy_from_a_fixed_wall(wall):
    table = dataclasses.replace(EMPTY_TABLE, walls=(wall,))
    world = world_with_ball(Ball(237.0, 600.0, 0.0, 0.0), table)
    highest_rebound = 0.0
    for _ in range(20_000):
        world.step()
        ball = world.balls[0]
        if ball.vy > 0:
            highest_rebound = max(highest_rebound, ball.y)
    assert 500.0 < highest_rebound < 601.0


def test_ball_rests_on_a_raised_flipper():
    world = trapped_ball()
    x, y = world.balls[0].x, world.balls[0].y
    run(world, 5.0)
    assert (world.balls[0].x, world.balls[0].y) == pytest.approx((x, y), abs=0.1)


def test_flip_from_a_trap_reaches_the_top_of_the_table():
    world = flip_after(0.4, table=dataclasses.replace(TABLE, bumpers=(), chest=()))
    highest = 0.0
    for _ in range(500):
        world.step()
        highest = max(highest, world.balls[0].y)
    assert highest > LENGTH - RADIUS - 5.0


def test_a_later_flip_sends_the_ball_farther_across():
    early, middle, late = shot_angle(0.24), shot_angle(0.44), shot_angle(0.52)
    assert early > 90.0
    assert early > middle + 10.0 > late + 20.0


def test_a_longer_pull_launches_the_ball_faster():
    speeds = []
    for pull in (0.4, 0.7, 1.0):
        world = launch(pull)
        speeds.append(0.0)
        for _ in range(200):
            world.step()
            speeds[-1] = max(speeds[-1], world.balls[0].vy)
    assert speeds[0] < speeds[1] < speeds[2]


def test_a_full_pull_puts_the_ball_in_the_playfield():
    world = launch(1.0)
    run(world, 0.6)
    assert world.balls[0].x < LANE_X - RADIUS


def test_a_ball_between_the_flippers_drains():
    world = world_with_ball(Ball(237.0, 100.0, 0.0, 0.0))
    assert run(world, 1.0) == [BallDrained()]
    assert world.balls == []


@pytest.mark.parametrize(
    ("seed", "seconds", "balls"), [(1, 150, 1), (2, 150, 1), (3, 150, 1), (4, 150, 1), (5, 60, 3)]
)
def test_balls_never_leave_the_table(seed, seconds, balls):
    for x, y in random_play(seed, seconds, balls):
        assert RADIUS - 0.1 <= x <= WIDTH - RADIUS + 0.1
        assert 0.0 <= y <= LENGTH - RADIUS + 0.1


def test_the_same_inputs_give_the_same_result():
    assert random_play(seed=2, seconds=20) == random_play(seed=2, seconds=20)


def test_config_rejects_a_value_that_is_not_positive():
    with pytest.raises(ValueError, match="PhysicsConfig.gravity must be positive, got -1"):
        dataclasses.replace(TABLE.physics, gravity=-1)


@pytest.mark.parametrize(
    ("side", "delay", "kind"),
    [
        ("left", 0.342, BellEntered),
        ("left", 0.396, BumperHit),
        ("left", 0.426, ChestHit),
        ("left", 0.526, PearlHit),
        ("right", 0.376, ChestHit),
        ("left", 0.467, RampMade),
        ("right", 0.472, OrbitMade),
        ("right", 0.494, CrateHit),
    ],
)
def test_each_shot_has_a_timing_window(side, delay, kind):
    for offset in (-0.004, 0.0, 0.004):
        world = flip_after(delay + offset, side)
        events = [type(event) for event in run(world, 2.5)]
        assert next(event for event in events if event is not SpinnerTurned) is kind


@pytest.mark.parametrize(
    ("ball", "kind", "direction"),
    [
        (Ball(290.0, 1000.0, 0.0, -500.0), BumperHit, (0, 1)),
        (Ball(150.0, 280.0, -500.0, 0.0), SlingshotHit, (1, 0)),
    ],
)
def test_bumpers_and_slingshots_kick_the_ball_away(ball, kind, direction):
    world = world_with_ball(ball)
    run_until(world, kind)
    assert ball.vx * direction[0] + ball.vy * direction[1] > 700.0


def test_crates_fall_and_come_back():
    world = World(TABLE)
    events = []
    for crate in TABLE.crates:
        world.balls = [Ball(80.0, (crate.ay + crate.by) / 2, -600.0, 0.0)]
        events += run(world, 0.1)
    assert [type(event) for event in events] == [CrateHit, CrateHit, CrateHit, CratesCleared]
    assert world.crates_up == [False, False, False]
    world.reset_crates()
    assert world.crates_up == [True, True, True]


def test_the_bell_holds_a_ball_until_it_ejects_it():
    bell = TABLE.bell
    world = world_with_ball(Ball(bell.x, bell.y - 60.0, 0.0, 800.0))
    assert run(world, 1.0) == [BellEntered()]
    assert world.balls == []
    world.eject_ball()
    assert world.held_balls == []
    assert run(world, 0.5) == []
    assert world.balls[0].y < bell.y - bell.radius


@pytest.mark.parametrize("current", [0.0, 600.0])
def test_raised_flippers_catch_a_ball_from_the_bell(current):
    world = world_with_ball(Ball(TABLE.bell.x, TABLE.bell.y, 0.0, 0.0))
    world.current = current
    world.left_flipper.pressed = world.right_flipper.pressed = True
    run_until(world, BellEntered)
    world.eject_ball()
    assert run(world, 5.0) == []
    ball = world.balls[0]
    assert math.hypot(ball.vx, ball.vy) < 15.0


def test_the_gate_lets_the_ball_out_but_not_back_in():
    world = launch(1.0)
    assert run(world, 0.45) == [BallLaunched()]
    world.balls = [Ball(488.0, 890.0, 0.0, -800.0)]
    run(world, 0.5)
    assert world.balls[0].x < LANE_X


@pytest.mark.parametrize("pull", [0.490, 0.495, 0.500])
def test_a_weak_launch_cannot_stop_in_the_gate(pull):
    world = launch(pull)
    launches = run(world, 6.0).count(BallLaunched())
    back_on_plunger = any(ball.x > LANE_X and ball.y < 130.0 for ball in world.balls)
    assert launches == (not back_on_plunger)
    assert all(ball.y < 130.0 for ball in world.balls)


def test_a_launch_does_not_count_as_an_orbit():
    world = launch(1.0)
    assert OrbitMade() not in run(world, 1.0)


def test_the_ramp_returns_the_ball_to_the_left_inlane():
    world = flip_after(0.467)
    run_until(world, RampMade)
    run(world, 0.1)
    ball = world.balls[0]
    assert not ball.on_ramp
    assert 42.0 < ball.x < 80.0
    assert ball.y < 300.0


def test_a_raised_flipper_catches_a_ball_from_the_ramp():
    world = flip_after(0.467)
    run_until(world, RampMade)
    run(world, 5.0)
    ball = world.balls[0]
    assert math.hypot(ball.vx, ball.vy) < 15.0
    assert ball.y > TABLE.left_flipper.pivot_y


def test_a_slow_ball_rolls_back_down_the_ramp():
    world = world_with_ball(Ball(345.0, 515.0, 200.0, 600.0))
    run(world, 0.05)
    assert world.balls[0].on_ramp
    assert RampMade() not in run(world, 0.6)
    assert not world.balls[0].on_ramp
    assert world.balls[0].y < TABLE.ramp.path[0].y


@pytest.mark.parametrize(
    ("ball", "pushed"),
    [
        (Ball(237.0, 600.0, 0.0, 0.0), True),
        (Ball(237.0, 300.0, 0.0, 0.0), False),
        (Ball(61.0, 500.0, 0.0, 0.0, on_ramp=True), False),
        (Ball(494.0, 500.0, 0.0, 0.0), False),
    ],
)
def test_the_current_pushes_only_balls_in_its_area(ball, pushed):
    world = world_with_ball(ball, EMPTY_TABLE)
    world.current = 600.0
    run(world, 0.1)
    assert ball.vx == pytest.approx(60.0 if pushed else 0.0)


def test_a_ball_passes_its_speed_to_another_ball():
    moving, still = Ball(200.0, 700.0, 1000.0, 0.0), Ball(240.0, 700.0, 0.0, 0.0)
    world = world_with_ball(moving, EMPTY_TABLE)
    world.balls.append(still)
    run(world, 0.05)
    assert moving.vx == pytest.approx(50.0, abs=5.0)
    assert still.vx == pytest.approx(950.0, abs=5.0)


def test_two_balls_rest_on_a_raised_flipper():
    world = trapped_ball()
    world.balls.append(Ball(165.0, 260.0, 0.0, 0.0))
    assert run(world, 5.0) == []
    first, second = world.balls
    assert math.hypot(first.vx, first.vy) < 15.0
    assert math.hypot(second.vx, second.vy) < 15.0
    assert math.dist((first.x, first.y), (second.x, second.y)) > 2 * RADIUS - 0.5


def test_the_bell_can_hold_two_balls():
    world = World(TABLE)
    world.load_bell()
    world.load_bell()
    world.eject_ball()
    run(world, 0.7)
    world.eject_ball()
    assert len(world.balls) == 2
    assert world.held_balls == []


def test_a_nudge_pushes_only_balls_on_the_table():
    table_ball, ramp_ball = Ball(237.0, 700.0, 0.0, 0.0), Ball(61.0, 500.0, 0.0, 0.0, on_ramp=True)
    world = world_with_ball(table_ball)
    world.balls.append(ramp_ball)
    world.nudge(-220.0, 0.0)
    assert (table_ball.vx, ramp_ball.vx) == (-220.0, 0.0)


@pytest.mark.parametrize("targets", [(0, 1, 2), (1, 1, 1), (2, 2, 0)])
def test_any_three_hits_light_all_the_pearls_and_make_them_dark_again(targets):
    world = World(TABLE)
    events = []
    for number, target in enumerate(targets):
        assert sum(world.pearls_lit) == number
        pearl = TABLE.pearls[target]
        world.balls = [Ball(430.0, (pearl.ay + pearl.by) / 2, 600.0, 0.0)]
        events += run(world, 0.1)
    assert [type(event) for event in events] == [PearlHit, PearlHit, PearlHit, PearlsLit]
    assert world.pearls_lit == [False, False, False]


def test_a_ball_that_rolls_along_the_wall_lights_no_pearl():
    world = world_with_ball(Ball(LANE_X - RADIUS, 640.0, 0.0, 0.0))
    assert run(world, 0.7) == []
    assert world.balls[0].y < TABLE.pearls[-1].by


def test_a_shot_at_the_chest_bounces_off():
    ball = Ball(290.0, 560.0, 0.0, 1000.0)
    world = world_with_ball(ball)
    run_until(world, ChestHit)
    assert ball.vy < 0


@pytest.mark.parametrize("step", range(8))
def test_a_ball_cannot_stop_behind_the_chest(step):
    xs, ys = zip(*CHEST)
    x = min(xs) + (max(xs) - min(xs)) * step / 7
    ball = Ball(x, max(ys) + RADIUS + 1.0, 0.0, 0.0)
    run(world_with_ball(ball), 2.0)
    assert ball.y < min(ys)


def turns(speed: float) -> int:
    world = world_with_ball(Ball(37.0, 760.0, 0.0, speed), EMPTY_TABLE)
    count = run(world, 6.0).count(SpinnerTurned())
    assert (world.spinner.turn, world.spinner.speed) == (0.0, 0.0)
    return count


def test_a_faster_ball_turns_the_spinner_more_times():
    assert 0 < turns(400.0) < turns(1000.0) < turns(2000.0)


def test_the_spinner_also_turns_for_a_ball_that_comes_down():
    world = world_with_ball(Ball(37.0, 790.0, 0.0, -800.0), EMPTY_TABLE)
    assert SpinnerTurned() in run(world, 1.0)


def test_the_kickback_saves_one_ball():
    world = world_with_ball(Ball(21.0, 290.0, 0.0, 0.0))
    world.kickback_ready = True
    run_until(world, BallKicked)
    assert world.balls[0].vy > 1500.0
    run(world, 0.3)
    assert world.balls[0].x > 42.0 and world.balls[0].y > 400.0
    world.balls = [Ball(21.0, 290.0, 0.0, 0.0)]
    assert run(world, 2.0) == [BallDrained()]
