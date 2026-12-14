"""Procedural ambience for atmospheric games: rain loop, thunder, train horn, radio static, drips, footsteps and a door creak."""

import math
import random
from typing import Callable, Dict, List

from gamefactory.content.audio import SAMPLE_RATE


def _lowpass(samples: List[float], alpha: float) -> List[float]:
    out, last = [], 0.0
    for s in samples:
        last += alpha * (s - last)
        out.append(last)
    return out


def rain() -> List[float]:
    """Seamless 4 s loop: soft hiss with scattered droplets; the tail is cross-faded into the head so it loops without a click."""
    rng = random.Random(11)
    length = int(SAMPLE_RATE * 4.0)
    fade = int(SAMPLE_RATE * 0.25)
    raw = [rng.uniform(-1, 1) for _ in range(length + fade)]
    hiss = _lowpass(raw, 0.35)
    body = [0.32 * s for s in hiss]
    for _ in range(90):
        start = rng.randrange(0, length + fade - 400)
        for i in range(260):
            body[start + i] += 0.22 * math.sin(i * rng.uniform(0.25, 0.5)) * math.exp(-i / 40.0)
    loop = body[:length]
    for i in range(fade):
        mix = i / fade
        loop[i] = loop[i] * mix + body[length + i] * (1.0 - mix)
    return loop


def thunder() -> List[float]:
    rng = random.Random(5)
    length = int(SAMPLE_RATE * 3.2)
    noise = _lowpass([rng.uniform(-1, 1) for _ in range(length)], 0.05)
    return [0.95 * s * min(1.0, i / (SAMPLE_RATE * 0.15)) * math.exp(-i / (SAMPLE_RATE * 1.1)) for i, s in enumerate(noise)]


def horn() -> List[float]:
    length = int(SAMPLE_RATE * 2.4)
    out = []
    for i in range(length):
        t = i / SAMPLE_RATE
        vibrato = 1.0 + 0.004 * math.sin(2 * math.pi * 5 * t)
        wave = sum(math.sin(2 * math.pi * f * vibrato * t) / (k + 1) for k, f in enumerate((196.0, 247.0, 392.0, 494.0)))
        envelope = min(1.0, t / 0.12) * min(1.0, (2.4 - t) / 0.7)
        out.append(0.36 * wave * envelope)
    return out


def static() -> List[float]:
    rng = random.Random(21)
    out = []
    gate = 1.0
    for i in range(int(SAMPLE_RATE * 1.6)):
        if i % 700 == 0:
            gate = rng.choice((0.1, 0.4, 1.0, 1.0))
        out.append(rng.uniform(-1, 1) * 0.35 * gate)
    return out


def drip() -> List[float]:
    return [0.5 * math.sin(2 * math.pi * (1100 - 400 * i / SAMPLE_RATE) * i / SAMPLE_RATE) * math.exp(-i / 700.0) for i in range(int(SAMPLE_RATE * 0.35))]


def footsteps() -> List[float]:
    rng = random.Random(8)
    out = [0.0] * int(SAMPLE_RATE * 2.2)
    for step in range(4):
        start = int(SAMPLE_RATE * (0.1 + step * 0.5))
        for i in range(2400):
            out[start + i] += 0.6 * rng.uniform(-1, 1) * math.exp(-i / 380.0) * 0.5 + 0.4 * math.sin(i * 0.05) * math.exp(-i / 500.0)
    return out


def door() -> List[float]:
    length = int(SAMPLE_RATE * 1.4)
    out = []
    for i in range(length):
        t = i / SAMPLE_RATE
        freq = 180 + 140 * math.sin(2 * math.pi * 1.7 * t) + 60 * t
        out.append(0.3 * (math.sin(2 * math.pi * freq * t) + 0.5 * math.sin(4 * math.pi * freq * t)) * min(1.0, t / 0.05) * min(1.0, (1.4 - t) / 0.3))
    return out


AMBIENCE: Dict[str, Callable[[], List[float]]] = {"rain": rain, "thunder": thunder, "horn": horn, "static": static, "drip": drip, "footsteps": footsteps, "door": door}
