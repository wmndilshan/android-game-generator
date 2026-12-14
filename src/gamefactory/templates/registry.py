"""
Template Registry - Maintains reusable templates
"""


TEMPLATES = {
    "TEMPLATE_2D_PLATFORMER": {
        "dimension": "2D",
        "camera": "side",
        "description": "2D side-scrolling platformer with jump, coins, enemies",
        "mechanics": ["movement", "jumping", "coins", "enemy_patrol", "health"]
    },
    "TEMPLATE_2D_TOP_DOWN": {
        "dimension": "2D",
        "camera": "top_down",
        "description": "Top-down 2D action/adventure",
        "mechanics": ["movement", "shooting", "enemy_chase", "health"]
    },
    "TEMPLATE_2D_ENDLESS_RUNNER": {
        "dimension": "2D",
        "camera": "side",
        "description": "Endless runner with obstacles",
        "mechanics": ["auto_run", "jumping", "obstacles", "coins"]
    },
    "TEMPLATE_2D_PUZZLE": {
        "dimension": "2D",
        "camera": "fixed",
        "description": "Puzzle game",
        "mechanics": ["drag_drop", "puzzle_logic"]
    },
    "TEMPLATE_3D_FIRST_PERSON": {
        "dimension": "3D",
        "camera": "first_person",
        "description": "First person shooter / exploration",
        "mechanics": ["movement", "shooting", "enemy_chase", "health"]
    },
    "TEMPLATE_3D_THIRD_PERSON": {
        "dimension": "3D",
        "camera": "third_person",
        "description": "Third person action adventure",
        "mechanics": ["movement", "jumping", "enemy_chase", "health", "coins"]
    },
    "TEMPLATE_3D_TOP_DOWN": {
        "dimension": "3D",
        "camera": "top_down",
        "description": "3D top-down",
        "mechanics": ["movement", "shooting", "enemy_chase"]
    },
    "TEMPLATE_3D_RACING": {
        "dimension": "3D",
        "camera": "third_person",
        "description": "Racing game",
        "mechanics": ["driving", "lap_system", "coins"]
    },
    "TEMPLATE_3D_SURVIVAL": {
        "dimension": "3D",
        "camera": "third_person",
        "description": "Survival with enemies, weapons, boss",
        "mechanics": ["movement", "shooting", "enemy_chase", "health", "coins", "boss", "weapons"]
    },
    "TEMPLATE_3D_PLATFORMER": {
        "dimension": "3D",
        "camera": "third_person",
        "description": "3D platformer",
        "mechanics": ["movement", "jumping", "coins", "enemy_patrol"]
    }
}

def select_template(game_ir: dict) -> str:
    """Select closest template based on IR"""
    dimension = game_ir.get("game", {}).get("dimension", "3D")
    camera = game_ir.get("game", {}).get("camera", "third_person")
    genre = game_ir.get("game", {}).get("genre", [])

    if isinstance(genre, str):
        genre = [genre]
    genre_str = " ".join(genre).lower()

    if dimension == "3D":
        if "survival" in genre_str or "zombie" in genre_str:
            return "TEMPLATE_3D_SURVIVAL"
        if "racing" in genre_str:
            return "TEMPLATE_3D_RACING"
        if "platform" in genre_str:
            return "TEMPLATE_3D_PLATFORMER"
        if camera == "first_person":
            return "TEMPLATE_3D_FIRST_PERSON"
        if camera == "top_down":
            return "TEMPLATE_3D_TOP_DOWN"
        return "TEMPLATE_3D_THIRD_PERSON"
    else:
        if "platform" in genre_str:
            return "TEMPLATE_2D_PLATFORMER"
        if "runner" in genre_str:
            return "TEMPLATE_2D_ENDLESS_RUNNER"
        if "puzzle" in genre_str:
            return "TEMPLATE_2D_PUZZLE"
        return "TEMPLATE_2D_TOP_DOWN"

def get_template_info(template_id: str) -> dict:
    return TEMPLATES.get(template_id, TEMPLATES["TEMPLATE_3D_THIRD_PERSON"])
