"""Owned deterministic RNG (mulberry32-style). No third-party code copied."""

from __future__ import annotations


def hash_seed(value: str | int) -> int:
    """Stable 32-bit seed from an int or string."""
    if isinstance(value, int):
        return value & 0xFFFFFFFF
    h = 2166136261
    for ch in str(value):
        h ^= ord(ch)
        h = (h * 16777619) & 0xFFFFFFFF
    return h


class SeededRNG:
    """Pure deterministic generator: output is a function of (seed, call order) only."""

    __slots__ = ("_state", "seed")

    def __init__(self, seed: int | str):
        self.seed = hash_seed(seed)
        self._state = self.seed if self.seed != 0 else 0xA341316C

    def fork(self, label: str) -> "SeededRNG":
        return SeededRNG(hash_seed(f"{self.seed}:{label}"))

    def next_u32(self) -> int:
        self._state = (self._state + 0x6D2B79F5) & 0xFFFFFFFF
        z = self._state
        z = ((z ^ (z >> 15)) * (z | 1)) & 0xFFFFFFFF
        z ^= z + (((z ^ (z >> 7)) * (z | 61)) & 0xFFFFFFFF)
        return (z ^ (z >> 14)) & 0xFFFFFFFF

    def next(self) -> float:
        """Uniform float in [0, 1)."""
        return self.next_u32() / 4294967296.0

    def float(self, low: float, high: float) -> float:
        return low + (high - low) * self.next()

    def int(self, low: int, high: int) -> int:
        if high < low:
            low, high = high, low
        span = high - low + 1
        return low + int(self.next_u32() % span)

    def bool(self, probability: float = 0.5) -> bool:
        return self.next() < probability

    def pick(self, items: list):
        return items[self.int(0, len(items) - 1)]
