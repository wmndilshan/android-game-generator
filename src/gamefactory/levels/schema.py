"""Level schema for the 2D puzzle kit family (bottle fill, bus fill, save me).

A level pack is one ``levels.json`` file inside the Godot project::

    {
        "version": 1,
        "levels": [
            {
                "id": "pour-01",
                "name": "First Pour",
                "mode": "water_sort",
                "data": {
                    "capacity": 4,
                    "bottles": [["red", "red", "blue"], ["blue"], []]
                }
            }
        ]
    }

Modes:
- ``water_sort`` (bottle fill / water sort): pour between bottles, sort colors.
- ``bus_fill`` (bus fill / color bus fill): board colour-matched passengers onto buses.
- ``save_me`` (pull the pin / rescue): pull pins so gold reaches the hero, not the lava.

The same file is edited by humans (the in-game editor or ``gamefactory levels``),
by agents (plain JSON edits) and validated here before the game ships.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

MODES = ("water_sort", "bus_fill", "save_me")

# Canonical fill colours. Kits map these names to palette hex values, so levels
# stay portable across art styles; agents may add names via gameplay palette config.
COLOR_NAMES = ("red", "blue", "yellow", "green", "purple", "orange", "cyan", "pink")

DESIGN_WIDTH = 720
DESIGN_HEIGHT = 1280

MAX_BOTTLES = 9
MIN_CAPACITY = 3
MAX_CAPACITY = 5
MAX_SOLVER_STATES = 120_000


def _is_color(value: Any) -> bool:
    return isinstance(value, str) and value in COLOR_NAMES


# ---------------------------------------------------------------------------
# Water sort (bottle fill) solver
# ---------------------------------------------------------------------------

def _run_length(bottle: Tuple[str, ...]) -> int:
    if not bottle:
        return 0
    top = bottle[-1]
    run = 0
    for segment in reversed(bottle):
        if segment != top:
            break
        run += 1
    return run


def _is_solved(bottles: Tuple[Tuple[str, ...], ...]) -> bool:
    for bottle in bottles:
        if bottle and len(set(bottle)) > 1:
            return False
    return True


def _canonical(bottles: Tuple[Tuple[str, ...], ...]) -> Tuple[Tuple[str, ...], ...]:
    return tuple(sorted(bottles))


def solve_water_sort(
    bottles: List[List[str]], capacity: int, max_states: int = MAX_SOLVER_STATES
) -> Optional[List[Tuple[int, int]]]:
    """Try to solve a water sort puzzle with legal pours.

    Returns a list of ``(from, to)`` pours for the first solution found,
    an empty list when the level is provably unsolvable, or ``None`` when the
    search budget ran out (too complex to decide).
    """
    start = tuple(tuple(bottle) for bottle in bottles)
    if not (MIN_CAPACITY <= capacity <= MAX_CAPACITY):
        return None
    stack: List[Tuple[Tuple[str, ...], ...]] = [start]
    visited = {_canonical(start)}
    parent: Dict[Tuple[Tuple[str, ...], ...], Tuple[Tuple[Tuple[str, ...], ...], int, int]] = {}
    while stack:
        state = stack.pop()
        if _is_solved(state):
            moves: List[Tuple[int, int]] = []
            cursor = state
            while cursor != start:
                previous, src, dst = parent[_canonical(cursor)]
                moves.append((src, dst))
                cursor = previous
            moves.reverse()
            return moves
        if len(visited) > max_states:
            return None
        for src in range(len(state)):
            source = state[src]
            if not source:
                continue
            top = source[-1]
            run = _run_length(source)
            uniform_source = len(set(source)) == 1
            for dst in range(len(state)):
                if dst == src:
                    continue
                target = state[dst]
                if len(target) >= capacity:
                    continue
                if target and target[-1] != top:
                    continue
                if not target and uniform_source:
                    # Pouring a uniform bottle into an empty one changes nothing.
                    continue
                amount = min(run, capacity - len(target))
                new_source = source[: len(source) - amount]
                new_target = target + (top,) * amount
                new_state = list(state)
                new_state[src] = new_source
                new_state[dst] = new_target
                key = _canonical(tuple(new_state))
                if key in visited:
                    continue
                visited.add(key)
                parent[key] = (state, src, dst)
                stack.append(tuple(new_state))
    return []


def water_sort_difficulty(bottles: List[List[str]], capacity: int) -> int:
    """A rough difficulty metric: solver moves for the first solution found (0 = trivial/unsolvable)."""
    moves = solve_water_sort(bottles, capacity)
    return len(moves) if moves else 0


# ---------------------------------------------------------------------------
# Per-mode validation
# ---------------------------------------------------------------------------

def _validate_water_sort(data: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    capacity = data.get("capacity", 4)
    if not isinstance(capacity, int) or not (MIN_CAPACITY <= capacity <= MAX_CAPACITY):
        errors.append(f"capacity must be an int in {MIN_CAPACITY}..{MAX_CAPACITY}, got {capacity!r}")
        return errors, warnings
    bottles = data.get("bottles")
    if not isinstance(bottles, list) or not bottles:
        errors.append("bottles must be a non-empty list of lists")
        return errors, warnings
    if len(bottles) > MAX_BOTTLES:
        errors.append(f"too many bottles ({len(bottles)}); the layout fits at most {MAX_BOTTLES}")
    totals: Dict[str, int] = {}
    for index, bottle in enumerate(bottles):
        if not isinstance(bottle, list):
            errors.append(f"bottles[{index}] must be a list of colour names")
            return errors, warnings
        if len(bottle) > capacity:
            errors.append(f"bottles[{index}] holds {len(bottle)} segments, over capacity {capacity}")
        for segment in bottle:
            if not _is_color(segment):
                errors.append(f"bottles[{index}] has unknown colour {segment!r} (use {list(COLOR_NAMES)})")
                return errors, warnings
            totals[segment] = totals.get(segment, 0) + 1
    for color, total in sorted(totals.items()):
        if total > capacity:
            errors.append(f"colour '{color}' has {total} segments but capacity is {capacity}; it can never merge")
        elif total < capacity:
            warnings.append(f"colour '{color}' has only {total}/{capacity} segments")
    if errors:
        return errors, warnings
    solution = solve_water_sort([list(b) for b in bottles], capacity)
    if solution == []:
        errors.append("not solvable with legal pours")
    elif solution is None:
        warnings.append("too complex to verify solvability within the move budget")
    elif not solution:
        warnings.append("already solved")
    else:
        warnings.append(f"solvable in {len(solution)} pours")
    return errors, warnings


def _validate_bus_fill(data: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    buses = data.get("buses")
    if not isinstance(buses, list) or not buses:
        errors.append("buses must be a non-empty list of {color, capacity} entries")
        return errors, warnings
    if len(buses) > 3:
        warnings.append(f"{len(buses)} buses; the layout shows up to 3 comfortably")
    capacity_by_color: Dict[str, int] = {}
    for index, bus in enumerate(buses):
        if not isinstance(bus, dict):
            errors.append(f"buses[{index}] must be an object")
            continue
        color = bus.get("color")
        capacity = bus.get("capacity", 6)
        if not _is_color(color):
            errors.append(f"buses[{index}] has unknown colour {color!r} (use {list(COLOR_NAMES)})")
            continue
        if not isinstance(capacity, int) or not (1 <= capacity <= 12):
            errors.append(f"buses[{index}] capacity must be an int in 1..12")
            continue
        capacity_by_color[color] = capacity_by_color.get(color, 0) + capacity
    queues = data.get("queues")
    if not isinstance(queues, list) or not queues:
        errors.append("queues must be a non-empty list of {color, count} entries")
        return errors, warnings
    waiting: Dict[str, int] = {}
    for index, queue in enumerate(queues):
        if not isinstance(queue, dict):
            errors.append(f"queues[{index}] must be an object")
            continue
        color = queue.get("color")
        count = queue.get("count", 0)
        if not _is_color(color):
            errors.append(f"queues[{index}] has unknown colour {color!r} (use {list(COLOR_NAMES)})")
            continue
        if not isinstance(count, int) or not (0 <= count <= 24):
            errors.append(f"queues[{index}] count must be an int in 0..24")
            continue
        waiting[color] = waiting.get(color, 0) + count
    for color, count in sorted(waiting.items()):
        if count == 0:
            continue
        if color not in capacity_by_color:
            errors.append(f"queues wait for colour '{color}' but no bus of that colour exists")
        elif count > capacity_by_color[color]:
            errors.append(f"colour '{color}' has {count} waiting passengers but only {capacity_by_color[color]} seats")
        elif count < capacity_by_color[color]:
            warnings.append(f"colour '{color}' buses can never fill completely ({count}/{capacity_by_color[color]} seats)")
    total_seats = sum(capacity_by_color.values())
    total_waiting = sum(waiting.values())
    if total_waiting == 0:
        errors.append("no passengers waiting; the level is already solved")
    elif total_waiting > total_seats:
        errors.append(f"{total_waiting} passengers cannot fit in {total_seats} seats")
    return errors, warnings


def _point(value: Any, field: str, errors: List[str]) -> Optional[Tuple[float, float]]:
    if not isinstance(value, dict) or "x" not in value or "y" not in value:
        errors.append(f"{field} must be an object with x and y")
        return None
    try:
        return float(value["x"]), float(value["y"])
    except (TypeError, ValueError):
        errors.append(f"{field} coordinates must be numbers")
        return None


def _validate_save_me(data: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    hero = _point(data.get("hero"), "hero", errors)
    if hero is None:
        return errors, warnings
    if not (DESIGN_WIDTH * 0.5 < hero[0] < DESIGN_WIDTH * 1.5) or not (0 < hero[1] < DESIGN_HEIGHT):
        # The design space is 720x1280; allow generous slack for wide layouts.
        warnings.append("hero sits far outside the 720x1280 design area")
    coins = data.get("coins")
    if not isinstance(coins, list) or len(coins) < 1:
        errors.append("coins must be a list with at least one {x, y}")
    else:
        for index, coin in enumerate(coins):
            point = _point(coin, f"coins[{index}]", errors)
            if point and not (0 < point[0] < DESIGN_WIDTH * 1.5 and 0 < point[1] < hero[1]):
                warnings.append(f"coins[{index}] is outside the play area or below the hero")
    hazards = data.get("hazards", [])
    if not isinstance(hazards, list):
        errors.append("hazards must be a list of {x, y}")
    elif len(hazards) > 4:
        warnings.append("more than 4 hazards makes rescue mostly luck")
    else:
        for index, hazard in enumerate(hazards):
            point = _point(hazard, f"hazards[{index}]", errors)
            if point and point[1] >= hero[1] - 60:
                warnings.append(f"hazards[{index}] starts level with the hero; move it above a pin")
    pins = data.get("pins")
    if not isinstance(pins, list):
        errors.append("pins must be a list of {x, y, w, h}")
    elif not pins:
        errors.append("save_me needs at least one pin to pull")
    else:
        if len(pins) > 6:
            warnings.append("more than 6 pins crowds the 720x1280 design area")
        for index, pin in enumerate(pins):
            if not isinstance(pin, dict) or not {"x", "y", "w"} <= set(pin):
                errors.append(f"pins[{index}] must be an object with x, y, w (h optional)")
                continue
            try:
                px, py, pw = float(pin["x"]), float(pin["y"]), float(pin["w"])
                ph = float(pin.get("h", 18.0))
            except (TypeError, ValueError):
                errors.append(f"pins[{index}] values must be numbers")
                continue
            if pw <= 0 or ph <= 0:
                errors.append(f"pins[{index}] width/height must be positive")
            if px - pw / 2 < 0 or px + pw / 2 > DESIGN_WIDTH:
                warnings.append(f"pins[{index}] sticks outside the 720-wide play area")
            if hero and abs(py - hero[1]) < 60:
                warnings.append(f"pins[{index}] overlaps the hero zone")
    return errors, warnings


_VALIDATORS = {
    "water_sort": _validate_water_sort,
    "bus_fill": _validate_bus_fill,
    "save_me": _validate_save_me,
}


# ---------------------------------------------------------------------------
# Level and pack handling
# ---------------------------------------------------------------------------

def normalize_level(level: Any, index: int = 0) -> Dict[str, Any]:
    """Fill optional level fields with sensible defaults; returns {} when malformed."""
    if not isinstance(level, dict):
        return {}
    mode = level.get("mode")
    if mode not in MODES:
        return {}
    normalized = {
        "id": str(level.get("id") or f"level-{index + 1:02d}"),
        "name": str(level.get("name") or f"Level {index + 1}"),
        "mode": mode,
        "data": level.get("data") if isinstance(level.get("data"), dict) else {},
    }
    extra = {key: value for key, value in level.items() if key not in normalized and key != "data"}
    if extra:
        normalized["meta"] = extra
    return normalized


def normalize_pack(pack: Any) -> Dict[str, Any]:
    """Return a well-formed pack (version, levels with ids/names) or {} when unusable."""
    if isinstance(pack, dict) and isinstance(pack.get("levels"), list):
        levels = [normalize_level(level, index) for index, level in enumerate(pack["levels"])]
        levels = [level for level in levels if level]
        return {"version": 1, "levels": levels}
    if isinstance(pack, list):
        levels = [normalize_level(level, index) for index, level in enumerate(pack)]
        levels = [level for level in levels if level]
        if levels:
            return {"version": 1, "levels": levels}
    return {}


def validate_level(level: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    mode = level.get("mode")
    if mode not in MODES:
        return [f"unknown mode {mode!r} (use {list(MODES)})"], []
    validator = _VALIDATORS[mode]
    return validator(level.get("data") or {})


def validate_pack(pack: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    levels = pack.get("levels")
    if not isinstance(levels, list) or not levels:
        return ["pack has no levels"], warnings
    ids = set()
    for index, level in enumerate(levels):
        if not isinstance(level, dict):
            errors.append(f"levels[{index}] is not an object")
            continue
        level_id = level.get("id", f"level-{index + 1:02d}")
        if level_id in ids:
            errors.append(f"duplicate level id {level_id!r}")
        ids.add(level_id)
        level_errors, level_warnings = validate_level(level)
        errors += [f"levels[{index}] ({level_id}): {message}" for message in level_errors]
        warnings += [f"levels[{index}] ({level_id}): {message}" for message in level_warnings]
    return errors, warnings


def pack_summary(pack: Dict[str, Any]) -> List[Dict[str, Any]]:
    """One row per level for listing: index, id, name, mode, difficulty hint."""
    rows: List[Dict[str, Any]] = []
    for index, level in enumerate(pack.get("levels", [])):
        mode = level.get("mode", "?")
        difficulty = ""
        data = level.get("data") or {}
        if mode == "water_sort":
            moves = solve_water_sort([list(b) for b in data.get("bottles", [])], int(data.get("capacity", 4)))
            difficulty = f"{len(moves)} pours" if moves else "?"
        elif mode == "bus_fill":
            waiting = sum(int(q.get("count", 0)) for q in data.get("queues", []))
            difficulty = f"{waiting} riders"
        elif mode == "save_me":
            difficulty = f"{len(data.get('pins', []))} pins"
        rows.append({"index": index, "id": level.get("id", "?"), "name": level.get("name", "?"), "mode": mode, "difficulty": difficulty})
    return rows
