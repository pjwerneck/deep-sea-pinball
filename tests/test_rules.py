import dataclasses
import random

import pytest

from pinball.__main__ import run_command
from pinball.physics import (
    BallDrained,
    BallKicked,
    BallLaunched,
    BellEntered,
    BumperHit,
    ChestHit,
    CrateHit,
    CratesCleared,
    Event,
    Lamp,
    OrbitMade,
    PearlHit,
    PearlsLit,
    RampMade,
    SlingshotHit,
    SpinnerTurned,
    World,
)
from pinball.rules import (
    RULES,
    Command,
    Cue,
    EjectBall,
    Game,
    LoadBell,
    NudgeTable,
    Phase,
    PlayCue,
    ResetCrates,
    ServeBall,
    SetCurrent,
    SetKickback,
    SetLamps,
)
from pinball.table import TABLE

BUMPER = BumperHit(0.0, 0.0)
CHEST = ChestHit(0.0, 0.0)
START_MISSION = (CratesCleared(), BellEntered())
SUNLIGHT = (*START_MISSION, OrbitMade(), OrbitMade(), BellEntered())
TWILIGHT = (*START_MISSION, RampMade(), RampMade(), OrbitMade(), BellEntered())
MIDNIGHT = (*START_MISSION, OrbitMade(), RampMade(), CratesCleared(), BellEntered())


def served_game() -> Game:
    game = Game(RULES)
    assert ServeBall() in game.advance([], 0.0)
    return game


def launched_game() -> Game:
    game = served_game()
    game.advance([BallLaunched()], 0.0)
    return game


def play(game: Game, *events: Event) -> list[Command]:
    """Send the events one by one. After a bell shot, wait until the bell is empty."""
    empty_bell = RULES.bell_hold + RULES.eject_gap + 0.01
    commands = []
    for event in events:
        commands += game.advance([event], 0.0)
        if event == BellEntered():
            commands += game.advance([], empty_bell)
    return commands


def nudge(game: Game, times: int) -> list[Command]:
    for _ in range(times):
        game.nudge(1, 0)
    return game.advance([], 0.0)


@pytest.mark.parametrize(
    ("event", "points"),
    [
        (SlingshotHit(0.0, 0.0), 10),
        (BUMPER, 100),
        (SpinnerTurned(), 50),
        (CHEST, 250),
        (PearlHit(0.0, 0.0), 500),
        (CrateHit(0.0, 0.0), 500),
        (OrbitMade(), 1_000),
        (RampMade(), 2_000),
        (CratesCleared(), 5_000),
    ],
)
def test_each_hit_scores_its_points(event, points):
    game = launched_game()
    play(game, event, event)
    assert game.score == 2 * points


def test_ball_save_serves_the_same_ball_again():
    game = launched_game()
    assert game.ball_save_on
    assert game.advance([BallDrained()], 5.0) == [ServeBall()]
    assert game.ball == 1


def test_ball_save_does_not_start_before_the_launch():
    game = served_game()
    game.advance([], 60.0)
    assert not game.ball_save_on
    game.advance([BallLaunched()], 0.0)
    assert game.ball_save_on


def test_a_second_launch_does_not_extend_the_ball_save():
    game = launched_game()
    game.advance([BallDrained()], 9.0)
    game.advance([BallLaunched()], 0.0)
    game.advance([], 1.0)
    assert not game.ball_save_on


def test_the_game_ends_after_the_last_ball():
    game = served_game()
    for ball in (1, 2, 3):
        assert (game.ball, game.over) == (ball, False)
        game.advance([BallLaunched()], 0.0)
        commands = game.advance([BallDrained()], RULES.ball_save)
        assert commands == (
            [PlayCue(Cue.GAME_OVER)] if ball == 3 else [SetKickback(True), ServeBall()]
        )
    assert game.over


def test_the_bell_ejects_the_ball_after_the_hold():
    game = launched_game()
    assert game.advance([BellEntered()], 0.0) == []
    assert game.advance([], RULES.bell_hold / 2) == []
    assert game.advance([], RULES.bell_hold / 2) == [EjectBall()]


def test_two_balls_leave_the_bell_one_after_the_other():
    game = launched_game()
    play(game, *SUNLIGHT)
    game.advance([BellEntered(), BellEntered()], 0.0)
    assert game.advance([], RULES.bell_hold) == [EjectBall()]
    assert game.advance([], RULES.eject_gap) == [EjectBall()]


def test_cleared_crates_come_back_after_the_delay():
    game = launched_game()
    assert ResetCrates() not in game.advance([CratesCleared()], 0.0)
    assert game.advance([], RULES.crate_reset_delay) == [ResetCrates()]


@pytest.mark.parametrize(
    ("earlier", "mission", "points", "next_zone"),
    [
        ((), SUNLIGHT, 5_000 + 2 * 1_000 + 25_000, "Twilight"),
        (SUNLIGHT, TWILIGHT, 2 * (5_000 + 2 * 2_000 + 1_000 + 25_000), "Midnight"),
        (
            SUNLIGHT + TWILIGHT,
            MIDNIGHT,
            3 * (2 * 5_000 + 1_000 + 2_000 + 25_000) + 100_000,
            "Sunlight",
        ),
    ],
)
def test_each_mission_leads_to_the_next_zone(earlier, mission, points, next_zone):
    game = launched_game()
    play(game, *earlier)
    score = game.score
    play(game, *mission)
    assert game.score - score == points
    assert game.zone.name == next_zone
    assert game.phase is Phase.EXPLORE
    assert next_zone in game.notice or "100,000" in game.notice


def test_collected_salvage_starts_multiball():
    game = launched_game()
    commands = play(game, *SUNLIGHT)
    assert commands.count(LoadBell()) == 1
    assert commands.count(EjectBall()) == 3
    game.advance([], RULES.ball_save)
    assert game.advance([BallDrained()], 0.0) == []
    assert game.ball == 1
    assert game.advance([BallDrained()], 0.0) == [SetKickback(True), ServeBall()]
    assert game.ball == 2


@pytest.mark.parametrize("earlier", [(), SUNLIGHT, SUNLIGHT + TWILIGHT])
def test_no_oxygen_fails_the_mission_and_goes_up_one_zone(earlier):
    game = launched_game()
    play(game, *earlier, *START_MISSION)
    zones = [zone.name for zone in RULES.zones]
    expected = zones[max(zones.index(game.zone.name) - 1, 0)]
    assert game.phase is Phase.SALVAGE
    assert PlayCue(Cue.NO_OXYGEN) in game.advance([], RULES.oxygen_tank)
    assert (game.zone.name, game.phase) == (expected, Phase.EXPLORE)
    assert game.oxygen == RULES.oxygen_tank
    assert (game.ball, game.over) == (1, False)


def test_only_the_next_shot_counts():
    game = launched_game()
    play(game, *SUNLIGHT, *START_MISSION, OrbitMade())
    assert game.shots_made == 0
    play(game, RampMade())
    assert game.shots_made == 1


def test_the_lamps_show_the_next_shot():
    game = Game(RULES)
    commands = play(game, BallLaunched(), *SUNLIGHT, *TWILIGHT, *MIDNIGHT)
    lit = [command.lit for command in commands if isinstance(command, SetLamps)]
    names = (
        "CRATES BELL ORBIT ORBIT BELL "
        "CRATES BELL RAMP RAMP ORBIT BELL "
        "CRATES BELL ORBIT RAMP CRATES BELL "
        "CRATES"
    )
    assert lit == [frozenset({Lamp[name]}) for name in names.split()]


def test_oxygen_drains_only_while_a_ball_is_in_play():
    game = served_game()
    game.advance([], 5.0)
    assert game.oxygen == 60.0
    game.advance([BallLaunched()], 0.0)
    game.advance([], 5.0)
    assert game.oxygen == 55.0
    game.advance([BellEntered()], 0.0)
    assert game.advance([], RULES.bell_hold) == [EjectBall()]
    assert game.oxygen == 55.0
    game.advance([], 5.0)
    assert game.oxygen == 50.0


def test_the_ramp_adds_oxygen_up_to_a_full_tank():
    game = launched_game()
    game.advance([], 30.0)
    play(game, RampMade())
    assert game.oxygen == 50.0
    play(game, RampMade())
    assert game.oxygen == 60.0


def test_a_new_zone_starts_with_a_full_tank():
    game = launched_game()
    game.advance([], 50.0)
    play(game, *SUNLIGHT[:-1])
    game.advance([BellEntered()], 0.0)
    assert game.zone.name == "Twilight"
    assert game.oxygen == RULES.oxygen_tank


def test_low_oxygen_sounds_the_alarm_once():
    game = launched_game()
    commands = [command for _ in range(50) for command in game.advance([], 1.0)]
    assert commands.count(PlayCue(Cue.LOW_OXYGEN)) == 1


def test_a_lost_ball_keeps_the_mission_and_fills_the_tank():
    game = launched_game()
    play(game, *SUNLIGHT, *START_MISSION, RampMade())
    game.advance([], RULES.ball_save)
    play(game, BallDrained(), BallDrained())
    assert (game.zone.name, game.phase, game.shots_made) == ("Twilight", Phase.SALVAGE, 1)
    assert game.ball == 2
    assert game.oxygen == RULES.oxygen_tank


def test_the_current_runs_only_in_twilight():
    game, world = Game(RULES), World(TABLE)
    currents = []
    for events in ((BallLaunched(),), SUNLIGHT, TWILIGHT):
        for command in play(game, *events):
            if isinstance(command, SetCurrent):
                run_command(command, world)
        currents.append(world.current)
    assert currents == [0.0, 600.0, 0.0]


def test_an_old_notice_goes_away():
    game = launched_game()
    play(game, *SUNLIGHT)
    game.advance([], RULES.notice_time)
    assert game.notice is None


def test_a_nudge_pushes_the_table():
    game = launched_game()
    game.nudge(-1, 0)
    assert game.advance([], 0.0) == [NudgeTable(-RULES.nudge_speed, 0.0)]


def test_a_nudge_does_nothing_before_the_launch():
    game = served_game()
    assert nudge(game, 10) == []
    assert not game.tilted


def test_one_nudge_too_many_tilts_the_table():
    game = launched_game()
    nudge(game, RULES.nudges_allowed)
    assert not game.tilted
    assert "Careful" in game.notice
    assert PlayCue(Cue.TILT) in nudge(game, 1)
    assert game.tilted


def test_old_nudges_do_not_count_for_the_tilt():
    game = launched_game()
    nudge(game, RULES.nudges_allowed)
    game.advance([], RULES.nudge_window)
    nudge(game, RULES.nudges_allowed)
    assert not game.tilted


def test_a_tilt_stops_the_score_and_the_ball_save_until_the_next_ball():
    game = launched_game()
    nudge(game, RULES.nudges_allowed + 1)
    play(game, BUMPER, CratesCleared())
    assert (game.score, game.phase) == (0, Phase.EXPLORE)
    play(game, BallDrained())
    assert (game.ball, game.tilted) == (2, False)


def test_config_rejects_a_mission_shot_with_no_lamp():
    with pytest.raises(ValueError, match="shots must be from"):
        dataclasses.replace(RULES.zones[0], shots=(BumperHit,))


def test_config_rejects_a_game_with_no_balls():
    with pytest.raises(ValueError, match="balls must be 1 or more, got 0"):
        dataclasses.replace(RULES, balls=0)


def test_a_full_game_runs_from_the_first_plunge_to_game_over():
    rng = random.Random(1)
    world, game = World(TABLE), Game(RULES)
    for step in range(300_000):
        if step % 50 == 0:
            world.left_flipper.pressed = rng.random() < 0.3
            world.right_flipper.pressed = rng.random() < 0.3
            world.plunger.pulled = step // 1000 % 2 == 0
        for command in game.advance(world.step(), TABLE.physics.step):
            if not isinstance(command, PlayCue):
                run_command(command, world)
        if game.over:
            break
    assert game.over
    assert game.ball == RULES.balls
    assert world.balls == []
    assert game.score > 0


def test_the_last_hit_opens_the_chest_and_pays_the_bonus():
    game = launched_game()
    hits = RULES.chest_hits
    play(game, *[CHEST] * (hits - 1))
    assert game.chest_share == pytest.approx((hits - 1) / hits)
    assert game.score == (hits - 1) * RULES.points[ChestHit]
    assert PlayCue(Cue.TREASURE) in play(game, CHEST)
    assert game.chest_share == 1.0
    assert game.score == hits * RULES.points[ChestHit] + RULES.chest_bonus


def test_the_open_chest_counts_no_hits_and_then_closes():
    game = launched_game()
    play(game, *[CHEST] * (RULES.chest_hits + 1))
    game.advance([], RULES.chest_open_time)
    assert game.chest_share == 0.0


def test_all_the_pearls_turn_ball_save_on_again():
    game = launched_game()
    game.advance([], RULES.ball_save)
    assert not game.ball_save_on
    play(game, PearlsLit())
    assert game.ball_save_on
    game.advance([], RULES.pearl_save)
    assert not game.ball_save_on


def test_the_pearls_do_not_shorten_the_ball_save():
    game = launched_game()
    play(game, PearlsLit())
    game.advance([], RULES.ball_save - 0.1)
    assert game.ball_save_on


def test_the_kickback_is_ready_once_for_each_ball():
    game = Game(RULES)
    assert SetKickback(True) in game.advance([], 0.0)
    saved = play(game, BallLaunched(), BallKicked(0.0, 0.0), BallDrained())
    assert ServeBall() in saved and SetKickback(True) not in saved
    game.advance([BallLaunched()], RULES.ball_save)
    lost = play(game, BallDrained())
    assert ServeBall() in lost and SetKickback(True) in lost


def test_a_tilt_turns_the_kickback_off():
    assert SetKickback(False) in nudge(launched_game(), RULES.nudges_allowed + 1)


def test_a_spinner_that_still_turns_after_the_game_scores_nothing():
    game = launched_game()
    while not game.over:
        game.advance([], RULES.ball_save)
        play(game, BallDrained(), *([] if game.over else [BallLaunched()]))
    score = game.score
    play(game, SpinnerTurned())
    assert game.score == score


def test_config_rejects_a_chest_that_needs_no_hits():
    with pytest.raises(ValueError, match="RulesConfig.chest_hits must be 1 or more, got 0"):
        dataclasses.replace(RULES, chest_hits=0)
