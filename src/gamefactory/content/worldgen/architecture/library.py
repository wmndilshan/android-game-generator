"""Generate building recipe libraries for the world viewer."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from gamefactory.content.worldgen.architecture.house import generate_house
from gamefactory.content.worldgen.architecture.urban import generate_urban_building

RURAL = {"cottage", "cabin", "farmhouse"}
URBAN = {"shop", "townhouse", "apartment", "warehouse"}


def generate_building_library(
    out_dir: Path,
    *,
    seed: int = 2000,
    styles: Optional[Iterable[str]] = None,
    variants: int = 3,
) -> Dict[str, Any]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    styles = list(styles) if styles else ["cottage", "cabin", "farmhouse", "shop", "townhouse", "apartment"]
    manifest: Dict[str, Any] = {"seed": seed, "buildings": {}}
    for style in styles:
        paths: List[str] = []
        for i in range(max(1, variants)):
            style_salt = sum(ord(c) for c in style) % 1000
            sid = seed + i * 17 + style_salt
            if style in URBAN:
                house = generate_urban_building(seed=sid, style=style)
            else:
                house = generate_house(seed=sid, style=style)
            name = f"{house['id']}.json"
            (out_dir / name).write_text(json.dumps(house, indent=2))
            paths.append(name)
        manifest["buildings"][style] = paths
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest
