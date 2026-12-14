"""Place buildings into an outdoor world (clearings, facing paths/rivers)."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from gamefactory.content.worldgen.architecture.house import generate_house
from gamefactory.content.worldgen.heightfield import sample_height
from gamefactory.content.worldgen.rng import SeededRNG


def place_settlement(
    heights: List[float],
    res_x: int,
    res_z: int,
    size_x: float,
    size_z: float,
    rng: SeededRNG,
    *,
    count: int = 5,
    water_level: float = 2.0,
    styles: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """Find flat clearings and drop house instances with world transforms."""
    styles = styles or ["cottage", "cabin", "farmhouse", "cottage", "cabin"]
    half_x, half_z = size_x * 0.5, size_z * 0.5
    placed: List[Dict[str, Any]] = []
    points: List[Tuple[float, float]] = []
    tries = count * 60
    while len(placed) < count and tries > 0:
        tries -= 1
        x = rng.float(-half_x * 0.75, half_x * 0.75)
        z = rng.float(-half_z * 0.75, half_z * 0.75)
        # Prefer mid-ring clearings (not spawn center, not map edge).
        dist = math.hypot(x, z)
        if dist < size_x * 0.18 or dist > size_x * 0.42:
            continue
        y = sample_height(heights, res_x, res_z, size_x, size_z, x, z)
        if y < water_level + 1.4:
            continue
        # Flatness check.
        samples = [
            sample_height(heights, res_x, res_z, size_x, size_z, x + dx, z + dz)
            for dx, dz in ((-3, 0), (3, 0), (0, -3), (0, 3), (0, 0))
        ]
        if max(samples) - min(samples) > 1.35:
            continue
        ok = True
        for px, pz in points:
            if (px - x) ** 2 + (pz - z) ** 2 < 22.0**2:
                ok = False
                break
        if not ok:
            continue
        style = styles[len(placed) % len(styles)]
        house = generate_house(seed=rng.int(1, 1_000_000), style=style)
        # Face roughly toward origin / path center.
        yaw = math.atan2(-x, -z) + rng.float(-0.35, 0.35)
        points.append((x, z))
        placed.append(
            {
                "recipe_id": house["id"],
                "style": style,
                "x": round(x, 3),
                "y": round(y, 3),
                "z": round(z, 3),
                "yaw": round(yaw, 4),
                "building": house,
            }
        )
    return placed
