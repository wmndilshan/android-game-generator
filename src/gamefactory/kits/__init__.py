"""Genre kits: choose, configure, and scaffold Godot projects."""
from gamefactory.kits.catalog import (
    ENVIRONMENT_ALIASES,
    KIT_DIR,
    KITS,
    KEYWORDS,
    PALETTES,
    choose_kit,
)
from gamefactory.kits.look import _look
from gamefactory.kits.scaffold import HINTS, PERKS, build_config, scaffold_project

__all__ = [
    "ENVIRONMENT_ALIASES",
    "HINTS",
    "KIT_DIR",
    "KITS",
    "KEYWORDS",
    "PALETTES",
    "PERKS",
    "_look",
    "build_config",
    "choose_kit",
    "scaffold_project",
]
