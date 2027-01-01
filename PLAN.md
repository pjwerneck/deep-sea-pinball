# Deep-Sea Salvage Pinball: Prototype Plan

A single-table pinball game in the style of *3D Pinball: Space Cadet*. The player pilots a salvage dive. Shots complete missions, missions take the dive deeper, and oxygen is the clock.

The name, art, sounds and layout are our own.

## Decisions

| Topic | Decision |
|---|---|
| Theme | Deep-sea salvage |
| Physics | Custom solver, fixed 1 ms step |
| View | Tilted perspective. Code makes all the art at startup |
| Runtime dependency | `pygame-ce` |
| Development dependency | `pytest` |
| Tooling | Python 3.12, managed with `uv` |

## Game design

### Zones

Depth takes the place of Space Cadet's ranks. Each zone changes how the table plays.

| Zone | Depth | Table change | Score multiplier |
|---|---|---|---|
| Sunlight | 0-200 m | None | 1x |
| Twilight | 200-1000 m | A current pushes the ball sideways in the middle of the table | 2x |
| Midnight | 1000-4000 m | The table is dark. Only the ball and the lamps give light | 3x |

### Mission loop

1. **Explore:** knock down all the crates to light the diving bell.
2. **Start:** shoot the bell to start the zone's mission.
3. **Salvage:** make the shots that the lamps show.
4. **Descend:** shoot the bell again to collect the salvage and go to the next zone. The bell then sends out two balls.

| Zone | Mission | Shots |
|---|---|---|
| Sunlight | Harbor barge | Orbit twice |
| Twilight | Cargo plane | Ramp twice, then orbit |
| Midnight | Treasure galleon | Orbit, ramp, then all the crates |

After the galleon, the player gets a surfacing bonus and starts again in Sunlight. Every dive has the same difficulty.

### Oxygen

- The tank holds 60 seconds. It drains only while a ball is in play, and not while the bell holds the ball.
- Each ramp shot adds 20 seconds, up to a full tank.
- The tank refills when the player collects the salvage and goes to the next zone.
- At zero, the mission fails, the dive goes up one zone, and the tank refills. The ball stays in play.
- In Sunlight, the mission fails but the zone does not change.

### Balls

- A game has three balls.
- A drained ball does not change the zone or the mission progress. The next ball starts with a full tank.
- Ball save is active for the first 10 seconds of each ball.
- The harpoon in the left outlane shoots a lost ball back into play. It works once per ball, and not after a tilt.
- In multiball, the ball ends when the last ball drains.

### Pearls and treasure

- Any three hits on the pearls turn ball save on for 8 seconds. A hit on a lit pearl lights a dark one, because the player cannot aim at one pearl.
- Each hit opens the treasure chest a little. The sixth hit pays the treasure bonus. The chest stays open for 3 seconds, then it closes and starts again.

### Controls

| Key | Action |
|---|---|
| Left Shift / Right Shift | Flippers |
| Space (hold and release) | Plunger |
| Space (after game over) | New game |
| Z / X / Up | Nudge left / right / up (milestone 4) |
| Esc | Quit |

## Table

The playfield is 514 x 1067 mm, the size of a standard real table. The origin is the bottom-left corner, and `y` points away from the player. The ball radius is 13.5 mm. The positions below are first guesses, to tune by play.

| Part | Theme | Position (x, y) mm | Function |
|---|---|---|---|
| 2 flippers, 75 mm | - | pivots (146, 150), (328, 150) | - |
| 2 slingshots | Giant clams | (95, 270), (379, 270) | Kick the ball away |
| Inlanes, outlanes | - | both sides, below y = 300 | Return or drain the ball |
| 3 drop targets | Crates | (60, 520-640) | Light the bell |
| 3 bumpers | Jellyfish | around (290, 800) | Points and chaos |
| Capture hole | Diving bell | (150, 800) | Start and finish missions |
| Orbit | Current loop | entry (40, 700) | Mission shot |
| Ramp | Air hose | entry (370, 600) | Oxygen. Returns to the left inlane |
| Spinner | Propeller | across the left lane, y = 775 | Points for each turn, so a fast shot is worth more |
| 3 standing targets | Pearls | right wall, (464, 388-512) | Ball save |
| Kickback | Harpoon | left outlane, (21, 230) | Saves one ball |
| Bash toy | Treasure chest | (290, 650) | Treasure bonus |
| Plunger lane | Launch tube | x = 474-514 | Feeds the top of the orbit |
| One-way gate | - | top of the plunger lane | Lets the ball out of the lane, but not back in |

Base points: slingshot 10, spinner turn 50, bumper 100, chest 250, crate 500, pearl 500, orbit 1,000, ramp 2,000, all crates 5,000, treasure 10,000, mission 25,000. The zone multiplier applies to all of them.

## Architecture

```
setup.sh         installs uv, Python and the packages
play.sh          starts the game
src/pinball/
  __main__.py    window, main loop, input
  physics.py     ball, shapes, flippers, World.step()
  table.py       layout data in mm
  rules.py       score, oxygen, zones, missions
  projection.py  table (x, y, height) to screen pixels
  mesh.py        shaded solids, kept as sprites
  canvas.py      flat artwork, and the way to lay it on the table
  playfield.py   the painted floor of each zone
  parts.py       sprites of the table parts
  display.py     dot-matrix display and its font
  panel.py       title, messages, oxygen, depth and best scores
  render.py      puts each frame together
  effects.py     particles, flashes, fades and table shake
  sound.py       generated sounds for events and cues
  highscores.py  top-five score file
tests/
```

- `physics.py`, `table.py` and `rules.py` do not import pygame. Tests run them without a window.
- `World.step()` returns events such as `BumperHit` and `RampMade`. `rules.py` receives the events and returns commands such as `SetLamp`, `ResetCrates` and `EjectBall`.
- Settings are frozen dataclasses with validation: `PhysicsConfig`, `CameraConfig`, `RulesConfig`.

### Physics

- Units are millimeters and seconds. Slope gravity starts at 1,110 mm/s² (a 6.5° table).
- Fixed shapes are segments, arcs and circles. Flippers are rotating capsules.
- On contact, push the ball out along the normal, then reflect its velocity relative to the surface. A moving flipper adds its surface speed at the contact point.
- Each material has its own bounce. Below a small impact speed the bounce is zero, so the ball can rest on a raised flipper.
- Each ball has a level: table or ramp. It collides only with shapes on its level. Ramp entries and exits change the level.
- At 1 ms per step, a 5 m/s ball moves 5 mm, which is less than its radius. An assert checks this limit on every step.
- If a frame takes more than 50 ms, the game slows down and does not try to catch up.
- The ball has no spin in the prototype.

### Tilted view

- Physics stays flat. Only `projection.py` knows about the camera, which is a pinhole camera above the player's end of the table.
- The window is 1280 x 960: the table on the left, and a panel with score, depth, oxygen and messages on the right.
- On a desktop that is too small for it, the window and the picture are scaled down.
- All the artwork is made at startup, in about 2 seconds. A frame only puts sprites together.
- The playfield is painted as seen from straight above. Then each row is scaled to its width on the screen, which gives the perspective.
- Each zone has its own picture of the floor and the fixed parts. A part is drawn again over a ball that is behind it.
- The hose has a back and a front. A ball on the ramp level is drawn between them.
- Each ball has a shadow on the floor to show its height.
- Midnight darkness is a light map that is multiplied with the table. The balls, the lit lamps and the flashes add light to it.

## Milestones

Each milestone ends with a playable build. Do not start the next one until the "Done when" conditions are true.

### 1. Feel

Walls, ball, flippers, plunger, drain and the tilted camera, with plain shapes.

Done when:
- The player can trap the ball on a raised flipper and aim at both sides of the table.
- A full-power flip from a trapped ball reaches the top of the table.
- The physics for one frame takes less than 4 ms with three balls and 80 shapes. If it takes more, add a grid to skip distant shapes.

### 2. Table

All the parts in the table above, including the one-way gate, ramp level, scoring, three balls, ball save, and the side panel.

Done when:
- Each shot can be made on purpose from a flipper.
- A full game runs from the first plunge to game over.

### 3. Rules

Zones, missions, oxygen, lamps, messages, the Twilight current and the Midnight darkness.

Done when:
- A player can go from Sunlight to the surfacing bonus.
- A new player can tell the next shot from the lamps and messages alone.

### 4. Polish

Sounds generated in code, nudge and tilt, a local file with the top five scores, particles and screen shake, then multiball.

## Tests

- **Physics:** the ball accelerates correctly on an empty slope, never gains energy from a fixed wall, and rests on a raised flipper.
- **Soak:** in 10 simulated minutes of random flips, the ball never leaves the table. The random seed is fixed, and the same inputs give the same result.
- **Projection:** all table corners are inside the table area of the window, and the far edge is narrower than the near edge.
- **Rules:** event sequences drive each mission to success and to failure by oxygen. No window or physics is necessary.

Flipper feel and shot difficulty need play tests by a person.

## Risks

| Risk | Response |
|---|---|
| Flippers feel wrong | Milestone 1 contains almost nothing else |
| Python is too slow for 1,000 steps per second | Measure in milestone 1, before the table is built |
| Perspective makes aiming hard to read | Keep the tilt adjustable in `CameraConfig`, and tune it in milestone 1 |
| Darkness is annoying instead of tense | Tune the light radius. Remove the effect if it does not help |

## Not in the prototype

Table editor, more tables, online scores, gamepad support, ball spin, and the zones below Midnight (Abyss and Trench).
