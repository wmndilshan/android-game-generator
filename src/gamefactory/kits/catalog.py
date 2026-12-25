"""Kit catalog: genre kits, keyword routing, palettes, asset role helpers."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

KIT_DIR = Path(__file__).resolve().parent / "gd"

KITS = {
    "shooter": {"script": "Shooter.gd", "orientation": "landscape"},
    "racing": {"script": "Racing.gd", "orientation": "landscape"},
    "runner": {"script": "Runner.gd", "orientation": "portrait"},
    "platformer": {"script": "Platformer.gd", "orientation": "landscape"},
    "blank": {"script": "Blank.gd", "orientation": "landscape"},
    "story": {"script": "Story.gd", "orientation": "portrait"},
    "puzzle2d": {"script": "Puzzle2D.gd", "orientation": "portrait"},
}

KEYWORDS = {
    "story": ("story", "episode", "romance", "dating", "visual novel", "interactive story", "decision", "choices matter", "drama", "love story", "relationship"),
    "racing": ("racing", "race", "kart", "drift", "driving", "car "),
    "runner": ("runner", "endless", "infinite run", "dash"),
    "platformer": ("platform", "parkour", "climb", "hop", "jumper"),
    # 2D fill/puzzle family (bottle fill, water sort, bus fill, colour bus, save me/pull pin, match-3 ...).
    # Checked before blank so puzzle prompts stop landing on the 3D orb-collection baseline.
    "puzzle2d": (
        "bottle fill", "bottle sort", "bottle", "water sort", "liquid sort", "sort puzzle", "sort game", "sort",
        "bus fill", "bus filling", "bus", "color bus", "colour bus", "fill the bus", "filling", "fill",
        "save me", "saveme", "pull the pin", "pull pin", "pin pull", "pin rescue", "rescue the",
        "hyper casual", "hyper-casual", "hypercasual", "2d puzzle", "2d game", "puzzle game",
        "puzzle", "match-3", "match3", "match three", "sokoban", "vector style",
    ),
    # Keep blank narrow: adventure/survival without combat cues fall through to shooter defaults otherwise.
    "blank": ("tycoon", "idle clicker", "card game", "board game", "sandbox builder"),
}

PALETTES: Dict[str, Dict[str, str]] = {
    # Warm frontier heartland: amber haze, sage meadows, ochre bark/earth.
    "forest": {
        "sky_top": "#4a6fa3",
        "sky_horizon": "#e8c49a",
        "ground": "#5a7340",
        "accent": "#8a6238",
        "enemy": "#a63a3a",
        "player": "#3a78c9",
        "collectible": "#ffcf3a",
        "sun": "#ffd6a0",
        "foliage": "#4a7a38",
        "mud": "#6b5338",
        "rock": "#7a7468",
        "dry_grass": "#9a8a4a",
    },
    "desert": {"sky_top": "#6fa4d6", "sky_horizon": "#f0dcb0", "ground": "#c19a5b", "accent": "#a8743a", "enemy": "#8a3a2a", "player": "#2f6fb5", "collectible": "#4fd0c0", "sun": "#fff2d2", "foliage": "#6f8a4a", "mud": "#a88858", "rock": "#9a8a72", "dry_grass": "#c4a86a"},
    "city": {"sky_top": "#3b4c6b", "sky_horizon": "#9aa6b8", "ground": "#4a4d55", "accent": "#e0a030", "enemy": "#b03a5a", "player": "#3aa0d0", "collectible": "#ffd23a", "sun": "#fff6e8", "foliage": "#5a7a4a"},
    "space": {"sky_top": "#050818", "sky_horizon": "#2a1f4d", "ground": "#2b2f45", "accent": "#7ad0ff", "enemy": "#d04a8a", "player": "#4ad0a0", "collectible": "#ffe45a", "sun": "#cfd8ff", "foliage": "#4a8a8a"},
    "dungeon": {"sky_top": "#14110f", "sky_horizon": "#2c241d", "ground": "#4a4038", "accent": "#c08a3a", "enemy": "#7a9a4a", "player": "#4a7ac0", "collectible": "#ffcf3a", "sun": "#ffcc99", "foliage": "#5a6a3a"},
    "island": {"sky_top": "#3f9ae0", "sky_horizon": "#bfe6f0", "ground": "#c9b27a", "accent": "#2f8f5a", "enemy": "#b84a3a", "player": "#2f6ad0", "collectible": "#ff8fa0", "sun": "#fff4dc", "foliage": "#2f8f4a"},
    "snow": {"sky_top": "#3f6ea8", "sky_horizon": "#b9cde0", "ground": "#8fa6bb", "accent": "#4f5f78", "enemy": "#6a4a8a", "player": "#d04a3a", "collectible": "#ffc83a", "sun": "#ffffff", "foliage": "#3f6f55"},
}
PALETTES["dead forest"] = {**PALETTES["forest"], "sky_top": "#6c7480", "sky_horizon": "#b8bcb4", "ground": "#53584a", "enemy": "#8a3a3a"}
ENVIRONMENT_ALIASES = {"seaside": "island", "coast": "island", "harbor": "city", "village": "forest", "factory": "city", "swamp": "forest", "volcano": "desert", "farm": "forest", "jungle": "forest", "woods": "forest", "town": "city", "street": "city", "canyon": "desert", "beach": "island", "ocean": "island", "arctic": "snow", "mountain": "snow", "alpine": "snow", "moon": "space", "galaxy": "space", "cave": "dungeon"}


def _text(ir: Dict[str, Any]) -> str:
    game = ir.get("game", {})
    genre = game.get("genre", [])
    genre = " ".join(genre) if isinstance(genre, list) else str(genre)
    return " ".join([genre, " ".join(ir.get("mechanics", [])), game.get("title", ""), ir.get("world", {}).get("environment", "")]).lower() + " "


def choose_kit(ir: Dict[str, Any]) -> Dict[str, str]:
    """Pick the gameplay kit and camera that best fit the Game IR."""
    declared = ir.get("game", {}).get("kit")
    if declared in KITS:
        camera = ir.get("game", {}).get("camera", "third_person")
        if declared == "shooter":
            return {"kit": "shooter", "camera": camera if camera in ("first_person", "third_person", "top_down") else "third_person"}
        return {"kit": declared, "camera": {"platformer": "side", "blank": "top_down", "story": "fixed", "puzzle2d": "fixed"}.get(declared, "chase")}
    text = _text(ir)
    for kit, words in KEYWORDS.items():
        if any(word in text for word in words):
            return {"kit": kit, "camera": {"platformer": "side", "blank": "top_down", "story": "fixed", "puzzle2d": "fixed"}.get(kit, "chase")}
    camera = ir.get("game", {}).get("camera", "third_person")
    if camera not in ("first_person", "third_person", "top_down"):
        camera = "third_person"
    return {"kit": "shooter", "camera": camera}


def _palette(environment: str) -> Dict[str, str]:
    env = environment.lower()
    env = ENVIRONMENT_ALIASES.get(env, env)
    return PALETTES.get(env, PALETTES["forest"])


def _plural(word: str) -> str:
    word = re.sub(r"[_-]+", " ", word).strip().title()
    return word if word.endswith("s") else word + "s"


def _entities(ir: Dict[str, Any], kinds: tuple) -> List[Dict[str, Any]]:
    return [e for e in ir.get("entities", []) if e.get("type") in kinds]


def _scene_paths(assets: List[Dict[str, Any]]) -> List[str]:
    scenes: List[str] = []
    for asset in assets:
        installed = asset.get("installed", {})
        if asset.get("kind") == "model" and installed.get("scene"):
            scenes.append(installed["scene"])
        elif asset.get("kind") == "pack" and installed.get("scenes"):
            scenes += [path.strip() for path in installed["scenes"].split(",") if path.strip()][:60]
    return scenes


def _actors(assets: List[Dict[str, Any]]) -> Dict[str, str]:
    actors: Dict[str, str] = {}
    for asset in assets:
        role = asset.get("role") or ""
        if asset.get("kind") == "character" and role.startswith("character:") and asset.get("installed", {}).get("scene"):
            actors[role.split(":", 1)[1]] = asset["installed"]["scene"]
    return actors


def _furniture(assets: List[Dict[str, Any]]) -> Dict[str, str]:
    furniture: Dict[str, str] = {}
    for asset in assets:
        role = asset.get("role") or ""
        if role.startswith("furniture:") and asset.get("installed", {}).get("scene"):
            furniture[role.split(":", 1)[1]] = asset["installed"]["scene"]
    return furniture


def _hdri(assets: List[Dict[str, Any]]) -> Optional[str]:
    for asset in assets:
        if asset.get("kind") == "hdri" and asset.get("installed", {}).get("hdri"):
            return asset["installed"]["hdri"]
    return None


def _surfaces(assets: List[Dict[str, Any]]) -> Dict[str, str]:
    """Role -> material path for installed PBR textures (ground, road, rock, wall)."""
    surfaces: Dict[str, str] = {}
    for asset in assets:
        material = asset.get("installed", {}).get("material")
        if asset.get("kind") == "texture" and material:
            surfaces.setdefault(asset.get("role") or "ground", material)
    return surfaces


def _material(assets: List[Dict[str, Any]]) -> Optional[str]:
    return _surfaces(assets).get("ground")


