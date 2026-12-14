"""Prepare CC0 PBR materials (urban + nature) for the world viewer."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Dict, List, Optional

from gamefactory.core.config import STATE_ROOT

CACHE = STATE_ROOT / ".cache" / "assets"


def _first(candidates: List[Path]) -> Optional[Path]:
    for path in candidates:
        if path.exists():
            return path
    return None


def urban_sources() -> Dict[str, Path]:
    """Resolve brick / asphalt / roof / plaster / concrete maps from the asset cache."""
    return {
        "brick_diffuse": _first(
            [
                CACHE / "ambientcg/texture/1k/Bricks105/Bricks105_diffuse.jpg",
                CACHE / "polyhaven/texture/1k/brick_4/brick_4_diffuse.jpg",
            ]
        ),
        "brick_normal": _first(
            [
                CACHE / "ambientcg/texture/1k/Bricks105/Bricks105_nor_gl.jpg",
                CACHE / "polyhaven/texture/1k/brick_4/brick_4_nor_gl.jpg",
            ]
        ),
        "brick_rough": _first(
            [
                CACHE / "ambientcg/texture/1k/Bricks105/Bricks105_rough.jpg",
                CACHE / "polyhaven/texture/1k/brick_4/brick_4_rough.jpg",
            ]
        ),
        "plaster_diffuse": _first(
            [
                CACHE / "polyhaven/texture/1k/blue_plaster_wall/blue_plaster_wall_diffuse.jpg",
                CACHE / "polyhaven/texture/1k/brushed_concrete/brushed_concrete_diffuse.jpg",
            ]
        ),
        "plaster_normal": _first(
            [
                CACHE / "polyhaven/texture/1k/blue_plaster_wall/blue_plaster_wall_nor_gl.jpg",
                CACHE / "polyhaven/texture/1k/brushed_concrete/brushed_concrete_nor_gl.jpg",
            ]
        ),
        "plaster_rough": _first(
            [
                CACHE / "polyhaven/texture/1k/blue_plaster_wall/blue_plaster_wall_rough.jpg",
                CACHE / "polyhaven/texture/1k/brushed_concrete/brushed_concrete_rough.jpg",
            ]
        ),
        "concrete_diffuse": _first(
            [
                CACHE / "ambientcg/texture/1k/Concrete049/Concrete049_diffuse.jpg",
                CACHE / "polyhaven/texture/1k/brushed_concrete/brushed_concrete_diffuse.jpg",
            ]
        ),
        "concrete_normal": _first(
            [
                CACHE / "ambientcg/texture/1k/Concrete049/Concrete049_nor_gl.jpg",
                CACHE / "polyhaven/texture/1k/brushed_concrete/brushed_concrete_nor_gl.jpg",
            ]
        ),
        "concrete_rough": _first(
            [
                CACHE / "ambientcg/texture/1k/Concrete049/Concrete049_rough.jpg",
            ]
        ),
        "asphalt_diffuse": _first(
            [
                CACHE / "polyhaven/texture/1k/asphalt_02/asphalt_02_diffuse.jpg",
                CACHE / "ambientcg/texture/1k/Asphalt033/Asphalt033_diffuse.jpg",
            ]
        ),
        "asphalt_normal": _first(
            [
                CACHE / "polyhaven/texture/1k/asphalt_02/asphalt_02_nor_gl.jpg",
                CACHE / "ambientcg/texture/1k/Asphalt033/Asphalt033_nor_gl.jpg",
            ]
        ),
        "asphalt_rough": _first(
            [
                CACHE / "polyhaven/texture/1k/asphalt_02/asphalt_02_rough.jpg",
                CACHE / "ambientcg/texture/1k/Asphalt033/Asphalt033_rough.jpg",
            ]
        ),
        "paving_diffuse": _first(
            [
                CACHE / "ambientcg/texture/1k/PavingStones153/PavingStones153_diffuse.jpg",
            ]
        ),
        "paving_normal": _first(
            [
                CACHE / "ambientcg/texture/1k/PavingStones153/PavingStones153_nor_gl.jpg",
            ]
        ),
        "roof_diffuse": _first(
            [
                CACHE / "polyhaven/texture/1k/ceramic_roof_01/ceramic_roof_01_diffuse.jpg",
                CACHE / "polyhaven/texture/1k/clay_roof_tiles/clay_roof_tiles_diffuse.jpg",
            ]
        ),
        "roof_normal": _first(
            [
                CACHE / "polyhaven/texture/1k/ceramic_roof_01/ceramic_roof_01_nor_gl.jpg",
                CACHE / "polyhaven/texture/1k/clay_roof_tiles/clay_roof_tiles_nor_gl.jpg",
            ]
        ),
        "roof_rough": _first(
            [
                CACHE / "polyhaven/texture/1k/ceramic_roof_01/ceramic_roof_01_rough.jpg",
                CACHE / "polyhaven/texture/1k/clay_roof_tiles/clay_roof_tiles_rough.jpg",
            ]
        ),
        "wood_floor_diffuse": _first(
            [
                CACHE / "polyhaven/texture/1k/old_wood_floor/old_wood_floor_diffuse.jpg",
            ]
        ),
        "wood_floor_normal": _first(
            [
                CACHE / "polyhaven/texture/1k/old_wood_floor/old_wood_floor_nor_gl.jpg",
            ]
        ),
        "hdri": _first(
            [
                CACHE / "polyhaven/hdri/1k/hausdorf_clear_sky/hausdorf_clear_sky.hdr",
                CACHE / "polyhaven/hdri/2k/hausdorf_clear_sky/hausdorf_clear_sky.hdr",
            ]
        ),
    }


def prepare_urban_materials(project_path: Path) -> Dict[str, str]:
    """Copy urban PBR maps + HDRI into the project and return res:// paths."""
    sources = urban_sources()
    tex = Path(project_path) / "assets" / "textures"
    env = Path(project_path) / "assets" / "env"
    tex.mkdir(parents=True, exist_ok=True)
    env.mkdir(parents=True, exist_ok=True)
    manifest: Dict[str, str] = {}

    mapping = {
        "brick_diffuse": "brick_diffuse.jpg",
        "brick_normal": "brick_normal.jpg",
        "brick_rough": "brick_rough.jpg",
        "plaster_diffuse": "plaster_diffuse.jpg",
        "plaster_normal": "plaster_normal.jpg",
        "plaster_rough": "plaster_rough.jpg",
        "concrete_diffuse": "concrete_diffuse.jpg",
        "concrete_normal": "concrete_normal.jpg",
        "concrete_rough": "concrete_rough.jpg",
        "asphalt_diffuse": "asphalt_diffuse.jpg",
        "asphalt_normal": "asphalt_normal.jpg",
        "asphalt_rough": "asphalt_rough.jpg",
        "paving_diffuse": "paving_diffuse.jpg",
        "paving_normal": "paving_normal.jpg",
        "roof_diffuse": "roof_diffuse.jpg",
        "roof_normal": "roof_normal.jpg",
        "roof_rough": "roof_rough.jpg",
        "wood_floor_diffuse": "wood_floor_diffuse.jpg",
        "wood_floor_normal": "wood_floor_normal.jpg",
    }
    for key, filename in mapping.items():
        src = sources.get(key)
        if src is None:
            continue
        dest = tex / filename
        shutil.copy2(src, dest)
        manifest[key] = f"res://assets/textures/{filename}"

    hdri = sources.get("hdri")
    if hdri is not None:
        dest = env / "sky.hdr"
        shutil.copy2(hdri, dest)
        manifest["hdri"] = "res://assets/env/sky.hdr"

    return manifest
