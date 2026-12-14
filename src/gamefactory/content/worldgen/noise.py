"""Owned 2D noise field (value / FBM / ridged / domain warp).

Inspired by staged terrain-research needs; implemented from scratch — no
reference source copied.
"""

from __future__ import annotations

import math

from gamefactory.content.worldgen.rng import hash_seed


def _fade(t: float) -> float:
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


class NoiseField:
    """Deterministic 2D noise keyed by seed."""

    __slots__ = ("_seed",)

    def __init__(self, seed: int | str):
        self._seed = hash_seed(seed)

    def _hash2(self, ix: int, iy: int) -> float:
        # Integer hash → [0, 1)
        n = (ix * 374761393 + iy * 668265263 + self._seed) & 0xFFFFFFFF
        n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
        return (n ^ (n >> 16)) / 4294967296.0

    def value2(self, x: float, z: float) -> float:
        """Smooth value noise in roughly [-1, 1]."""
        x0 = math.floor(x)
        z0 = math.floor(z)
        fx = _fade(x - x0)
        fz = _fade(z - z0)
        n00 = self._hash2(x0, z0) * 2.0 - 1.0
        n10 = self._hash2(x0 + 1, z0) * 2.0 - 1.0
        n01 = self._hash2(x0, z0 + 1) * 2.0 - 1.0
        n11 = self._hash2(x0 + 1, z0 + 1) * 2.0 - 1.0
        return _lerp(_lerp(n00, n10, fx), _lerp(n01, n11, fx), fz)

    def fbm2(self, x: float, z: float, *, octaves: int = 5, gain: float = 0.5, lacunarity: float = 2.0) -> float:
        amp = 1.0
        freq = 1.0
        total = 0.0
        norm = 0.0
        for _ in range(max(1, octaves)):
            total += self.value2(x * freq, z * freq) * amp
            norm += amp
            amp *= gain
            freq *= lacunarity
        return total / max(norm, 1e-6)

    def ridged2(self, x: float, z: float, *, octaves: int = 5, gain: float = 0.5, lacunarity: float = 2.0) -> float:
        amp = 0.5
        freq = 1.0
        total = 0.0
        for _ in range(max(1, octaves)):
            n = 1.0 - abs(self.value2(x * freq, z * freq))
            n = n * n
            total += n * amp
            amp *= gain
            freq *= lacunarity
        return total

    def warp2(self, x: float, z: float, strength: float) -> tuple[float, float]:
        if strength <= 0.0:
            return x, z
        dx = self.fbm2(x + 19.1, z + 47.3, octaves=3, gain=0.55)
        dz = self.fbm2(x - 31.7, z + 8.2, octaves=3, gain=0.55)
        return x + dx * strength, z + dz * strength
