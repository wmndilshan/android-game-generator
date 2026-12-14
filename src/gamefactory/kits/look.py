"""Look presets and quality tiers for kits."""
from __future__ import annotations

from typing import Any, Dict

from gamefactory.kits.catalog import ENVIRONMENT_ALIASES, _text

# Outdoor exploration defaults to golden_hour for a warm cinematic frontier feel.
LOOK_BY_ENVIRONMENT = {
    "forest": "golden_hour",
    "desert": "sunset",
    "city": "sunset",
    "space": "night",
    "dungeon": "night",
    "island": "golden_hour",
    "snow": "overcast",
}
_LOOK_PRESETS = ("daylight", "golden_hour", "sunset", "overcast", "night", "neon")


def _look(ir: Dict[str, Any], environment: str, kit: str) -> Dict[str, Any]:
    text = _text(ir)
    env = ENVIRONMENT_ALIASES.get(environment.lower(), environment.lower())
    preset = LOOK_BY_ENVIRONMENT.get(env, "daylight")
    if any(word in text for word in ("neon", "cyber", "synthwave")):
        preset = "neon"
    elif any(word in text for word in ("dead", "horror", "haunted", "zombie", "grim", "dark")):
        preset = "overcast" if "night" not in text else "night"
    elif "night" in text:
        preset = "night"
    elif any(word in text for word in ("noon", "midday", "bright day")):
        preset = "daylight"
    elif any(word in text for word in ("sunset", "dusk", "golden", "frontier", "western", "wilderness")):
        preset = "golden_hour"
    declared = ir.get("game", {}).get("look_preset")
    # Prefer richer outdoor looks for exploration kits (frontier / golden-hour worlds).
    # Device playtests can still downscale; desktop scaffolds keep the cinematic budget.
    outdoor = env in ("forest", "island", "snow", "desert") and kit in ("shooter", "blank")
    wants_cinematic = any(w in text for w in ("beautiful", "cinematic", "scenic", "wilderness", "frontier", "open world"))
    tier = "high" if outdoor or wants_cinematic else "standard"
    return {"preset": declared if declared in _LOOK_PRESETS else preset, "tier": tier}


