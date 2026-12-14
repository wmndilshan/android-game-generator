"""Game IR Schema - Source of truth contract between User / Planner / Coding Agent / Godot / Tests"""
import json
from pathlib import Path
from typing import Any, Dict

from gamefactory.core.config import IR_PATH

DEFAULT_SCHEMA_VERSION = "1.0"

REQUIRED_GAME_FIELDS = ["title", "genre", "dimension", "camera"]
REQUIRED_PLAYER_FIELDS = ["type"]
REQUIRED_WORLD_FIELDS = []

def get_default_ir() -> Dict[str, Any]:
    return {
        "schema_version": DEFAULT_SCHEMA_VERSION,
        "game": {
            "title": "Untitled Game",
            "genre": ["action"],
            "dimension": "3D",
            "camera": "third_person",
            "orientation": "landscape"
        },
        "player": {
            "type": "character",
            "movement": "third_person",
            "health": 100,
            "speed": 5.0,
            "weapons": ["pistol"]
        },
        "world": {
            "environment": "forest",
            "levels": 1,
            "lighting": "day"
        },
        "entities": [],
        "mechanics": ["movement", "health"],
        "ui": ["health_bar"],
        "audio": [],
        "input": {
            "move": "virtual_joystick",
            "look": "drag",
            "attack": "button",
            "jump": "button"
        },
        "win_condition": {"type": "boss_defeated"},
        "lose_condition": {"type": "player_health_zero"},
        "assets": [],
        "android": {
            "package": "com.example.game",
            "version": "1.0.0",
            "orientation": "landscape"
        }
    }

def create_ir_from_prompt(prompt: str, parsed: Dict[str, Any]) -> Dict[str, Any]:
    """Convert parsed natural language into IR. parsed is result of NLU."""
    ir = get_default_ir()
    for key in ["game", "player", "world", "entities", "mechanics", "ui", "audio", "input", "win_condition", "lose_condition"]:
        if key in parsed:
            if isinstance(parsed[key], dict) and isinstance(ir.get(key), dict):
                ir[key].update(parsed[key])
            else:
                ir[key] = parsed[key]
    if "title" in parsed:
        ir["game"]["title"] = parsed["title"]
    return ir

def save_ir(ir: Dict[str, Any], path: str = str(IR_PATH)):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w") as f:
        json.dump(ir, f, indent=2)
    return p

def load_ir(path: str = str(IR_PATH)) -> Dict[str, Any]:
    p = Path(path)
    if not p.exists():
        return get_default_ir()
    with open(p) as f:
        return json.load(f)

def generate_input_manifest(game_ir: Dict[str, Any]) -> Dict[str, Any]:
    """
    Derives structured runtime input manifest from Game IR.
    Eliminates hardcoded screen coordinates and enables runtime control discovery.
    """
    mechanics = set(game_ir.get("mechanics", []))
    input_cfg = game_ir.get("input", {})
    manifest = {
        "manifest_version": "1.0",
        "game_id": game_ir.get("game", {}).get("title", "game").lower().replace(" ", "_"),
        "dimension": game_ir.get("game", {}).get("dimension", "3D"),
        "display": {
            "orientation": game_ir.get("game", {}).get("orientation", "portrait"),
            "aspect_ratio": "dynamic"
        },
        "controls": {},
        "regions": {
            "bottom_left": {"normalized": [0.20, 0.82], "radius": 0.15},
            "bottom_right": {"normalized": [0.85, 0.82], "radius": 0.12},
            "bottom_center": {"normalized": [0.50, 0.88], "radius": 0.10},
            "center_left": {"normalized": [0.15, 0.50], "radius": 0.12},
            "center_right": {"normalized": [0.85, 0.50], "radius": 0.12},
            "screen_center": {"normalized": [0.50, 0.50], "radius": 0.20},
            "top_right": {"normalized": [0.88, 0.12], "radius": 0.08}
        }
    }

    if "movement" in mechanics or "move" in input_cfg:
        manifest["controls"]["move_forward"] = {"type": "virtual_joystick", "region": "bottom_left", "direction": "up", "normalized_bounds": {"x": 0.05, "y": 0.67, "width": 0.30, "height": 0.30}}
        manifest["controls"]["move_backward"] = {"type": "virtual_joystick", "region": "bottom_left", "direction": "down", "normalized_bounds": {"x": 0.05, "y": 0.67, "width": 0.30, "height": 0.30}}
        manifest["controls"]["move_left"] = {"type": "virtual_joystick", "region": "bottom_left", "direction": "left", "normalized_bounds": {"x": 0.05, "y": 0.67, "width": 0.30, "height": 0.30}}
        manifest["controls"]["move_right"] = {"type": "virtual_joystick", "region": "bottom_left", "direction": "right", "normalized_bounds": {"x": 0.05, "y": 0.67, "width": 0.30, "height": 0.30}}

    if "steering" in mechanics or "driving" in mechanics or "steer" in input_cfg:
        manifest["controls"]["steer_left"] = {"type": "button", "region": "bottom_left", "normalized": [0.15, 0.85], "normalized_bounds": {"x": 0.07, "y": 0.77, "width": 0.16, "height": 0.16}}
        manifest["controls"]["steer_right"] = {"type": "button", "region": "bottom_left", "normalized": [0.35, 0.85], "normalized_bounds": {"x": 0.27, "y": 0.77, "width": 0.16, "height": 0.16}}

    if "acceleration" in mechanics or "driving" in mechanics or "throttle" in input_cfg:
        manifest["controls"]["accelerate"] = {"type": "button", "region": "bottom_right", "normalized": [0.88, 0.85], "normalized_bounds": {"x": 0.80, "y": 0.77, "width": 0.16, "height": 0.16}}

    if "braking" in mechanics or "driving" in mechanics or "brake" in input_cfg:
        manifest["controls"]["brake"] = {"type": "button", "region": "bottom_center", "normalized": [0.50, 0.88], "normalized_bounds": {"x": 0.42, "y": 0.80, "width": 0.16, "height": 0.16}}

    if "jumping" in mechanics or "jump" in input_cfg:
        manifest["controls"]["jump"] = {"type": "button", "region": "bottom_right", "normalized": [0.85, 0.88], "normalized_bounds": {"x": 0.77, "y": 0.80, "width": 0.16, "height": 0.16}}

    if "attack" in mechanics or "combat" in mechanics or "attack" in input_cfg:
        manifest["controls"]["attack"] = {"type": "button", "region": "bottom_right", "normalized": [0.85, 0.72], "normalized_bounds": {"x": 0.77, "y": 0.64, "width": 0.16, "height": 0.16}}

    if "shooting" in mechanics or "shoot" in input_cfg:
        manifest["controls"]["shoot"] = {"type": "button", "region": "bottom_right", "normalized": [0.85, 0.72], "normalized_bounds": {"x": 0.77, "y": 0.64, "width": 0.16, "height": 0.16}}

    if "collectibles" in mechanics or "coins" in mechanics or "interact" in input_cfg:
        manifest["controls"]["interact"] = {"type": "tap", "region": "screen_center", "normalized": [0.50, 0.50], "normalized_bounds": {"x": 0.40, "y": 0.40, "width": 0.20, "height": 0.20}}

    if "restart" in mechanics or "score" in mechanics:
        manifest["controls"]["restart"] = {"type": "button", "region": "screen_center", "normalized": [0.50, 0.50], "normalized_bounds": {"x": 0.40, "y": 0.40, "width": 0.20, "height": 0.20}}

    return manifest

