"""Constrained vegetation / rock scatter driven by biome suitability.

Owned Bridson-lite placement with ecology gates (slope, water, biome weight).
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from gamefactory.content.worldgen.heightfield import sample_height
from gamefactory.content.worldgen.rng import SeededRNG

Placement = Dict[str, float | str]


def place_vegetation(
    heights: List[float],
    masks: List[Dict[str, float]],
    res_x: int,
    res_z: int,
    size_x: float,
    size_z: float,
    rng: SeededRNG,
    *,
    trees: int = 120,
    bushes: int = 80,
    rocks: int = 40,
    grass: int = 1800,
    water_level: float = 2.0,
    clearings: Optional[List[Tuple[float, float, float]]] = None,
) -> Dict[str, List[Placement]]:
    w = res_x + 1
    half_x = size_x * 0.5
    half_z = size_z * 0.5
    clearings = clearings or []

    def in_clearing(x: float, z: float) -> bool:
        for cx, cz, radius in clearings:
            dx = x - cx
            dz = z - cz
            if dx * dx + dz * dz < radius * radius:
                return True
        return False

    def mask_at(x: float, z: float) -> Dict[str, float]:
        u = (x + half_x) / size_x * res_x
        v = (z + half_z) / size_z * res_z
        ix = max(0, min(res_x, int(round(u))))
        iz = max(0, min(res_z, int(round(v))))
        return masks[iz * w + ix]

    def try_place(count: int, min_dist: float, predicate) -> List[Placement]:
        points: List[Tuple[float, float]] = []
        out: List[Placement] = []
        tries = count * 50
        min_sq = min_dist * min_dist
        while len(out) < count and tries > 0:
            tries -= 1
            x = rng.float(-half_x * 0.95, half_x * 0.95)
            z = rng.float(-half_z * 0.95, half_z * 0.95)
            if in_clearing(x, z):
                continue
            y = sample_height(heights, res_x, res_z, size_x, size_z, x, z)
            mask = mask_at(x, z)
            kind = predicate(y, mask)
            if kind is None:
                continue
            ok = True
            for px, pz in points:
                dx = px - x
                dz = pz - z
                if dx * dx + dz * dz < min_sq:
                    ok = False
                    break
            if not ok:
                continue
            points.append((x, z))
            out.append(
                {
                    "kind": kind,
                    "x": round(x, 3),
                    "y": round(y, 3),
                    "z": round(z, 3),
                    "yaw": round(rng.float(0.0, math.tau), 4),
                    "scale": round(rng.float(0.72, 1.55), 3),
                }
            )
        return out

    def tree_pred(y: float, mask: Dict[str, float]):
        if y < water_level + 1.2:
            return None
        if mask.get("rock", 0) > 0.55 or mask.get("sand", 0) > 0.45:
            return None
        if mask.get("grass", 0) < 0.28:
            return None
        mud = mask.get("mud", 0.0)
        elev = y - water_level
        roll = rng.next()
        # Ecology-biased mix: pines higher, willows near wet, birch/oak on flats.
        if mud > 0.35 or elev < 2.4:
            return "willow" if roll < 0.55 else "oak"
        if elev > 7.5 or mask.get("rock", 0) > 0.28:
            return "pine" if roll < 0.7 else "birch"
        if roll < 0.32:
            return "oak"
        if roll < 0.52:
            return "pine"
        if roll < 0.7:
            return "round"
        if roll < 0.86:
            return "birch"
        return "willow"

    def bush_pred(y: float, mask: Dict[str, float]):
        if y < water_level + 0.8:
            return None
        if mask.get("grass", 0) + mask.get("mud", 0) < 0.35:
            return None
        return "bush"

    def rock_pred(y: float, mask: Dict[str, float]):
        if mask.get("rock", 0) < 0.22 and mask.get("sand", 0) < 0.2:
            return None
        return "rock"

    def grass_pred(y: float, mask: Dict[str, float]):
        if y < water_level + 0.4:
            return None
        if mask.get("grass", 0) < 0.35:
            return None
        if mask.get("rock", 0) > 0.5:
            return None
        return "grass"

    return {
        "trees": try_place(trees, 4.2, tree_pred),
        "bushes": try_place(bushes, 2.4, bush_pred),
        "rocks": try_place(rocks, 3.5, rock_pred),
        "grass": try_place(grass, 0.85, grass_pred),
    }
