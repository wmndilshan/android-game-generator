"""
Game IR Validator
"""
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from gamefactory.core.config import GAME_DIR, IR_PATH

VALID_DIMENSIONS = ["2D", "3D"]
VALID_CAMERAS = ["first_person", "third_person", "top_down", "side", "side_scroller", "fixed", "isometric", "follow", "chase_cam"]
VALID_GENRES = ["survival", "action", "platformer", "puzzle", "racing", "shooter", "adventure", "rpg", "endless_runner", "strategy"]
VALID_MECHANICS = [
    "movement", "shooting", "attack", "jumping", "platforms", "falling_death",
    "checkpoints", "steering", "acceleration", "braking", "lap", "score", "obstacles",
    "death", "restart", "enemy_chase", "enemies", "health", "coins", "collectibles",
    "boss", "crafting", "inventory", "driving", "win_condition"
]

def validate_game_ir(ir: Dict[str, Any]) -> Tuple[bool, List[str], Dict[str, Any]]:
    errors = []
    warnings = []

    if "schema_version" not in ir:
        errors.append("Missing schema_version")

    if "game" not in ir:
        errors.append("Missing 'game' section")
    else:
        g = ir["game"]
        if "title" not in g or not g["title"]:
            errors.append("game.title is required")
        if "dimension" in g and g["dimension"] not in VALID_DIMENSIONS:
            errors.append(f"Invalid dimension {g['dimension']}, must be 2D or 3D")
        if "camera" in g and g["camera"] not in VALID_CAMERAS:
            warnings.append(f"Uncommon camera {g['camera']}")

    if "player" not in ir:
        errors.append("Missing 'player' section")

    if "input" not in ir:
        warnings.append("Missing input definition - mobile controls may be incomplete")
    else:
        if ir.get("game", {}).get("dimension") == "3D":
            for req in ["move", "look"]:
                if req not in ir["input"]:
                    warnings.append(f"Missing mobile input mapping for {req}")

    if "win_condition" not in ir:
        warnings.append("Missing win_condition")
    if "lose_condition" not in ir:
        warnings.append("Missing lose_condition")

    if "entities" in ir and not isinstance(ir["entities"], list):
        errors.append("entities must be a list")

    validation_report = {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "checked_at": str(Path.cwd())
    }

    return len(errors) == 0, errors + warnings, validation_report

def validate_and_save_report(ir_path: str = str(IR_PATH), report_path: str = str(GAME_DIR / "ir" / "validation.json")):
    with open(ir_path) as f:
        ir = json.load(f)
    valid, messages, report = validate_game_ir(ir)

    p = Path(report_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w") as f:
        json.dump(report, f, indent=2)

    return valid, messages, report
