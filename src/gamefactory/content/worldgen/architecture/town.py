"""Small town layout: main street, cross streets, enterable houses and shops.

Unlike downtown city blocks, every building is walk-in / walk-out with an open door.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from gamefactory.content.worldgen.architecture.house import generate_house
from gamefactory.content.worldgen.architecture.urban import generate_urban_building
from gamefactory.content.worldgen.heightfield import sample_height
from gamefactory.content.worldgen.rng import SeededRNG


def generate_town(
    heights: List[float],
    res_x: int,
    res_z: int,
    size_x: float,
    size_z: float,
    rng: SeededRNG,
    *,
    water_level: float = 2.0,
    center: Optional[Tuple[float, float]] = None,
) -> Dict[str, Any]:
    """Build a walkable town around a main street and one cross street."""
    if center is None:
        center = _pick_center(heights, res_x, res_z, size_x, size_z, water_level, rng)
    cx, cz = center
    y0 = sample_height(heights, res_x, res_z, size_x, size_z, cx, cz)

    # Dense open-world town: main + cross + back alleys → ~40 enterable lots.
    main_len = 140.0
    cross_len = 100.0
    road_w = 7.2
    sidewalk = 2.0
    setback = 3.2
    alley_setback = setback + 11.5

    origin_x = cx - main_len * 0.5
    origin_z = cz - cross_len * 0.5

    roads: List[Dict[str, Any]] = [
        {
            "kind": "road",
            "x": cx,
            "z": cz,
            "width": main_len,
            "depth": road_w,
            "yaw": 0.0,
        },
        {
            "kind": "road",
            "x": cx,
            "z": cz,
            "width": road_w,
            "depth": cross_len,
            "yaw": 0.0,
        },
        # Narrow rear alleys parallel to main street (extra lot frontage).
        {
            "kind": "road",
            "x": cx,
            "z": cz + road_w * 0.5 + sidewalk + alley_setback * 0.55,
            "width": main_len * 0.82,
            "depth": 4.0,
            "yaw": 0.0,
        },
        {
            "kind": "road",
            "x": cx,
            "z": cz - road_w * 0.5 - sidewalk - alley_setback * 0.55,
            "width": main_len * 0.82,
            "depth": 4.0,
            "yaw": 0.0,
        },
    ]
    sidewalks: List[Dict[str, Any]] = [
        {"kind": "sidewalk", "x": cx, "z": cz - road_w * 0.5 - sidewalk * 0.5, "width": main_len, "depth": sidewalk, "yaw": 0.0},
        {"kind": "sidewalk", "x": cx, "z": cz + road_w * 0.5 + sidewalk * 0.5, "width": main_len, "depth": sidewalk, "yaw": 0.0},
        {"kind": "sidewalk", "x": cx - road_w * 0.5 - sidewalk * 0.5, "z": cz, "width": sidewalk, "depth": cross_len, "yaw": 0.0},
        {"kind": "sidewalk", "x": cx + road_w * 0.5 + sidewalk * 0.5, "z": cz, "width": sidewalk, "depth": cross_len, "yaw": 0.0},
    ]
    plazas: List[Dict[str, Any]] = [
        {
            "kind": "plaza",
            "x": cx,
            "z": cz,
            "width": road_w + 6.0,
            "depth": road_w + 6.0,
            "yaw": 0.0,
        }
    ]
    parks: List[Dict[str, Any]] = [
        {
            "kind": "park",
            "x": cx + main_len * 0.38,
            "z": cz + cross_len * 0.32,
            "width": 18.0,
            "depth": 15.0,
            "yaw": 0.0,
        },
        {
            "kind": "park",
            "x": cx - main_len * 0.36,
            "z": cz - cross_len * 0.30,
            "width": 14.0,
            "depth": 12.0,
            "yaw": 0.0,
        },
    ]
    lamps: List[Dict[str, Any]] = []
    for i in range(12):
        t = (i + 0.5) / 12.0
        lamps.append({"kind": "lamp", "x": round(origin_x + main_len * t, 3), "y": y0, "z": round(cz - road_w * 0.55, 3)})
        lamps.append({"kind": "lamp", "x": round(origin_x + main_len * t, 3), "y": y0, "z": round(cz + road_w * 0.55, 3)})

    buildings: List[Dict[str, Any]] = []
    # North side of main street — door faces south (-Z) toward the road.
    buildings.extend(
        _row(
            rng,
            y0,
            start_x=cx - main_len * 0.46,
            end_x=cx + main_len * 0.46,
            z=cz + road_w * 0.5 + sidewalk + setback,
            yaw=0.0,
            facing="main",
            prefer_shop=True,
            max_count=14,
        )
    )
    # South side of main street — door faces north (+Z) toward the road.
    buildings.extend(
        _row(
            rng,
            y0,
            start_x=cx - main_len * 0.46,
            end_x=cx + main_len * 0.46,
            z=cz - road_w * 0.5 - sidewalk - setback,
            yaw=math.pi,
            facing="main",
            prefer_shop=False,
            max_count=14,
        )
    )
    # West arm of cross street.
    buildings.extend(
        _row(
            rng,
            y0,
            start_x=cx - road_w * 0.5 - sidewalk - setback,
            end_x=None,
            z=cz - cross_len * 0.42,
            yaw=math.pi * 0.5,
            facing="cross",
            prefer_shop=False,
            along_z=True,
            end_z=cz + cross_len * 0.42,
            max_count=10,
        )
    )
    # East arm.
    buildings.extend(
        _row(
            rng,
            y0,
            start_x=cx + road_w * 0.5 + sidewalk + setback,
            end_x=None,
            z=cz - cross_len * 0.42,
            yaw=-math.pi * 0.5,
            facing="cross",
            prefer_shop=False,
            along_z=True,
            end_z=cz + cross_len * 0.42,
            max_count=10,
        )
    )
    # Rear north alley (extra residential density).
    buildings.extend(
        _row(
            rng,
            y0,
            start_x=cx - main_len * 0.40,
            end_x=cx + main_len * 0.40,
            z=cz + road_w * 0.5 + sidewalk + alley_setback,
            yaw=0.0,
            facing="alley",
            prefer_shop=False,
            max_count=10,
        )
    )
    # Rear south alley.
    buildings.extend(
        _row(
            rng,
            y0,
            start_x=cx - main_len * 0.40,
            end_x=cx + main_len * 0.40,
            z=cz - road_w * 0.5 - sidewalk - alley_setback,
            yaw=math.pi,
            facing="alley",
            prefer_shop=False,
            max_count=10,
        )
    )

    # Cover doorways on the longer street arms (TownPadPhysics).
    pad_radius = max(main_len, cross_len) * 0.62 + 22.0
    return {
        "center": {"x": cx, "y": y0, "z": cz},
        "pad": {"x": cx, "z": cz, "y": y0, "radius": pad_radius},
        "extent": {
            "width": main_len + 24.0,
            "depth": cross_len + 24.0,
            "origin_x": origin_x - 12.0,
            "origin_z": origin_z - 12.0,
        },
        "roads": roads,
        "sidewalks": sidewalks,
        "plazas": plazas,
        "parks": parks,
        "lamps": lamps,
        "buildings": buildings,
        "spawn": {
            "x": cx,
            "y": y0,
            "z": cz + road_w * 0.15,
            "yaw": 0.0,
        },
        "kind": "town",
    }


def _row(
    rng: SeededRNG,
    y0: float,
    *,
    start_x: float,
    end_x: Optional[float],
    z: float,
    yaw: float,
    facing: str,
    prefer_shop: bool,
    along_z: bool = False,
    end_z: Optional[float] = None,
    max_count: int = 8,
) -> List[Dict[str, Any]]:
    placed: List[Dict[str, Any]] = []
    if along_z:
        cursor = z
        limit = end_z if end_z is not None else z + 40.0
        while cursor < limit - 5.5 and len(placed) < max_count:
            gap = rng.float(1.2, 2.6)
            building, lot_span = _make_building(
                rng, prefer_shop=prefer_shop and len(placed) < 2, residential=True
            )
            # Along Z, footprint depth faces the street after yaw; center on lot.
            pz = cursor + lot_span * 0.5
            px = start_x + rng.float(-0.35, 0.35)
            placed.append(_placement(building, px, y0, pz, yaw))
            cursor += lot_span + gap
        return placed

    cursor = start_x
    limit = end_x if end_x is not None else start_x + 60.0
    while cursor < limit - 5.5 and len(placed) < max_count:
        gap = rng.float(1.1, 2.8)
        # Leave a gap at the cross-street intersection.
        mid = (start_x + limit) * 0.5
        if abs(cursor + 4.0 - mid) < 7.0:
            cursor = mid + 7.0
            continue
        building, lot_span = _make_building(
            rng,
            prefer_shop=prefer_shop and rng.bool(0.55),
            residential=not prefer_shop or rng.bool(0.45),
        )
        px = cursor + lot_span * 0.5
        pz = z + rng.float(-0.4, 0.4)
        placed.append(_placement(building, px, y0, pz, yaw))
        cursor += lot_span + gap
    return placed


_EXTERIOR_TINTS = [
    "#c4b8a8",
    "#b89a7a",
    "#d2c4b0",
    "#a89888",
    "#c9b39a",
    "#9e8b78",
    "#d8cfc0",
    "#b07060",
    "#8a9aaa",
    "#cfc6a8",
    "#e8dcc8",
    "#6e7a68",
    "#c45c4a",
    "#d6c28a",
]

_WALL_MATERIALS = ["brick", "plaster", "wood", "concrete"]
_ROOF_KINDS = ["gable", "hip", "flat"]


def _make_building(rng: SeededRNG, *, prefer_shop: bool, residential: bool) -> Tuple[Dict[str, Any], float]:
    """Always enterable buildings with strong style / material / roof variation."""
    roll = rng.next()
    if prefer_shop and roll < 0.7:
        style = "shop"
        b = generate_urban_building(
            rng.int(1, 1_000_000),
            style,
            lot_w=rng.float(6.5, 10.5),
            lot_d=rng.float(7.0, 11.5),
        )
    elif residential and roll < 0.55:
        style = rng.pick(["cottage", "farmhouse", "cabin"])
        b = generate_house(rng.int(1, 1_000_000), style=style)
    elif roll < 0.78:
        style = "townhouse"
        b = generate_urban_building(
            rng.int(1, 1_000_000),
            style,
            lot_w=rng.float(5.8, 9.2),
            lot_d=rng.float(8.0, 12.0),
        )
    else:
        style = rng.pick(["cottage", "cabin", "farmhouse", "shop"])
        if style == "shop":
            b = generate_urban_building(rng.int(1, 1_000_000), "shop", lot_w=rng.float(7.0, 9.5), lot_d=rng.float(8.0, 10.5))
        else:
            b = generate_house(rng.int(1, 1_000_000), style=style)

    # Force enterable town buildings (max 2 stories for FPS + clear ground door).
    b["exterior_only"] = False
    b["urban"] = b.get("kind") == "urban"
    if int(b.get("stories", 1)) > 2:
        b["stories"] = 2
        floor_h = float(b.get("floor_height", 3.05))
        b["interior_height"] = round(2 * floor_h, 2)
        for wall in b.get("walls", []):
            if wall.get("kind") == "exterior":
                wall["height"] = b["interior_height"]
    if not b.get("rooms"):
        b = generate_urban_building(rng.int(1, 1_000_000), "townhouse", lot_w=8.0, lot_d=10.0)
        b["exterior_only"] = False

    palette = dict(b.get("palette", {}))
    palette["exterior"] = rng.pick(_EXTERIOR_TINTS)
    palette["roof"] = rng.pick(["#4a4a4c", "#5a4034", "#3d3f44", "#6a4538", "#2f3a48", "#7a5a3a", "#8b3a2a"])
    palette["accent"] = rng.pick(["#2f5d8a", "#6b3f2a", "#4a6fa5", "#5a6b3a", "#8a3a3a", "#c4a035", "#2a6b5a"])
    palette["trim"] = rng.pick(["#f4efe6", "#e8e0d0", "#dfd6c8", "#f7f2ea"])
    b["palette"] = palette
    b["wall_material"] = rng.pick(_WALL_MATERIALS) if b.get("kind") != "house" or style == "cabin" else (
        "wood" if style == "cabin" else rng.pick(["plaster", "brick", "wood"])
    )
    roof = dict(b.get("roof", {}))
    roof["kind"] = rng.pick(_ROOF_KINDS) if style != "shop" else rng.pick(["flat", "flat", "gable"])
    roof["pitch"] = round(rng.float(0.35, 0.8), 2) if roof["kind"] != "flat" else 0.05
    roof["overhang"] = round(rng.float(0.25, 0.62), 2)
    if "chimney" not in roof:
        roof["chimney"] = rng.bool(0.4 if roof["kind"] != "flat" else 0.1)
    else:
        # Mild re-roll keeps town rows varied even when generator already set chimney.
        roof["chimney"] = bool(roof["chimney"]) if rng.bool(0.7) else rng.bool(0.45)
    b["roof"] = roof

    facade = dict(b.get("facade", {}))
    if not facade.get("window_layout"):
        facade["window_layout"] = rng.pick(["two_pane", "three_pane", "shuttered"])
    if not facade.get("door_style"):
        facade["door_style"] = rng.pick(["centered", "offset_left", "offset_right"])
    facade["porch_depth"] = round(float(facade.get("porch_depth", rng.float(0.45, 1.15))), 2)
    facade["porch_width"] = round(float(facade.get("porch_width", rng.float(1.5, 2.6))), 2)
    facade["door_trim"] = round(float(facade.get("door_trim", rng.float(0.04, 0.12))), 3)
    facade.setdefault("belt_course", rng.bool(0.45))
    facade.setdefault("quoins", rng.bool(0.35))
    facade.setdefault("cornice", rng.bool(0.5))
    # Extra town-row jitter so neighboring lots diverge beyond palette tints.
    if rng.bool(0.35):
        facade["belt_course"] = not bool(facade.get("belt_course"))
    if rng.bool(0.3):
        facade["quoins"] = not bool(facade.get("quoins"))
    b["facade"] = facade

    # Wide enterable front door; offset follows facade door_style (not always centered).
    fp = b["footprint"]
    door_style = str(facade.get("door_style", "centered"))
    w = float(fp["width"])
    if door_style == "offset_left":
        door_off = w * rng.float(0.3, 0.4)
    elif door_style == "offset_right":
        door_off = w * rng.float(0.6, 0.7)
    else:
        door_off = w * rng.float(0.44, 0.56)
    for op in b.get("openings", []):
        if op.get("id") in ("door-front", "door-0") or (op.get("kind") == "door" and op.get("wall_id") == "ext-s"):
            op["width"] = max(float(op.get("width", 1.0)), 1.55)
            op["height"] = max(float(op.get("height", 2.0)), 2.25)
            op["offset"] = round(door_off, 3)
            op["sill"] = 0.0
            op["trim"] = float(facade.get("door_trim", 0.05))

    # Cheap visual interior markers (GD draws with_collision=false).
    b["interior_props"] = _interior_props_for_style(b, style, rng)
    lot_span = float(fp["width"]) + rng.float(0.35, 1.2)
    return b, lot_span


_RUG_COLORS = ["#6b4a3a", "#3a5a4a", "#4a4a6a", "#7a5a3a", "#5a3a3a", "#3a4a5a"]


def _interior_props_for_style(
    building: Dict[str, Any], style: str, rng: SeededRNG
) -> List[Dict[str, Any]]:
    """Lightweight props so entering a building reads differently by style."""
    fp = building.get("footprint", {})
    w = float(fp.get("width", 8.0))
    d = float(fp.get("depth", 7.0))
    cx, cz = w * 0.5, d * 0.5
    props: List[Dict[str, Any]] = []

    # Floor rug color marker — always present, tint varies.
    props.append(
        {
            "kind": "rug",
            "x": round(cx + rng.float(-0.3, 0.3), 3),
            "z": round(cz + rng.float(0.1, 0.6), 3),
            "width": round(min(2.4, w * 0.38), 3),
            "depth": round(min(1.8, d * 0.28), 3),
            "height": 0.02,
            "color": rng.pick(_RUG_COLORS),
        }
    )
    # Interior lamp box near ceiling-ish height (visual stub; OmniLight separate).
    props.append(
        {
            "kind": "lamp",
            "x": round(cx + rng.float(-w * 0.15, w * 0.15), 3),
            "z": round(cz - d * 0.12, 3),
            "width": 0.22,
            "depth": 0.22,
            "height": 0.35,
            "y": 1.85,
            "color": "#f0e6c8",
        }
    )

    # Rear crate / stool cluster — always adds depth past the doorway.
    props.append(
        {
            "kind": "crate",
            "x": round(w * rng.float(0.18, 0.32), 3),
            "z": round(d * rng.float(0.55, 0.72), 3),
            "width": 0.45,
            "depth": 0.45,
            "height": 0.5,
            "color": "#7a6848",
        }
    )

    if style == "shop":
        props.append(
            {
                "kind": "counter",
                "x": round(cx, 3),
                "z": round(1.15, 3),
                "width": round(min(w * 0.65, 4.5), 3),
                "depth": 0.65,
                "height": 0.95,
                "color": "#c8c4bc",
            }
        )
        props.append(
            {
                "kind": "shelf",
                "x": round(0.55, 3),
                "z": round(cz, 3),
                "width": 0.35,
                "depth": round(min(d * 0.55, 3.2), 3),
                "height": 1.7,
                "color": "#8a7058",
            }
        )
        props.append(
            {
                "kind": "shelf",
                "x": round(w - 0.55, 3),
                "z": round(cz, 3),
                "width": 0.35,
                "depth": round(min(d * 0.55, 3.2), 3),
                "height": 1.7,
                "color": "#8a7058",
            }
        )
        props.append(
            {
                "kind": "crate",
                "x": round(cx + rng.float(-0.8, 0.8), 3),
                "z": round(d * 0.62, 3),
                "width": 0.55,
                "depth": 0.4,
                "height": 0.7,
                "color": "#6a5840",
            }
        )
    elif style in ("cottage", "farmhouse", "cabin", "townhouse"):
        props.append(
            {
                "kind": "table",
                "x": round(cx + rng.float(-0.4, 0.4), 3),
                "z": round(cz + d * 0.08, 3),
                "width": round(rng.float(1.0, 1.35), 3),
                "depth": round(rng.float(0.55, 0.75), 3),
                "height": 0.72,
                "color": "#a88868",
            }
        )
        props.append(
            {
                "kind": "chair",
                "x": round(cx + rng.float(-0.9, -0.35), 3),
                "z": round(cz + d * 0.05, 3),
                "width": 0.4,
                "depth": 0.4,
                "height": 0.85,
                "color": "#8a7058",
            }
        )
        props.append(
            {
                "kind": "shelf",
                "x": round(w * 0.12 if rng.bool(0.5) else w * 0.88, 3),
                "z": round(cz + d * 0.15, 3),
                "width": 0.32,
                "depth": round(rng.float(0.9, 1.4), 3),
                "height": 1.55,
                "color": "#7a6048",
            }
        )
        if style in ("farmhouse", "cottage") and rng.bool(0.55):
            props.append(
                {
                    "kind": "counter",
                    "x": round(cx, 3),
                    "z": round(d * 0.18, 3),
                    "width": round(min(w * 0.5, 2.8), 3),
                    "depth": 0.55,
                    "height": 0.9,
                    "color": "#b0a898",
                }
            )
    else:
        props.append(
            {
                "kind": "table",
                "x": round(cx, 3),
                "z": round(cz, 3),
                "width": 1.1,
                "depth": 0.65,
                "height": 0.7,
                "color": "#9a8068",
            }
        )

    return props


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


def _pick_center(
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
    for _ in range(70):
        x = rng.float(-size_x * 0.22, size_x * 0.22)
        z = rng.float(-size_z * 0.22, size_z * 0.22)
        samples = [
            sample_height(heights, res_x, res_z, size_x, size_z, x + dx, z + dz)
            for dx in (-16, -8, 0, 8, 16)
            for dz in (-16, -8, 0, 8, 16)
        ]
        y = samples[len(samples) // 2]
        if y < water_level + 1.6:
            continue
        relief = max(samples) - min(samples)
        score = -relief * 5.0 + (y - water_level) * 0.1
        if score > best_score:
            best_score = score
            best = (x, z)
    return best
