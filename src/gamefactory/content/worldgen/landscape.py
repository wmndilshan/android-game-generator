"""Prepare Godot-Open-World-Demo landscape assets for the world viewer.

Copies the demo terrain mesh + albedo/normal (downscaled for Compat) and sky sphere
so the viewer can render a large landscape world instead of only the bake heightfield mesh.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Dict

from gamefactory.core.config import ROOT

_OW = ROOT / "references" / "Godot-Open-World-Demo"
_TERRAIN = _OW / "Terrain"
_ENV = _OW / "Environment"


def _resize_png(src: Path, dest: Path, size: int = 2048) -> bool:
    try:
        from PIL import Image
    except ImportError:
        shutil.copy2(src, dest)
        return True
    if not src.is_file():
        return False
    img = Image.open(src)
    img = img.convert("RGB")
    img = img.resize((size, size), Image.Resampling.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, format="PNG", optimize=True)
    return True


def prepare_landscape_assets(project_path: Path) -> Dict[str, Any]:
    """Copy OW-demo terrain + sky into res://assets/landscape/."""
    out = Path(project_path) / "assets" / "landscape"
    out.mkdir(parents=True, exist_ok=True)
    manifest: Dict[str, Any] = {"ready": False}

    terrain_src = _TERRAIN / "Terrain.dae"
    shadow_src = _TERRAIN / "TerrainShadowCaster.obj"
    albedo_src = _TERRAIN / "Albedo.png"
    normal_src = _TERRAIN / "NormalMap.png"
    sky_mesh = _ENV / "SkySphere.obj"
    sky_tex = _ENV / "Skies.png"

    if not terrain_src.is_file():
        return manifest

    shutil.copy2(terrain_src, out / "Terrain.dae")
    # Collada often needs companion; copy material textures next to it.
    _resize_png(albedo_src, out / "Albedo.png", 2048)
    _resize_png(normal_src, out / "NormalMap.png", 2048)
    if shadow_src.is_file():
        shutil.copy2(shadow_src, out / "TerrainShadowCaster.obj")
    if sky_mesh.is_file():
        shutil.copy2(sky_mesh, out / "SkySphere.obj")
    if sky_tex.is_file():
        _resize_png(sky_tex, out / "Skies.png", 1024)

    # Godot 4 material resource for the landscape (Compat-safe StandardMaterial3D via code).
    manifest.update(
        {
            "ready": True,
            "terrain": "res://assets/landscape/Terrain.dae",
            "shadow_caster": "res://assets/landscape/TerrainShadowCaster.obj"
            if shadow_src.is_file()
            else "",
            "albedo": "res://assets/landscape/Albedo.png",
            "normal": "res://assets/landscape/NormalMap.png",
            "sky_mesh": "res://assets/landscape/SkySphere.obj" if sky_mesh.is_file() else "",
            "sky_tex": "res://assets/landscape/Skies.png" if sky_tex.is_file() else "",
            # DAE ~1km XZ; shadowcaster center near origin sits ~y=-12 (Y-up OBJ).
            # Godot Collada import converts Z-up DAE → Y-up; align valley to town pad in viewer.
            "scale": 0.92,
            "center_y": -12.0,
            "y_offset": 0.0,
        }
    )
    return manifest
