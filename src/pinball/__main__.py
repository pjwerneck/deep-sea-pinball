from pathlib import Path

import pygame

from pinball.effects import Effects
from pinball.highscores import add_score, load_scores
from pinball.physics import World
from pinball.render import WINDOW_SIZE, Renderer, fit_window
from pinball.rules import (
    RULES,
    Command,
    Cue,
    EjectBall,
    Game,
    LoadBell,
    NudgeTable,
    PlayCue,
    ResetCrates,
    ServeBall,
    SetCurrent,
    SetKickback,
    SetLamps,
)
from pinball.sound import SAMPLE_RATE, Sounds
from pinball.table import TABLE

# The keys are read once per frame, so a higher rate gives finer flipper timing.
FRAME_RATE = 120
LONGEST_FRAME = 0.05

FLIPPER_KEYS = (pygame.K_LSHIFT, pygame.K_RSHIFT)
NUDGE_KEYS = {pygame.K_z: (-1, 0), pygame.K_x: (1, 0), pygame.K_UP: (0, 1)}


def main() -> None:
    pygame.mixer.init(SAMPLE_RATE, size=-16, channels=1, buffer=256, allowedchanges=0)
    pygame.init()
    window = pygame.display.set_mode(
        fit_window(pygame.display.get_desktop_sizes()[0]), pygame.SCALED
    )
    screen = window if window.size == WINDOW_SIZE else pygame.Surface(WINDOW_SIZE)
    pygame.display.set_caption("Deep-Sea Salvage")
    clock = pygame.time.Clock()
    renderer = Renderer(screen, TABLE, RULES)
    sounds, effects = Sounds(), Effects(RULES)
    score_file = Path(pygame.system.get_pref_path("pinball", "deep-sea-salvage")) / "scores.json"
    scores = load_scores(score_file)
    world, game = World(TABLE), Game(RULES)
    pending = 0.0

    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                return
            if event.type != pygame.KEYDOWN:
                continue
            if event.key == pygame.K_ESCAPE:
                pygame.quit()
                return
            if event.key == pygame.K_SPACE and game.over:
                world, game = World(TABLE), Game(RULES)
            elif event.key in NUDGE_KEYS:
                game.nudge(*NUDGE_KEYS[event.key])
            elif event.key in FLIPPER_KEYS and not game.tilted:
                sounds.play(Cue.FLIPPER)

        keys = pygame.key.get_pressed()
        world.left_flipper.pressed = keys[pygame.K_LSHIFT] and not game.tilted
        world.right_flipper.pressed = keys[pygame.K_RSHIFT] and not game.tilted
        world.plunger.pulled = keys[pygame.K_SPACE]

        # A slow frame slows the game down. The physics does not try to catch up.
        frame_time = min(clock.tick(FRAME_RATE) / 1000, LONGEST_FRAME)
        pending += frame_time
        was_over = game.over
        while pending >= TABLE.physics.step:
            pending -= TABLE.physics.step
            events = world.step()
            for event in events:
                sounds.play(type(event))
                effects.show(event)
            for command in game.advance(events, TABLE.physics.step):
                effects.show(command)
                if isinstance(command, PlayCue):
                    sounds.play(command.cue)
                else:
                    run_command(command, world)
        if game.over and not was_over:
            scores = add_score(score_file, game.score)

        effects.advance(frame_time, world, game)
        renderer.draw(world, game, effects, scores)
        if screen is not window:
            pygame.transform.smoothscale(screen, window.size, window)
        pygame.display.flip()


def run_command(command: Command, world: World) -> None:
    match command:
        case ServeBall():
            world.add_ball()
        case LoadBell():
            world.load_bell()
        case EjectBall():
            world.eject_ball()
        case ResetCrates():
            world.reset_crates()
        case SetKickback(ready):
            world.kickback_ready = ready
        case SetLamps(lit):
            world.lit_lamps = lit
        case SetCurrent(acceleration):
            world.current = acceleration
        case NudgeTable(vx, vy):
            world.nudge(vx, vy)


if __name__ == "__main__":
    main()
