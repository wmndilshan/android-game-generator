"""Owned world-generation recipes for Godot kits.

Inspired by staged procedural-world research (seeded terrain, rivers, constrained
scatter) and cinematic outdoor composition ideas, but implemented from scratch for
Game Factory — no third-party source copied.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from gamefactory.content.worldgen.rng import SeededRNG, hash_seed

# Environment → playable outdoor preset. Story/city/space stay minimal.
PRESETS: Dict[str, Dict[str, Any]] = {
    # Rolling heartland: soft valleys, layered vegetation, meandering water.
    "heartland": {
        "style": "cinematic",
        "hills": 3.8,
        "noise_frequency": 0.011,
        "octaves": 5,
        "macro_scale": 0.38,
        "detail_scale": 2.4,
        "valley_bias": 0.55,
        "river": True,
        "grass": 7200,
        "tall_grass": 2200,
        "trees": 72,
        "bushes": 55,
        "ridge_rocks": 28,
        "clouds": 7,
        "water_plane": False,
        "terrain_step": 2.0,
    },
    "forest_hills": {
        "style": "cinematic",
        "hills": 3.2,
        "noise_frequency": 0.013,
        "octaves": 5,
        "macro_scale": 0.42,
        "detail_scale": 2.2,
        "valley_bias": 0.45,
        "river": True,
        "grass": 5600,
        "tall_grass": 1600,
        "trees": 58,
        "bushes": 40,
        "ridge_rocks": 18,
        "clouds": 5,
        "water_plane": False,
        "terrain_step": 2.2,
    },
    "dead_forest": {
        "style": "natural",
        "hills": 2.4,
        "noise_frequency": 0.016,
        "octaves": 4,
        "macro_scale": 0.5,
        "detail_scale": 2.0,
        "valley_bias": 0.3,
        "river": False,
        "grass": 1600,
        "tall_grass": 400,
        "trees": 40,
        "bushes": 18,
        "ridge_rocks": 22,
        "clouds": 3,
        "water_plane": False,
        "terrain_step": 2.5,
    },
    "desert_dunes": {
        "style": "natural",
        "hills": 2.2,
        "noise_frequency": 0.01,
        "octaves": 4,
        "macro_scale": 0.35,
        "detail_scale": 1.6,
        "valley_bias": 0.2,
        "river": False,
        "grass": 500,
        "tall_grass": 180,
        "trees": 10,
        "bushes": 8,
        "ridge_rocks": 24,
        "clouds": 4,
        "water_plane": False,
        "terrain_step": 2.8,
    },
    "island_coast": {
        "style": "cinematic",
        "hills": 2.4,
        "noise_frequency": 0.014,
        "octaves": 4,
        "macro_scale": 0.45,
        "detail_scale": 2.0,
        "valley_bias": 0.35,
        "river": True,
        "grass": 3200,
        "tall_grass": 900,
        "trees": 34,
        "bushes": 24,
        "ridge_rocks": 14,
        "clouds": 6,
        "water_plane": True,
        "terrain_step": 2.4,
    },
    "alpine": {
        "style": "cinematic",
        "hills": 4.6,
        "noise_frequency": 0.012,
        "octaves": 5,
        "macro_scale": 0.32,
        "detail_scale": 2.6,
        "valley_bias": 0.5,
        "river": True,
        "grass": 1200,
        "tall_grass": 500,
        "trees": 28,
        "bushes": 16,
        "ridge_rocks": 36,
        "clouds": 8,
        "water_plane": False,
        "terrain_step": 2.2,
    },
    "city_plaza": {
        "style": "minimal",
        "hills": 0.0,
        "noise_frequency": 0.02,
        "octaves": 2,
        "macro_scale": 1.0,
        "detail_scale": 1.0,
        "valley_bias": 0.0,
        "river": False,
        "grass": 0,
        "tall_grass": 0,
        "trees": 6,
        "bushes": 0,
        "ridge_rocks": 0,
        "clouds": 0,
        "water_plane": False,
        "terrain_step": 4.0,
    },
    "barren": {
        "style": "minimal",
        "hills": 1.2,
        "noise_frequency": 0.02,
        "octaves": 2,
        "macro_scale": 0.6,
        "detail_scale": 1.5,
        "valley_bias": 0.15,
        "river": False,
        "grass": 0,
        "tall_grass": 0,
        "trees": 4,
        "bushes": 0,
        "ridge_rocks": 10,
        "clouds": 0,
        "water_plane": False,
        "terrain_step": 3.5,
    },
}

ENV_TO_PRESET = {
    "forest": "heartland",
    "dead forest": "dead_forest",
    "desert": "desert_dunes",
    "island": "island_coast",
    "snow": "alpine",
    "city": "city_plaza",
    "space": "barren",
    "dungeon": "barren",
}


def choose_preset(environment: str, kit: str) -> str:
    env = environment.lower().strip()
    if kit in ("runner", "platformer", "story"):
        # Side/portrait kits keep a lighter world; recipe still fills props/clearance.
        return "city_plaza" if kit == "story" else ENV_TO_PRESET.get(env, "heartland")
    if kit == "racing":
        return "desert_dunes" if "desert" in env else "forest_hills"
    return ENV_TO_PRESET.get(env, "heartland")


def build_world_recipe(
    *,
    seed: int,
    environment: str = "forest",
    kit: str = "shooter",
    half_size: Optional[float] = None,
    prop_count: int = 40,
    look_tier: str = "standard",
) -> Dict[str, Any]:
    """Build a deterministic world_gen block for game_config.json."""
    rng = SeededRNG(seed)
    preset_name = choose_preset(environment, kit)
    base = dict(PRESETS[preset_name])
    # Slight seeded variation so two titles don't feel identical.
    hills = float(base["hills"]) * rng.float(0.92, 1.14)
    frequency = float(base["noise_frequency"]) * rng.float(0.94, 1.06)
    size = half_size if half_size is not None else {"shooter": 88.0, "blank": 86.0, "racing": 260.0}.get(kit, 72.0)

    grass = int(base["grass"])
    tall_grass = int(base["tall_grass"])
    trees = int(base["trees"])
    bushes = int(base["bushes"])
    ridge_rocks = int(base["ridge_rocks"])
    clouds = int(base["clouds"])
    if look_tier == "low":
        grass = int(grass * 0.28)
        tall_grass = int(tall_grass * 0.2)
        trees = int(trees * 0.4)
        bushes = int(bushes * 0.35)
        ridge_rocks = int(ridge_rocks * 0.4)
        clouds = min(clouds, 2)
        prop_count = min(prop_count, 55)
    elif look_tier == "high":
        # Keep cinematic density, but avoid software-Vulkan stalls.
        grass = min(int(grass * 1.1), 6500)
        tall_grass = min(int(tall_grass * 1.15), 1800)
        trees = min(int(trees * 1.15), 80)
        bushes = min(int(bushes * 1.1), 50)
        ridge_rocks = min(int(ridge_rocks * 1.1), 30)

    river_enabled = bool(base["river"]) and kit not in ("runner", "platformer", "story")
    river = {
        "enabled": river_enabled,
        "width": round(rng.float(3.6, 6.2), 2),
        "depth": round(rng.float(1.0, 1.85), 2),
        "meander": round(rng.float(0.32, 0.62), 2),
        "samples": 36 if base.get("style") == "cinematic" else 28,
        "banks": base.get("style") == "cinematic",
    }

    clear_radius = 10.0 if kit == "shooter" else 7.5
    step = float(base.get("terrain_step", 2.5))
    if look_tier == "low":
        step = max(step, 3.2)
    elif look_tier == "high":
        step = max(1.6, step * 0.85)

    return {
        "enabled": True,
        "seed": hash_seed(seed),
        "preset": preset_name,
        "style": str(base.get("style", "natural")),
        "half_size": round(float(size), 2),
        "hills": round(hills, 3),
        "noise_frequency": round(frequency, 5),
        "octaves": int(base["octaves"]),
        "macro_scale": float(base.get("macro_scale", 0.4)),
        "detail_scale": float(base.get("detail_scale", 2.0)),
        "valley_bias": float(base.get("valley_bias", 0.35)),
        "terrain_step": round(step, 2),
        "river": river,
        "vegetation": {
            "grass": grass,
            "tall_grass": tall_grass,
            "trees": trees,
            "bushes": bushes,
            "min_dist": 2.8 if look_tier != "low" else 3.8,
            "clear_radius": clear_radius,
            "tree_band_inner": 0.22,
            "tree_band_outer": 0.96,
        },
        "props": {
            "count": int(prop_count),
            "inner": 10.0 if kit != "racing" else 105.0,
            "outer": float(size) * (0.95 if kit != "racing" else 0.77),
            "min_dist": 3.6,
            "clear_radius": clear_radius,
            "asset_share": 0.55,
        },
        "ridge_rocks": ridge_rocks,
        "clouds": clouds,
        "water_plane": bool(base["water_plane"]),
    }
