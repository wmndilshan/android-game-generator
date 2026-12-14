"""Owned grass-clump recipes: many blade cards in a tight tuft."""

from __future__ import annotations

import math
from typing import Any, Dict, List

from gamefactory.content.worldgen.rng import SeededRNG


def generate_grass_clump(params: Dict[str, Any], rng: SeededRNG) -> Dict[str, Any]:
    blades = int(params.get("blades", 18))
    height = float(params.get("height", 0.7))
    spread = float(params.get("spread", 0.35))
    cards: List[Dict[str, Any]] = []
    for i in range(blades):
        az = i * 2.39996 + rng.float(0.0, 0.5)
        r = spread * math.sqrt(rng.float(0.05, 1.0))
        h = height * rng.float(0.55, 1.15)
        cards.append(
            {
                "x": round(math.cos(az) * r, 4),
                "y": 0.0,
                "z": round(math.sin(az) * r, 4),
                "yaw": round(az + rng.float(-0.4, 0.4), 4),
                "pitch": round(rng.float(-0.15, 0.25), 4),
                "roll": round(rng.float(-0.1, 0.1), 4),
                "scale": round(rng.float(0.8, 1.35), 3),
                "height": round(h, 3),
                "kind": "grass",
            }
        )
        # Cross card.
        cards.append(
            {
                **cards[-1],
                "yaw": round(cards[-1]["yaw"] + math.pi * 0.5, 4),
            }
        )
    return {"species": "grass_clump", "algorithm": "grass", "blades": cards}
