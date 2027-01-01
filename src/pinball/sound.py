"""Sound effects, generated when the game starts."""

import math
import random
from array import array
from dataclasses import dataclass

import pygame

from pinball.physics import (
    BallDrained,
    BallKicked,
    BallLaunched,
    BellEntered,
    BumperHit,
    ChestHit,
    CrateHit,
    CratesCleared,
    OrbitMade,
    PearlHit,
    PearlsLit,
    RampMade,
    SlingshotHit,
    SpinnerTurned,
)
from pinball.rules import Cue

SAMPLE_RATE = 22_050
_LOUDEST = 32_767


@dataclass(frozen=True)
class Tone:
    start_hz: float
    end_hz: float
    seconds: float
    volume: float
    noise: float
    """Share of noise, from 0 for a clean tone to 1 for noise only."""

    def __post_init__(self) -> None:
        if self.seconds <= 0:
            raise ValueError(f"Tone.seconds must be positive, got {self.seconds}")
        for name in ("volume", "noise"):
            if not 0 <= getattr(self, name) <= 1:
                raise ValueError(f"Tone.{name} must be from 0 to 1, got {getattr(self, name)}")


type SoundKey = type | Cue

SOUNDS: dict[SoundKey, tuple[Tone, ...]] = {
    BallLaunched: (Tone(180, 700, 0.30, 0.35, 0.3),),
    BallDrained: (Tone(420, 70, 0.80, 0.45, 0.1),),
    BumperHit: (Tone(620, 240, 0.12, 0.45, 0.05),),
    SlingshotHit: (Tone(300, 140, 0.08, 0.40, 0.3),),
    CrateHit: (Tone(160, 60, 0.16, 0.55, 0.6),),
    CratesCleared: tuple(Tone(hz, hz, 0.10, 0.40, 0.0) for hz in (392, 494, 587, 784)),
    PearlHit: (Tone(1400, 1900, 0.14, 0.35, 0.0),),
    PearlsLit: tuple(Tone(hz, hz, 0.08, 0.35, 0.0) for hz in (1047, 1319, 1568, 2093)),
    ChestHit: (Tone(210, 90, 0.07, 0.50, 0.5), Tone(1250, 1100, 0.12, 0.25, 0.1)),
    SpinnerTurned: (Tone(900, 700, 0.035, 0.25, 0.2),),
    BallKicked: (Tone(90, 900, 0.22, 0.50, 0.35),),
    OrbitMade: (Tone(300, 1200, 0.35, 0.35, 0.1),),
    RampMade: tuple(Tone(hz, hz * 1.6, 0.07, 0.35, 0.0) for hz in (400, 520, 460, 640, 580)),
    BellEntered: (Tone(523, 518, 0.90, 0.45, 0.0),),
    Cue.FLIPPER: (Tone(120, 70, 0.04, 0.30, 0.5),),
    Cue.SALVAGE: tuple(Tone(hz, hz, 0.14, 0.45, 0.0) for hz in (523, 659, 784, 1047, 784, 1047)),
    Cue.TREASURE: tuple(Tone(hz, hz, 0.07, 0.40, 0.0) for hz in (784, 988, 1175, 1568, 1976, 2349)),
    Cue.LOW_OXYGEN: tuple(Tone(880, 880, 0.12, 0.35, 0.0) for _ in range(3)),
    Cue.NO_OXYGEN: tuple(Tone(hz, hz * 0.8, 0.22, 0.45, 0.1) for hz in (440, 350, 260)),
    Cue.TILT: (Tone(110, 55, 0.90, 0.60, 0.4),),
    Cue.GAME_OVER: tuple(Tone(hz, hz, 0.25, 0.45, 0.0) for hz in (392, 330, 262, 196)),
}


class Sounds:
    def __init__(self) -> None:
        self._sounds = {
            key: pygame.mixer.Sound(buffer=build_samples(tones)) for key, tones in SOUNDS.items()
        }

    def play(self, key: SoundKey) -> None:
        self._sounds[key].play()


def build_samples(tones: tuple[Tone, ...]) -> array:
    """Return the tones, one after the other, as signed 16-bit mono samples."""
    rng = random.Random(0)
    samples = array("h")
    for tone in tones:
        count = round(tone.seconds * SAMPLE_RATE)
        phase = 0.0
        for index in range(count):
            progress = index / count
            phase += math.tau * (tone.start_hz + (tone.end_hz - tone.start_hz) * progress)
            wave = math.sin(phase / SAMPLE_RATE) * (1 - tone.noise)
            wave += rng.uniform(-1, 1) * tone.noise
            samples.append(round(_LOUDEST * tone.volume * (1 - progress) ** 2 * wave))
    return samples
