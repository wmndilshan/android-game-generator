import math
import random
from pathlib import Path
from typing import List

from gamefactory.content.audio import SAMPLE_RATE
from gamefactory.pipeline.tools.generate import write_wav

PRESETS = {
    "daylight": {"bpm": 112, "root": 60, "mode": "major", "progression": [0, 4, 5, 3], "drive": 0.6},
    "sunset": {"bpm": 96, "root": 57, "mode": "major", "progression": [0, 5, 3, 4], "drive": 0.45},
    "overcast": {"bpm": 84, "root": 55, "mode": "minor", "progression": [0, 5, 2, 6], "drive": 0.3},
    "night": {"bpm": 90, "root": 52, "mode": "minor", "progression": [0, 3, 5, 4], "drive": 0.35},
    "neon": {"bpm": 124, "root": 57, "mode": "minor", "progression": [0, 5, 3, 6], "drive": 0.9},
}
SCALES = {"major": [0, 2, 4, 5, 7, 9, 11], "minor": [0, 2, 3, 5, 7, 8, 10]}


def _hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12.0)


def _scale_note(root: int, mode: str, degree: int, octave: int = 0) -> float:
    scale = SCALES[mode]
    return root + scale[degree % 7] + 12 * (degree // 7 + octave)


def _add(buffer: List[float], start: int, samples: List[float]) -> None:
    for i, value in enumerate(samples):
        index = start + i
        if index < len(buffer):
            buffer[index] += value


def _voice(freq: float, seconds: float, volume: float, shape: str = "sine", attack: float = 0.02, release: float = 0.12) -> List[float]:
    count = int(seconds * SAMPLE_RATE)
    out = []
    for i in range(count):
        t = i / SAMPLE_RATE
        phase = freq * t
        if shape == "square":
            value = 1.0 if (phase % 1.0) < 0.5 else -1.0
        elif shape == "saw":
            value = 2.0 * ((phase % 1.0) - 0.5)
        elif shape == "triangle":
            value = 4.0 * abs((phase % 1.0) - 0.5) - 1.0
        else:
            value = math.sin(2 * math.pi * phase)
        envelope = min(t / attack, 1.0) * min((seconds - t) / release, 1.0)
        out.append(value * volume * max(envelope, 0.0))
    return out


def write_music(path: Path, preset: str = "daylight", seed: int = 1, bars: int = 8) -> Path:
    """A seamless, game-appropriate background loop: pad chords, bass, arpeggio and light percussion."""
    spec = PRESETS.get(preset, PRESETS["daylight"])
    rng = random.Random(seed)
    beat = 60.0 / spec["bpm"]
    bar = beat * 4
    total = int(bars * bar * SAMPLE_RATE)
    buffer = [0.0] * total
    progression = spec["progression"]
    for index in range(bars):
        degree = progression[index % len(progression)]
        start = int(index * bar * SAMPLE_RATE)
        chord = [_scale_note(spec["root"], spec["mode"], degree + step, 0) for step in (0, 2, 4)]
        for note in chord:
            _add(buffer, start, _voice(_hz(note), bar, 0.07, "sine", attack=0.4, release=0.5))
        bass = _hz(_scale_note(spec["root"], spec["mode"], degree, -1))
        for beat_index in range(4):
            if beat_index % 2 == 0 or spec["drive"] > 0.5:
                _add(buffer, start + int(beat_index * beat * SAMPLE_RATE), _voice(bass, beat * 0.9, 0.11, "square" if spec["drive"] > 0.5 else "triangle", attack=0.01, release=0.15))
        pattern = [0, 2, 4, 2, 5, 4, 2, 4]
        for eighth, step in enumerate(pattern):
            if rng.random() < 0.35 + spec["drive"] * 0.4:
                note = _scale_note(spec["root"], spec["mode"], degree + step, 1)
                _add(buffer, start + int(eighth * beat / 2 * SAMPLE_RATE), _voice(_hz(note), beat * 0.45, 0.045, "triangle", attack=0.005, release=0.2))
        if spec["drive"] > 0.4:
            for beat_index in range(4):
                tick = int((index * 4 + beat_index) * beat * SAMPLE_RATE)
                _add(buffer, tick, [rng.uniform(-1, 1) * 0.05 * math.exp(-i / 700.0) for i in range(2200)])
    peak = max(max(map(abs, buffer)), 1e-6)
    scaled = [value / peak * 0.8 for value in buffer]
    fade = int(0.01 * SAMPLE_RATE)
    for i in range(fade):
        scaled[i] *= i / fade
        scaled[-1 - i] *= i / fade
    return write_wav(scaled, path)
