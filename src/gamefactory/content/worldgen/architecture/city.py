"""City layout: street grid, blocks, parcels, roads, plaza, street props.

Owned procedural city — not copied from references.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from gamefactory.content.worldgen.architecture.urban import generate_urban_building
from gamefactory.content.worldgen.heightfield import sample_height
from gamefactory.content.worldgen.rng import SeededRNG


def generate_city(
    heights: List[float],
    res_x: int,
    res_z: int,
    size_x: float,
    size_z: float,
    rng: SeededRNG,
    *,
    water_level: float = 2.0,
    blocks_x: int = 3,
    blocks_z: int = 3,
    center: Optional[Tuple[float, float]] = None,
) -> Dict[str, Any]:
    """Build a compact downtown on the flattest nearby pad."""
    if center is None:
        center = _pick_city_center(heights, res_x, res_z, size_x, size_z, water_level, rng)
    cx, cz = center
    y0 = sample_height(heights, res_x, res_z, size_x, size_z, cx, cz)

    street_w = 8.0
    sidewalk_w = 2.2
    block_w = 28.0
    block_d = 24.0
    avenue_w = 11.0

    # Grid extents.
    city_w = blocks_x * block_w + (blocks_x + 1) * street_w + avenue_w * 0.5
    city_d = blocks_z * block_d + (blocks_z + 1) * street_w
    origin_x = cx - city_w * 0.5
    origin_z = cz - city_d * 0.5

    roads: List[Dict[str, Any]] = []
    sidewalks: List[Dict[str, Any]] = []
    plazas: List[Dict[str, Any]] = []
    lamps: List[Dict[str, Any]] = []
    buildings: List[Dict[str, Any]] = []
    parks: List[Dict[str, Any]] = []

    # Horizontal streets (along X).
    for bz in range(blocks_z + 1):
        z = origin_z + bz * (block_d + street_w)
        w = avenue_w if bz == blocks_z // 2 else street_w
        roads.append(
            {
                "kind": "road",
                "x": origin_x + city_w * 0.5,
                "z": z + w * 0.5,
                "width": city_w,
                "depth": w,
                "yaw": 0.0,
            }
        )
        # Sidewalks north/south of street.
        for side in (-1.0, 1.0):
            sidewalks.append(
                {
                    "kind": "sidewalk",
                    "x": origin_x + city_w * 0.5,
                    "z": z + w * 0.5 + side * (w * 0.5 + sidewalk_w * 0.5),
                    "width": city_w,
                    "depth": sidewalk_w,
                    "yaw": 0.0,
                }
            )

    # Vertical streets (along Z).
    for bx in range(blocks_x + 1):
        x = origin_x + bx * (block_w + street_w)
        w = avenue_w if bx == blocks_x // 2 else street_w
        roads.append(
            {
                "kind": "road",
                "x": x + w * 0.5,
                "z": origin_z + city_d * 0.5,
                "width": w,
                "depth": city_d,
                "yaw": 0.0,
            }
        )
        for side in (-1.0, 1.0):
            sidewalks.append(
                {
                    "kind": "sidewalk",
                    "x": x + w * 0.5 + side * (w * 0.5 + sidewalk_w * 0.5),
                    "z": origin_z + city_d * 0.5,
                    "width": sidewalk_w,
                    "depth": city_d,
                    "yaw": 0.0,
                }
            )

    # Central plaza.
    plaza_x = origin_x + city_w * 0.5
    plaza_z = origin_z + city_d * 0.5
    plazas.append(
        {
            "kind": "plaza",
            "x": plaza_x,
            "z": plaza_z,
            "width": street_w * 1.6 + 6.0,
            "depth": street_w * 1.6 + 6.0,
            "yaw": 0.0,
        }
    )

    # Fill blocks with parcels → buildings.
    for bz in range(blocks_z):
        for bx in range(blocks_x):
            block_ox = origin_x + street_w + bx * (block_w + street_w)
            block_oz = origin_z + street_w + bz * (block_d + street_w)
            # Corner park once.
            if bx == 0 and bz == blocks_z - 1:
                parks.append(
                    {
                        "kind": "park",
                        "x": block_ox + block_w * 0.5,
                        "z": block_oz + block_d * 0.5,
                        "width": block_w - 2.0,
                        "depth": block_d - 2.0,
                        "yaw": 0.0,
                    }
                )
                continue
            buildings.extend(
                _fill_block(
                    block_ox,
                    block_oz,
                    block_w,
                    block_d,
                    y0,
                    rng,
                    is_downtown=(abs(bx - blocks_x // 2) + abs(bz - blocks_z // 2) <= 1),
                )
            )

    # Street lamps along avenues.
    for i in range(12):
        t = (i + 0.5) / 12.0
        lamps.append(
            {
                "kind": "lamp",
                "x": round(origin_x + city_w * t, 3),
                "y": y0,
                "z": round(plaza_z - avenue_w * 0.35, 3),
            }
        )
        lamps.append(
            {
                "kind": "lamp",
                "x": round(plaza_x - avenue_w * 0.35, 3),
                "y": y0,
                "z": round(origin_z + city_d * t, 3),
            }
        )

    # Pad radius covers whole city.
    pad_radius = max(city_w, city_d) * 0.55 + 8.0
    return {
        "center": {"x": cx, "y": y0, "z": cz},
        "pad": {"x": cx, "z": cz, "y": y0, "radius": pad_radius},
        "extent": {"width": city_w, "depth": city_d, "origin_x": origin_x, "origin_z": origin_z},
        "roads": roads,
        "sidewalks": sidewalks,
        "plazas": plazas,
        "parks": parks,
        "lamps": lamps,
        "buildings": buildings,
        "spawn": {"x": plaza_x, "y": y0, "z": plaza_z + 4.0, "yaw": math.pi},
    }


def _pick_city_center(
    heights: List[float],
    res_x: int,
    res_z: int,
    size_x: float,
    size_z: float,
    water_level: float,
    rng: SeededRNG,
) -> Tuple[float, float]:
    best = (0.0, 0.0)
    best_score = -1e9
    for _ in range(80):
        x = rng.float(-size_x * 0.25, size_x * 0.25)
        z = rng.float(-size_z * 0.25, size_z * 0.25)
        samples = [
            sample_height(heights, res_x, res_z, size_x, size_z, x + dx, z + dz)
            for dx in (-20, -10, 0, 10, 20)
            for dz in (-20, -10, 0, 10, 20)
        ]
        y = samples[len(samples) // 2]
        if y < water_level + 1.8:
            continue
        relief = max(samples) - min(samples)
        score = -relief * 4.0 + (y - water_level) * 0.15
        if score > best_score:
            best_score = score
            best = (x, z)
    return best


def _fill_block(
    ox: float,
    oz: float,
    block_w: float,
    block_d: float,
    y0: float,
    rng: SeededRNG,
    *,
    is_downtown: bool,
) -> List[Dict[str, Any]]:
    """Parcel the block perimeter into street-facing lots."""
    placed: List[Dict[str, Any]] = []
    margin = 1.0
    lot_depth = 11.0
    # South edge (facing -Z street) — shops / townhouses.
    x = ox + margin
    while x < ox + block_w - margin - 4.0:
        lot_w = rng.float(6.5, 10.5)
        if x + lot_w > ox + block_w - margin:
            lot_w = ox + block_w - margin - x
        if lot_w < 5.0:
            break
        style = _pick_style(rng, is_downtown, edge="front")
        building = generate_urban_building(rng.int(1, 1_000_000), style, lot_w=lot_w, lot_d=lot_depth)
        fp = building["footprint"]
        # Center on lot, face south (yaw=0 means building local +Z is north; south wall at z=0).
        px = x + lot_w * 0.5
        pz = oz + margin + fp["depth"] * 0.5
        placed.append(_placement(building, px, y0, pz, 0.0))
        x += lot_w + 0.8

    # North edge — face north (yaw=pi).
    x = ox + margin
    while x < ox + block_w - margin - 4.0:
        lot_w = rng.float(6.5, 10.0)
        if x + lot_w > ox + block_w - margin:
            lot_w = ox + block_w - margin - x
        if lot_w < 5.0:
            break
        style = _pick_style(rng, is_downtown, edge="back")
        building = generate_urban_building(rng.int(1, 1_000_000), style, lot_w=lot_w, lot_d=lot_depth)
        fp = building["footprint"]
        px = x + lot_w * 0.5
        pz = oz + block_d - margin - fp["depth"] * 0.5
        placed.append(_placement(building, px, y0, pz, math.pi))
        x += lot_w + 0.8

    # West edge (skip corners already filled-ish).
    z = oz + lot_depth + 2.0
    while z < oz + block_d - lot_depth - 2.0:
        lot_w = rng.float(7.0, 10.0)
        if z + lot_w > oz + block_d - lot_depth - 1.0:
            break
        style = _pick_style(rng, is_downtown, edge="side")
        building = generate_urban_building(rng.int(1, 1_000_000), style, lot_w=lot_w, lot_d=9.5)
        fp = building["footprint"]
        px = ox + margin + fp["depth"] * 0.5
        pz = z + lot_w * 0.5
        placed.append(_placement(building, px, y0, pz, math.pi * 0.5))
        z += lot_w + 1.0

    # East edge.
    z = oz + lot_depth + 2.0
    while z < oz + block_d - lot_depth - 2.0:
        lot_w = rng.float(7.0, 10.0)
        if z + lot_w > oz + block_d - lot_depth - 1.0:
            break
        style = _pick_style(rng, is_downtown, edge="side")
        building = generate_urban_building(rng.int(1, 1_000_000), style, lot_w=lot_w, lot_d=9.5)
        fp = building["footprint"]
        px = ox + block_w - margin - fp["depth"] * 0.5
        pz = z + lot_w * 0.5
        placed.append(_placement(building, px, y0, pz, -math.pi * 0.5))
        z += lot_w + 1.0

    return placed


def _pick_style(rng: SeededRNG, is_downtown: bool, *, edge: str) -> str:
    roll = rng.next()
    if edge == "front":
        if is_downtown:
            if roll < 0.4:
                return "shop"
            if roll < 0.7:
                return "townhouse"
            return "apartment"
        if roll < 0.35:
            return "shop"
        if roll < 0.85:
            return "townhouse"
        return "apartment"
    if edge == "back":
        if roll < 0.25:
            return "warehouse"
        if roll < 0.55:
            return "apartment"
        return "townhouse"
    # side
    if roll < 0.2:
        return "warehouse"
    if roll < 0.55:
        return "apartment"
    return "townhouse"


def _placement(building: Dict[str, Any], x: float, y: float, z: float, yaw: float) -> Dict[str, Any]:
    return {
        "recipe_id": building["id"],
        "style": building["style"],
        "x": round(x, 3),
        "y": round(y, 3),
        "z": round(z, 3),
        "yaw": round(yaw, 4),
        "building": building,
    }
