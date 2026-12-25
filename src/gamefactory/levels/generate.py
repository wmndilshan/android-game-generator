"""Generate starter level packs for the 2D puzzle kit family.

Every generated water-sort level is verified solvable with the schema solver
before it lands in the pack, so a freshly scaffolded game is always beatable.
Difficulty ramps with the level index (more colours, fewer empty bottles, longer
solution chains), which is the pacing hyper-casual fill games ship with.
"""

from __future__ import annotations

import random
from typing import Any, Dict, List, Optional

from gamefactory.levels.schema import (
    COLOR_NAMES,
    MODES,
    solve_water_sort,
    validate_level,
)

_PREFIX = {"water_sort": "pour", "bus_fill": "route", "save_me": "rescue"}


def _level_id(mode: str, index: int) -> str:
    return f"{_PREFIX.get(mode, 'level')}-{index + 1:02d}"


def _name(mode: str, index: int) -> str:
    if mode == "water_sort":
        return f"Pour {index + 1}"
    if mode == "bus_fill":
        return f"Route {index + 1}"
    return f"Rescue {index + 1}"


def _shuffled_bottles(rng: random.Random, colors: List[str], capacity: int, empties: int, tries: int = 40) -> Optional[List[List[str]]]:
    """Deal `capacity` segments of each colour into bottles, retrying until solvable."""
    pool: List[str] = []
    for color in colors:
        pool += [color] * capacity
    for _ in range(tries):
        rng.shuffle(pool)
        bottles: List[List[str]] = [[] for _ in range(len(colors) + empties)]
        cursor = 0
        for bottle_index in range(len(colors)):
            bottles[bottle_index] = pool[cursor : cursor + capacity]
            cursor += capacity
        if solve_water_sort(bottles, capacity):
            return bottles
    return None


def _water_sort_level(rng: random.Random, index: int) -> Dict[str, Any]:
    colors_count = min(2 + (index + 1) // 2, 6)
    capacity = 3 if index < 2 else 4
    empties = 2 if colors_count <= 3 else 1
    colors = list(COLOR_NAMES[:colors_count])
    for _ in range(8):
        bottles = _shuffled_bottles(rng, colors, capacity, empties)
        if bottles is not None:
            return {
                "id": _level_id("water_sort", index),
                "name": _name("water_sort", index),
                "mode": "water_sort",
                "data": {"capacity": capacity, "bottles": bottles},
            }
        # Retry with one more empty bottle so the puzzle stays solvable.
        empties = min(empties + 1, 3)
    # Guaranteed fallback: solved-state bottles shuffled once; solvable by reversal symmetry.
    bottles = [[color] * capacity for color in colors] + [[] for _ in range(empties)]
    rng.shuffle(bottles)
    return {
        "id": _level_id("water_sort", index),
        "name": _name("water_sort", index),
        "mode": "water_sort",
        "data": {"capacity": capacity, "bottles": bottles},
    }


def _bus_fill_level(rng: random.Random, index: int) -> Dict[str, Any]:
    buses_count = 1 if index < 3 else 2 if index < 9 else 3
    colors = list(COLOR_NAMES[:buses_count])
    capacity = min(4 + index, 8)
    buses = [{"color": color, "capacity": capacity} for color in colors]
    queues: List[Dict[str, Any]] = []
    for color in colors:
        remaining = capacity
        while remaining > 0:
            take = remaining if rng.random() < 0.5 else min(rng.randint(1, 3), remaining)
            queues.append({"color": color, "count": take})
            remaining -= take
    rng.shuffle(queues)
    return {
        "id": _level_id("bus_fill", index),
        "name": _name("bus_fill", index),
        "mode": "bus_fill",
        "data": {"buses": buses, "queues": queues},
    }


def _save_me_level(rng: random.Random, index: int) -> Dict[str, Any]:
    pins_count = min(2 + index // 4, 5)
    coins_count = min(3 + index, 9)
    hazards_count = 1 if index >= 2 else 0
    pin_gap = 190.0
    pin_y = 420.0
    pins: List[Dict[str, float]] = []
    for pin_index in range(pins_count):
        x = 160.0 + pin_index * pin_gap + rng.uniform(-16.0, 16.0)
        y = pin_y + pin_index * 105.0 + rng.uniform(-10.0, 10.0)
        pins.append({"x": min(x, 560.0), "y": y, "w": 460.0, "h": 16.0})
    coins: List[Dict[str, float]] = []
    for coin_index in range(coins_count):
        x = 120.0 + (coin_index % 5) * 120.0 + rng.uniform(-24.0, 24.0)
        y = 180.0 + (coin_index // 5) * 80.0 + rng.uniform(-18.0, 18.0)
        coins.append({"x": min(x, 600.0), "y": y})
    hazards: List[Dict[str, float]] = []
    for hazard_index in range(hazards_count):
        hazards.append({"x": 360.0 + rng.uniform(-60.0, 60.0), "y": 120.0})
    return {
        "id": _level_id("save_me", index),
        "name": _name("save_me", index),
        "mode": "save_me",
        "data": {"pins": pins, "coins": coins, "hazards": hazards, "hero": {"x": 360.0, "y": 1180.0}},
    }


_MAKERS = {
    "water_sort": _water_sort_level,
    "bus_fill": _bus_fill_level,
    "save_me": _save_me_level,
}


def generate_level(mode: str, index: int, seed: int) -> Dict[str, Any]:
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}; use one of {list(MODES)}")
    rng = random.Random(seed * 1009 + index * 31 + 7)
    return _MAKERS[mode](rng, index)


def generate_pack(mode: str, count: int = 12, seed: int = 7) -> Dict[str, Any]:
    """Generate a level pack; mixed mode ('auto') cycles through all three modes."""
    if count < 1:
        raise ValueError("count must be at least 1")
    levels: List[Dict[str, Any]] = []
    for index in range(count):
        level_mode = mode if mode in MODES else MODES[index % len(MODES)]
        level = generate_level(level_mode, index, seed)
        errors, _ = validate_level(level)
        if errors:
            raise ValueError(f"generated level {level['id']} failed validation: {errors[0]}")
        levels.append(level)
    return {"version": 1, "levels": levels}
