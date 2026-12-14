"""Bake a full outdoor world: height → erosion → rivers → biomes → scatter.

Produces a portable JSON bake for the Godot world viewer (no gameplay).
Inspired by staged terrain-research pipelines; all code owned / original.
"""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from gamefactory.content.worldgen.architecture.city import generate_city
from gamefactory.content.worldgen.architecture.settlement import place_settlement
from gamefactory.content.worldgen.architecture.town import generate_town
from gamefactory.content.worldgen.biomes import compute_biome_masks
from gamefactory.content.worldgen.erosion import hydraulic_erosion, thermal_erosion
from gamefactory.content.worldgen.heightfield import (
    HeightfieldSpec,
    flatten_pads,
    generate_heightmap,
    sample_height,
)
from gamefactory.content.worldgen.rng import SeededRNG
from gamefactory.content.worldgen.rivers import carve_rivers
from gamefactory.content.worldgen.scatter import place_vegetation

PRESETS: Dict[str, Dict[str, Any]] = {
    "heartland": {
        "size_x": 220.0,
        "size_z": 220.0,
        "res_x": 192,
        "res_z": 192,
        "min_height": 0.0,
        "max_height": 38.0,
        "mountain_density": 0.68,
        "roughness": 0.5,
        "octaves": 6,
        "warp_strength": 0.65,
        "ridge_sharpness": 0.55,
        "valley_depth": 0.5,
        "ridge_network_strength": 0.4,
        "water_level": 4.0,
        "biome": "temperate",
        "river_count": 2,
        "river_width": 9.0,
        "river_depth": 2.6,
        "thermal_iterations": 42,
        "hydraulic_droplets": 4500,
        "trees": 160,
        "bushes": 100,
        "rocks": 55,
        "grass": 4800,
        "buildings": 6,
        "lighting": "golden_hour",
        "camera": {"position": [-48, 42, 62], "target": [8, 4, -12]},
    },
    "alpine": {
        "size_x": 240.0,
        "size_z": 240.0,
        "res_x": 192,
        "res_z": 192,
        "min_height": 0.0,
        "max_height": 48.0,
        "mountain_density": 0.82,
        "roughness": 0.48,
        "octaves": 6,
        "warp_strength": 0.45,
        "ridge_sharpness": 0.75,
        "valley_depth": 0.55,
        "ridge_network_strength": 0.55,
        "water_level": 4.0,
        "biome": "alpine",
        "river_count": 2,
        "river_width": 7.0,
        "river_depth": 3.0,
        "thermal_iterations": 55,
        "hydraulic_droplets": 5500,
        "trees": 120,
        "bushes": 55,
        "rocks": 90,
        "grass": 1400,
        "buildings": 3,
        "lighting": "overcast",
        "camera": {"position": [-70, 55, 80], "target": [0, 10, 0]},
    },
    "tropical": {
        "size_x": 200.0,
        "size_z": 200.0,
        "res_x": 192,
        "res_z": 192,
        "min_height": 0.0,
        "max_height": 16.0,
        "mountain_density": 0.32,
        "roughness": 0.52,
        "octaves": 5,
        "warp_strength": 0.55,
        "ridge_sharpness": 0.35,
        "valley_depth": 0.3,
        "ridge_network_strength": 0.2,
        "water_level": 2.0,
        "biome": "tropical",
        "river_count": 1,
        "river_width": 8.0,
        "river_depth": 2.0,
        "thermal_iterations": 30,
        "hydraulic_droplets": 2500,
        "trees": 200,
        "bushes": 130,
        "rocks": 40,
        "grass": 3600,
        "buildings": 7,
        "lighting": "golden_hour",
        "camera": {"position": [-30, 50, -55], "target": [-20, 2, -10]},
    },
    "city": {
        "size_x": 260.0,
        "size_z": 260.0,
        "res_x": 192,
        "res_z": 192,
        "min_height": 0.0,
        "max_height": 22.0,
        "mountain_density": 0.28,
        "roughness": 0.4,
        "octaves": 5,
        "warp_strength": 0.35,
        "ridge_sharpness": 0.25,
        "valley_depth": 0.2,
        "ridge_network_strength": 0.12,
        "water_level": 2.5,
        "biome": "temperate",
        "river_count": 1,
        "river_width": 7.0,
        "river_depth": 1.8,
        "thermal_iterations": 36,
        "hydraulic_droplets": 2800,
        "trees": 80,
        "bushes": 40,
        "rocks": 20,
        "grass": 1800,
        "buildings": 0,
        "mode": "city",
        "city_blocks_x": 3,
        "city_blocks_z": 3,
        "lighting": "golden_hour",
        "camera": {"position": [0, 55, 70], "target": [0, 4, 0]},
    },
    "town": {
        # Dense open-world town: larger than prior 300² / 25-building pass.
        "size_x": 420.0,
        "size_z": 420.0,
        "res_x": 160,
        "res_z": 160,
        "min_height": 0.0,
        "max_height": 36.0,
        "mountain_density": 0.62,
        "roughness": 0.46,
        "octaves": 5,
        "warp_strength": 0.42,
        "ridge_sharpness": 0.45,
        "valley_depth": 0.32,
        "ridge_network_strength": 0.34,
        "water_level": 2.5,
        "biome": "temperate",
        "river_count": 2,
        "river_width": 6.5,
        "river_depth": 1.8,
        "thermal_iterations": 28,
        "hydraulic_droplets": 2200,
        "trees": 90,
        "bushes": 36,
        "rocks": 22,
        "grass": 900,
        "buildings": 0,
        "mode": "town",
        "lighting": "golden_hour",
        "camera": {"position": [0, 36, 55], "target": [0, 3, 0]},
    },
}


def bake_world(
    *,
    seed: int = 2626,
    preset: str = "heartland",
    out_dir: Optional[Path] = None,
    overrides: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run the full terrain pipeline and optionally write bake files."""
    cfg = dict(PRESETS.get(preset, PRESETS["heartland"]))
    if overrides:
        cfg.update(overrides)
    spec = HeightfieldSpec(
        size_x=float(cfg["size_x"]),
        size_z=float(cfg["size_z"]),
        res_x=int(cfg["res_x"]),
        res_z=int(cfg["res_z"]),
        seed=seed,
        min_height=float(cfg["min_height"]),
        max_height=float(cfg["max_height"]),
        mountain_density=float(cfg["mountain_density"]),
        roughness=float(cfg["roughness"]),
        octaves=int(cfg["octaves"]),
        warp_strength=float(cfg["warp_strength"]),
        ridge_sharpness=float(cfg["ridge_sharpness"]),
        valley_depth=float(cfg["valley_depth"]),
        ridge_network_strength=float(cfg["ridge_network_strength"]),
    )

    heights = generate_heightmap(spec)
    base_min = min(heights)
    base_max = max(heights)
    cell = spec.size_x / spec.res_x
    heights = thermal_erosion(
        heights,
        spec.res_x,
        spec.res_z,
        iterations=int(cfg["thermal_iterations"]),
        talus=max(0.02, cell * 0.045),
        amount=0.45,
    )
    hydro_rng = SeededRNG(f"{seed}:hydro")
    heights = hydraulic_erosion(
        heights,
        spec.res_x,
        spec.res_z,
        hydro_rng,
        droplets=int(cfg["hydraulic_droplets"]),
    )
    # Keep relief in a sane band after erosion.
    lo = base_min - 3.0
    hi = base_max + 1.5
    heights = [lo if h < lo else hi if h > hi else h for h in heights]
    river_rng = SeededRNG(f"{seed}:rivers")
    heights, rivers = carve_rivers(
        heights,
        spec.res_x,
        spec.res_z,
        spec.size_x,
        spec.size_z,
        river_rng,
        river_count=int(cfg["river_count"]),
        river_width=float(cfg["river_width"]),
        river_depth=float(cfg["river_depth"]),
    )
    heights = [lo - 1.5 if h < lo - 1.5 else h for h in heights]

    water_level = float(cfg["water_level"])
    if rivers:
        # Prefer carved river bed level so water sits in channels.
        water_level = min(water_level, min(r["level"] for r in rivers))

    masks, colors = compute_biome_masks(
        heights,
        spec.res_x,
        spec.res_z,
        spec.size_x,
        spec.size_z,
        water_level=water_level,
        biome=str(cfg["biome"]),
        seed=seed,
        breakup=0.65,
    )
    build_rng = SeededRNG(f"{seed}:buildings")
    city_data: Optional[Dict[str, Any]] = None
    buildings: list = []
    clearings: list = []

    mode = str(cfg.get("mode", ""))
    if mode in ("city", "town"):
        if mode == "town":
            city_data = generate_town(
                heights,
                spec.res_x,
                spec.res_z,
                spec.size_x,
                spec.size_z,
                build_rng,
                water_level=water_level,
            )
        else:
            city_data = generate_city(
                heights,
                spec.res_x,
                spec.res_z,
                spec.size_x,
                spec.size_z,
                build_rng,
                water_level=water_level,
                blocks_x=int(cfg.get("city_blocks_x", 3)),
                blocks_z=int(cfg.get("city_blocks_z", 3)),
            )
        buildings = city_data["buildings"]
        pad = city_data["pad"]
        if mode == "town":
            # Firm flat under doors; soft ramp ring so exit to hills isn't a cliff.
            heights = _flatten_town_pad_soft(
                heights,
                spec.res_x,
                spec.res_z,
                spec.size_x,
                spec.size_z,
                float(pad["x"]),
                float(pad["z"]),
                float(pad["y"]),
                float(pad["radius"]),
            )
        else:
            heights = flatten_pads(
                heights,
                spec.res_x,
                spec.res_z,
                spec.size_x,
                spec.size_z,
                [(pad["x"], pad["z"], pad["y"])],
                radius=float(pad["radius"]),
            )
        masks, colors = compute_biome_masks(
            heights,
            spec.res_x,
            spec.res_z,
            spec.size_x,
            spec.size_z,
            water_level=water_level,
            biome=str(cfg["biome"]),
            seed=seed,
            breakup=0.35 if mode == "city" else 0.5,
        )
        colors = _paint_urban_ground(
            colors,
            heights,
            spec.res_x,
            spec.res_z,
            spec.size_x,
            spec.size_z,
            pad["x"],
            pad["z"],
            float(pad["radius"]),
        )
        y_flat = sample_height(
            heights, spec.res_x, spec.res_z, spec.size_x, spec.size_z, pad["x"], pad["z"]
        )
        for b in buildings:
            b["y"] = round(y_flat, 3)
        for lamp in city_data.get("lamps", []):
            lamp["y"] = round(y_flat, 3)
        city_data["center"]["y"] = round(y_flat, 3)
        city_data["spawn"]["y"] = round(y_flat, 3)
        clearings = [(pad["x"], pad["z"], float(pad["radius"]) * 0.92)]
    else:
        buildings = place_settlement(
            heights,
            spec.res_x,
            spec.res_z,
            spec.size_x,
            spec.size_z,
            build_rng,
            count=int(cfg.get("buildings", 0)),
            water_level=water_level,
        )
        if buildings:
            pads = [(b["x"], b["z"], b["y"]) for b in buildings]
            heights = flatten_pads(
                heights,
                spec.res_x,
                spec.res_z,
                spec.size_x,
                spec.size_z,
                pads,
                radius=10.0,
            )
            masks, colors = compute_biome_masks(
                heights,
                spec.res_x,
                spec.res_z,
                spec.size_x,
                spec.size_z,
                water_level=water_level,
                biome=str(cfg["biome"]),
                seed=seed,
                breakup=0.65,
            )
            for b in buildings:
                b["y"] = round(
                    sample_height(
                        heights, spec.res_x, spec.res_z, spec.size_x, spec.size_z, b["x"], b["z"]
                    ),
                    3,
                )
        clearings = [(b["x"], b["z"], 12.0) for b in buildings]

    veg_rng = SeededRNG(f"{seed}:veg")
    vegetation = place_vegetation(
        heights,
        masks,
        spec.res_x,
        spec.res_z,
        spec.size_x,
        spec.size_z,
        veg_rng,
        trees=int(cfg["trees"]),
        bushes=int(cfg["bushes"]),
        rocks=int(cfg["rocks"]),
        grass=int(cfg["grass"]),
        water_level=water_level,
        clearings=clearings,
    )
    # Plant a few park trees inside city parks.
    if city_data:
        park_trees = []
        for park in city_data.get("parks", []):
            for _ in range(8):
                px = park["x"] + veg_rng.float(-park["width"] * 0.35, park["width"] * 0.35)
                pz = park["z"] + veg_rng.float(-park["depth"] * 0.35, park["depth"] * 0.35)
                park_trees.append(
                    {
                        "kind": veg_rng.pick(["oak", "round", "birch", "willow"]),
                        "x": round(px, 3),
                        "y": round(city_data["center"]["y"], 3),
                        "z": round(pz, 3),
                        "yaw": round(veg_rng.float(0, 6.28), 4),
                        "scale": round(veg_rng.float(0.85, 1.4), 3),
                    }
                )
        vegetation["trees"] = list(vegetation["trees"]) + park_trees

    # Contact AO: darken ground under trees/buildings (Far Cry–style contact without SSAO).
    colors = _apply_contact_ao(
        colors,
        heights,
        spec.res_x,
        spec.res_z,
        spec.size_x,
        spec.size_z,
        vegetation.get("trees", []),
        buildings,
    )

    people: List[Dict[str, Any]] = []
    if city_data and city_data.get("kind") == "town":
        from gamefactory.content.characters.face import place_town_people

        people = place_town_people(buildings, SeededRNG(f"{seed}:people"), count=32, hero_count=5)

    bake: Dict[str, Any] = {
        "version": 1,
        "seed": seed,
        "preset": preset,
        "size_x": spec.size_x,
        "size_z": spec.size_z,
        "res_x": spec.res_x,
        "res_z": spec.res_z,
        "water_level": water_level,
        "biome": cfg["biome"],
        "lighting": cfg["lighting"],
        "camera": cfg["camera"],
        "rivers": [{k: v for k, v in r.items() if k != "beds"} for r in rivers],
        "vegetation": {k: v for k, v in vegetation.items() if k != "grass"},
        "grass": vegetation["grass"],
        "buildings": [
            {
                "recipe_id": b["recipe_id"],
                "style": b["style"],
                "x": b["x"],
                "y": b["y"],
                "z": b["z"],
                "yaw": b["yaw"],
                "building": b["building"],
            }
            for b in buildings
        ],
        "people": people,
        "stats": {
            "vertices": len(heights),
            "min_h": round(min(heights), 3),
            "max_h": round(max(heights), 3),
            "rivers": len(rivers),
            "trees": len(vegetation["trees"]),
            "rocks": len(vegetation["rocks"]),
            "grass": len(vegetation["grass"]),
            "buildings": len(buildings),
            "people": len(people),
        },
    }
    if city_data:
        bake["city"] = {
            "kind": city_data.get("kind", "city"),
            "center": city_data["center"],
            "pad": city_data.get("pad", {}),
            "extent": city_data["extent"],
            "roads": city_data["roads"],
            "sidewalks": city_data["sidewalks"],
            "plazas": city_data["plazas"],
            "parks": city_data["parks"],
            "lamps": city_data["lamps"],
            "spawn": city_data["spawn"],
        }
        bake["stats"]["roads"] = len(city_data["roads"])
        bake["camera"] = {
            "position": [
                city_data["spawn"]["x"] - 25,
                city_data["spawn"]["y"] + 35,
                city_data["spawn"]["z"] + 35,
            ],
            "target": [city_data["center"]["x"], city_data["center"]["y"] + 4, city_data["center"]["z"]],
        }

    if out_dir is not None:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        heights_path = out_dir / "heights.bin"
        colors_path = out_dir / "colors.bin"
        with heights_path.open("wb") as fh:
            fh.write(struct.pack(f"{len(heights)}f", *heights))
        flat_colors = [c for rgb in colors for c in rgb]
        with colors_path.open("wb") as fh:
            fh.write(struct.pack(f"{len(flat_colors)}f", *flat_colors))
        bake["heights_file"] = "heights.bin"
        bake["colors_file"] = "colors.bin"
        (out_dir / "world_bake.json").write_text(json.dumps(bake, indent=2))

    bake["_heights"] = heights
    bake["_colors"] = colors
    return bake


def _flatten_town_pad_soft(
    heights: List[float],
    res_x: int,
    res_z: int,
    size_x: float,
    size_z: float,
    cx: float,
    cz: float,
    target_y: float,
    radius: float,
    *,
    core_frac: float = 0.72,
) -> List[float]:
    """Flatten town pad hard in the core; blend to natural height in an outer ring.

    Keeps door clearances level while leaving a walkable ramp onto surrounding hills.
    """
    if radius <= 1.0:
        return heights
    out = list(heights)
    w = res_x + 1
    half_x = size_x * 0.5
    half_z = size_z * 0.5
    core_r = max(1.0, radius * core_frac)
    core_r2 = core_r * core_r
    r2 = radius * radius
    ring = max(1e-3, radius - core_r)
    for iz in range(res_z + 1):
        z = -half_z + (iz / res_z) * size_z
        dz = z - cz
        if dz * dz > r2:
            continue
        for ix in range(res_x + 1):
            x = -half_x + (ix / res_x) * size_x
            dx = x - cx
            d2 = dx * dx + dz * dz
            if d2 > r2:
                continue
            i = iz * w + ix
            if d2 <= core_r2:
                out[i] = target_y
                continue
            # Smoothstep across the ramp ring (1 at core edge → 0 at pad edge).
            d = d2**0.5
            t = 1.0 - (d - core_r) / ring
            blend = t * t * (3.0 - 2.0 * t)
            out[i] = out[i] * (1.0 - blend) + target_y * blend
    return out


def _paint_urban_ground(
    colors: List[Tuple[float, float, float]],
    heights: List[float],
    res_x: int,
    res_z: int,
    size_x: float,
    size_z: float,
    cx: float,
    cz: float,
    radius: float,
) -> List[Tuple[float, float, float]]:
    """Tint city pad: asphalt roads, concrete plaza, dirt shoulders, soft grass edge."""
    out = list(colors)
    w = res_x + 1
    half_x = size_x * 0.5
    half_z = size_z * 0.5
    asphalt = (0.14, 0.14, 0.16)
    concrete = (0.62, 0.58, 0.52)
    dirt = (0.50, 0.38, 0.22)
    path = (0.44, 0.36, 0.26)
    grass = (0.22, 0.46, 0.18)
    stone = (0.50, 0.48, 0.42)
    r2 = radius * radius
    for iz in range(res_z + 1):
        z = -half_z + (iz / res_z) * size_z
        for ix in range(res_x + 1):
            x = -half_x + (ix / res_x) * size_x
            d2 = (x - cx) ** 2 + (z - cz) ** 2
            if d2 > r2:
                continue
            dist = d2**0.5
            t = 1.0 - dist / max(1e-3, radius)
            blend = min(1.0, t * t * (3.0 - 2.0 * t) * 1.15)
            i = iz * w + ix
            ax, az = abs(x - cx), abs(z - cz)
            # Plaza core → asphalt cross → stone curb → dirt/path → grass rim.
            if ax < 8.0 and az < 8.0:
                target = concrete
            elif ax < 5.0 or az < 5.0:
                target = asphalt
            elif ax < 6.2 or az < 6.2:
                target = stone
            elif dist > radius * 0.78:
                target = grass
            elif (ix + iz) % 11 < 3:
                target = path
            else:
                target = dirt
            # Macro + micro variation so the pad isn't a flat swatch.
            micro = 0.055 * (((ix * 17 + iz * 31) % 7) / 7.0 - 0.5)
            macro = 0.03 * math.sin(ix * 0.35) * math.cos(iz * 0.28)
            noise = micro + macro
            target = (target[0] + noise, target[1] + noise * 0.85, target[2] + noise * 0.55)
            r, g, b = out[i]
            out[i] = (
                r * (1.0 - blend) + target[0] * blend,
                g * (1.0 - blend) + target[1] * blend,
                b * (1.0 - blend) + target[2] * blend,
            )
    return out


def _apply_contact_ao(
    colors: List[Tuple[float, float, float]],
    heights: List[float],
    res_x: int,
    res_z: int,
    size_x: float,
    size_z: float,
    trees: List[Dict[str, Any]],
    buildings: List[Dict[str, Any]],
) -> List[Tuple[float, float, float]]:
    """Darken ground around tree trunks and building footprints (baked contact AO)."""
    out = [list(c) for c in colors]
    w = res_x + 1
    half_x = size_x * 0.5
    half_z = size_z * 0.5
    stamps: List[Tuple[float, float, float, float]] = []
    for t in trees:
        stamps.append((float(t["x"]), float(t["z"]), 2.4 * float(t.get("scale", 1.0)), 0.58))
    for b in buildings:
        # Stronger contact ring so walls sit in a visible dirt/AO trench.
        stamps.append((float(b["x"]), float(b["z"]), 8.2, 0.48))
    if not stamps:
        return [tuple(c) for c in out]  # type: ignore[misc]
    for cx, cz, radius, strength in stamps:
        r2 = radius * radius
        ix0 = max(0, int((cx - radius + half_x) / size_x * res_x) - 1)
        ix1 = min(res_x, int((cx + radius + half_x) / size_x * res_x) + 1)
        iz0 = max(0, int((cz - radius + half_z) / size_z * res_z) - 1)
        iz1 = min(res_z, int((cz + radius + half_z) / size_z * res_z) + 1)
        for iz in range(iz0, iz1 + 1):
            z = -half_z + (iz / res_z) * size_z
            for ix in range(ix0, ix1 + 1):
                x = -half_x + (ix / res_x) * size_x
                d2 = (x - cx) ** 2 + (z - cz) ** 2
                if d2 > r2:
                    continue
                t = 1.0 - (d2 / r2) ** 0.5
                shade = 1.0 - strength * t * t * (0.65 + 0.35 * t)
                i = iz * w + ix
                out[i][0] *= shade
                out[i][1] *= shade
                out[i][2] *= shade
    return [(c[0], c[1], c[2]) for c in out]
