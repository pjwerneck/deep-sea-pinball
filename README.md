# Deep-Sea Salvage

A pinball game in the style of *3D Pinball: Space Cadet*. You pilot a salvage dive: complete missions to go deeper, and watch your oxygen.

This is a prototype. It is written in Python with [pygame-ce](https://pyga.me).

## Play

You need Linux or macOS, `git`, `curl` and an internet connection for the setup.

```
git clone https://github.com/pjwerneck/deep-sea-pinball.git
cd deep-sea-pinball
./setup.sh
./play.sh
```

`setup.sh` installs [uv](https://docs.astral.sh/uv/) if you do not have it, then Python 3.12 and the packages of the game. You need it only once, but run it again if you move the folder.

## Controls

| Key | Action |
|---|---|
| Left Shift / Right Shift | Flippers |
| Space (hold and release) | Launch the ball |
| Z / X / Up | Nudge the table left / right / up |
| Space (after game over) | New game |
| Esc | Quit |

Do not nudge too much. The fourth nudge in six seconds tilts the table, and the flippers stop until the next ball.

## How to play

1. Knock down the three crates to light the diving bell.
2. Shoot the bell to start a mission.
3. Make the shots that the arrows show.
4. Shoot the bell again to collect the salvage and go down to the next zone. The bell then sends out two balls.

There are three zones: Sunlight, Twilight and Midnight. Each one multiplies your points, by 1, 2 and 3.

- **Oxygen:** the tank holds 60 seconds, and each ramp shot adds 20. If it runs out, the mission fails and you go up one zone.
- **Spinner:** it gives points for each turn, so shoot the left lane fast.
- **Pearls:** any three hits turn ball save on for 8 seconds.
- **Harpoon:** it shoots a lost ball out of the left outlane, once per ball.
- **Treasure chest:** hit it six times to open it and get a big bonus.

A game has three balls. Ball save is on for the first 10 seconds of each ball.

## Development

```
uv run python -m pinball
uv run pytest
```

[PLAN.md](PLAN.md) describes the design, the rules and the code.
