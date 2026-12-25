"""Human/agent-friendly level pack editing used by `gamefactory levels`.

The editor wraps ``levels.json`` with small, validated operations so level packs
can be edited from the CLI without hand-writing JSON:

    gamefactory levels list
    gamefactory levels show 3
    gamefactory levels set 3 name="Hard pour" data.capacity=4
    gamefactory levels add --copy 3
    gamefactory levels remove 2
    gamefactory levels move 4 up

Every save re-validates the pack; hard errors refuse to write unless ``force``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from gamefactory.levels.schema import MODES, normalize_pack, validate_pack


def _parse_value(raw: Any) -> Any:
    text = str(raw).strip()
    try:
        return json.loads(text)
    except ValueError:
        return text


def _set_dotted(target: Dict[str, Any], dotted: str, value: Any) -> None:
    keys = dotted.split(".")
    node = target
    for key in keys[:-1]:
        if not isinstance(node.get(key), dict):
            node[key] = {}
        node = node[key]
    node[keys[-1]] = value


class LevelEditor:
    """Edit a levels.json file in place, validating before every save."""

    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.pack: Dict[str, Any] = {"version": 1, "levels": []}

    # -- loading ----------------------------------------------------------

    def load(self) -> bool:
        if not self.path.is_file():
            return False
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        self.pack = normalize_pack(raw)
        return bool(self.pack.get("levels"))

    def save(self, force: bool = False) -> Tuple[bool, List[str]]:
        errors, _ = validate_pack(self.pack)
        if errors and not force:
            return False, errors
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.pack, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return True, errors

    # -- queries ----------------------------------------------------------

    def count(self) -> int:
        return len(self.pack.get("levels", []))

    def level(self, index: int) -> Optional[Dict[str, Any]]:
        levels = self.pack.get("levels", [])
        if 0 <= index < len(levels):
            return levels[index]
        return None

    def require(self, index: int) -> Dict[str, Any]:
        level = self.level(index)
        if level is None:
            raise IndexError(f"level index {index} out of range (0..{max(self.count() - 1, 0)})")
        return level

    # -- operations --------------------------------------------------------

    def set_field(self, index: int, assignments: List[Tuple[str, str]]) -> Dict[str, Any]:
        level = self.require(index)
        for dotted, raw in assignments:
            _set_dotted(level, dotted, _parse_value(raw))
        return level

    def add(self, mode: Optional[str] = None, copy_index: Optional[int] = None) -> Dict[str, Any]:
        if copy_index is not None:
            source = self.require(copy_index)
            level = json.loads(json.dumps(source))
        else:
            from gamefactory.levels.generate import generate_level

            level = generate_level(mode or "water_sort", self.count(), 7)
        level["id"] = f"{level.get('id', 'level')}-{self.count() + 1:02d}"
        self.pack.setdefault("levels", []).append(level)
        return level

    def remove(self, index: int) -> Dict[str, Any]:
        level = self.require(index)
        self.pack["levels"].pop(index)
        return level

    def move(self, index: int, direction: str) -> int:
        level_count = self.count()
        if direction not in ("up", "down"):
            raise ValueError("direction must be 'up' or 'down'")
        self.require(index)
        swap = index - 1 if direction == "up" else index + 1
        if swap < 0 or swap >= level_count:
            return index
        levels = self.pack["levels"]
        levels[index], levels[swap] = levels[swap], levels[index]
        return swap

    def generate_pack(self, mode: str, count: int, seed: int) -> Dict[str, Any]:
        from gamefactory.levels.generate import generate_pack

        if mode != "auto" and mode not in MODES:
            raise ValueError(f"unknown mode {mode!r}; use auto or one of {list(MODES)}")
        self.pack = generate_pack(mode, count, seed)
        return self.pack
