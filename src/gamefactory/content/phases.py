import json
import re
from typing import Any, Dict, List

from gamefactory.core.config import GAME_DIR, IR_PATH, PROJECT_PATH

GENRE_WORDS = {
    "racing": ("racing", "race", "racer", "kart", "drift", "driving", "car"),
    "runner": ("runner", "endless", "dash"),
    "platformer": ("platformer", "platform", "parkour", "climb", "hopper"),
    "puzzle": ("puzzle", "match", "logic"),
    "fill": ("bottle", "water sort", "liquid sort", "sort", "pour", "fill", "bus", "boarding", "queue", "save me", "pull the pin", "pull pin", "pin pull", "pin rescue", "rescue", "hyper casual", "hyper-casual", "match-3", "sokoban", "sorting"),
    "survival": ("survival", "survive", "zombie", "wave"),
    "shooter": ("shooter", "shoot", "fps", "gun", "blaster", "sniper"),
    "action": ("action", "fight", "combat", "sword", "dungeon", "crawler"),
    "adventure": ("adventure", "explore", "exploration"),
    "horror": ("horror", "haunted", "scary"),
    "story": ("episode", "romance", "dating", "visual novel", "interactive story", "decision", "choices", "drama", "love story"),
}
ENVIRONMENTS = ("seaside", "coast", "harbor", "village", "factory", "swamp", "volcano", "farm", "forest", "desert", "city", "space", "dungeon", "island", "snow", "jungle", "canyon", "beach", "mountain", "cave", "arctic", "town", "ocean", "moon")
ENEMY_WORDS = ("zombie", "monster", "robot", "alien", "skeleton", "soldier", "bandit", "ghost", "demon", "drone", "slime", "bug", "spider", "wolf", "pirate", "ninja", "goblin", "enemy", "enemies")
COLLECTIBLE_WORDS = ("coin", "gem", "star", "crystal", "orb", "treasure", "fruit", "key", "collect", "pickup")
TITLE_NOUN = {"racing": "Racer", "runner": "Runner", "platformer": "Hopper", "puzzle": "Puzzle", "fill": "Fill", "survival": "Survival", "shooter": "Shooter", "action": "Quest", "adventure": "Expedition", "horror": "Nights", "story": "Stories"}


def _has(text: str, words: tuple) -> bool:
    return any(re.search(rf"\b{re.escape(word)}s?\b", text) for word in words)


def phase1_understand(prompt: str) -> Dict[str, Any]:
    """Rule-based reading of the prompt (used offline and as the base the LLM refines): genre, camera, setting, entities and goals."""
    text = prompt.lower()
    genres = [genre for genre, words in GENRE_WORDS.items() if _has(text, words)] or ["action"]
    dimension = "2D" if re.search(r"\b2d\b|\bside[- ]scroll", text) else "3D"
    if _has(text, ("first person", "first-person", "fps")):
        camera = "first_person"
    elif _has(text, ("top down", "top-down", "twin-stick", "isometric")):
        camera = "top_down"
    elif "platformer" in genres or re.search(r"\bside\b|side[- ]scroll", text):
        camera = "side"
    elif "fill" in genres:
        camera = "fixed"
    else:
        camera = "third_person"
    if "fill" in genres:
        dimension = "2D"
    environment = next((env for env in ENVIRONMENTS if re.search(rf"\b{env}\b", text)), "forest")

    entities: List[Dict[str, Any]] = []
    enemy_word = next((w for w in ENEMY_WORDS if re.search(rf"\b{w}s?\b", text)), None)
    if enemy_word and enemy_word not in ("enemy", "enemies"):
        entities.append({"id": enemy_word, "type": "enemy", "health": 40, "behavior": "chase_player"})
    elif enemy_word:
        entities.append({"id": "enemy", "type": "enemy", "health": 40, "behavior": "chase_player"})
    if re.search(r"\bboss\b", text):
        entities.append({"id": "boss", "type": "boss", "health": 500, "behavior": "chase_player"})
    collectible_word = next((w for w in COLLECTIBLE_WORDS if re.search(rf"\b{w}s?\b", text)), None)
    if collectible_word:
        entities.append({"id": collectible_word if collectible_word not in ("collect", "pickup") else "token", "type": "collectible"})

    mechanics = ["movement", "health"]
    if _has(text, ("shoot", "gun", "fps", "shooter", "blaster")) or enemy_word:
        mechanics.append("shooting")
    if _has(text, ("jump", "platform", "parkour", "climb")):
        mechanics.append("jumping")
    if collectible_word:
        mechanics.append("collectibles")
    if "boss" in text:
        mechanics.append("boss")

    primary = next((g for g in genres if g in TITLE_NOUN), "action")
    title = f"{environment.title()} {TITLE_NOUN[primary]}"
    if "story" in genres:
        win = {"type": "story_complete"}
    elif "racing" in genres:
        win = {"type": "laps"}
    elif "runner" in genres:
        win = {"type": "distance"}
    elif "platformer" in genres:
        win = {"type": "reach_goal"}
    elif "boss" in text:
        win = {"type": "boss_defeated"}
    elif _has(text, ("survive", "survival", "waves")):
        win = {"type": "survive"}
    elif collectible_word and not enemy_word:
        win = {"type": "collect_all"}
    else:
        win = {"type": "kill_all"}

    orientation = "portrait" if "runner" in genres or "story" in genres or "fill" in genres else "landscape"
    ui = ["health_bar"] + (["score"] if collectible_word else []) + (["boss_health_bar"] if "boss" in text else [])
    if "fill" in genres:
        ui = ["score", "level_label"]
        # Carry the specific fill-family mode into the IR so scaffolding
        # (gamefactory.levels) can generate the right level pack.
        mode = ""
        if _has(text, ("bottle", "water sort", "liquid", "pour", "sort")):
            mode = "water_sort"
        elif _has(text, ("bus", "boarding", "seats", "queue")):
            mode = "bus_fill"
        elif _has(text, ("save me", "pull the pin", "pull pin", "pin", "rescue")):
            mode = "save_me"
        return {
            "title": title,
            "game": {"title": title, "genre": genres, "dimension": dimension, "camera": camera, "orientation": orientation},
            "player": {"type": "character", "movement": "tap", "health": 100, "speed": 5.0},
            "world": {"environment": environment, "levels": 1, "lighting": "day"},
            "entities": entities,
            "mechanics": mechanics + ["taps", "levels"] + ([mode] if mode else []),
            "ui": ui,
            "audio": ["background_music"],
            "input": {"move": "tap", "look": "none", "action": "tap", "jump": "none"},
            "win_condition": win,
            "lose_condition": {"type": "hazards"},
        }
    return {
        "title": title,
        "game": {"title": title, "genre": genres, "dimension": dimension, "camera": camera, "orientation": orientation},
        "player": {"type": "character", "movement": camera, "health": 100, "speed": 5.0},
        "world": {"environment": environment, "levels": 1, "lighting": "day"},
        "entities": entities,
        "mechanics": mechanics,
        "ui": ui,
        "audio": ["background_music"],
        "input": {"move": "virtual_joystick", "look": "drag", "action": "button", "jump": "button"},
        "win_condition": win,
        "lose_condition": {"type": "player_health_zero"},
    }


def phase2_plan(parsed: Dict[str, Any]) -> Dict[str, Any]:
    from gamefactory.ir.schema import create_ir_from_prompt, save_ir

    ir = create_ir_from_prompt("", parsed)
    save_ir(ir, str(IR_PATH))
    project_ir = PROJECT_PATH / ".game" / "ir" / "game.json"
    project_ir.parent.mkdir(parents=True, exist_ok=True)
    project_ir.write_text(json.dumps(ir, indent=2))
    return ir


def phase3_template_selection(ir: Dict[str, Any]) -> str:
    from gamefactory.templates.registry import get_template_info, select_template

    template_id = select_template(ir)
    selection_path = GAME_DIR / "ir" / "template_selection.json"
    selection_path.parent.mkdir(parents=True, exist_ok=True)
    selection_path.write_text(json.dumps({"selected": template_id, "info": get_template_info(template_id)}, indent=2))
    return template_id
