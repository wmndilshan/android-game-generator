"""Scaffold a Godot world-only viewer project from a baked terrain."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Dict, Optional

from gamefactory.content.worldgen.architecture.library import generate_building_library
from gamefactory.content.worldgen.bake import bake_world
from gamefactory.content.worldgen.foliage import prepare_foliage_assets
from gamefactory.content.worldgen.materials import prepare_urban_materials
from gamefactory.content.worldgen.objects.library import generate_library
from gamefactory.kits.catalog import KIT_DIR

PROJECT_GODOT = """; World-only terrain viewer (no gameplay kit).
config_version=5

[application]

config/name="{title}"
run/main_scene="res://scenes/WorldView.tscn"
config/features=PackedStringArray("4.4", "Forward Mobile")

[display]

window/size/viewport_width=1280
window/size/viewport_height=720
window/stretch/mode="canvas_items"

[rendering]

renderer/rendering_method="gl_compatibility"
anti_aliasing/quality/msaa_3d=2
textures/default_filters/anisotropic_filtering_level=3
lights_and_shadows/directional_shadow/size=4096
"""

SCENE = """[gd_scene load_steps=2 format=3]

[ext_resource type="Script" path="res://scripts/WorldViewer.gd" id="1"]

[node name="WorldView" type="Node3D"]
script = ExtResource("1")
"""


def scaffold_world_viewer(
    project_path: Path,
    *,
    seed: int = 2626,
    preset: str = "heartland",
    title: str = "World Viewer",
) -> Dict[str, Any]:
    project_path = Path(project_path)
    if project_path.exists():
        shutil.rmtree(project_path)
    project_path.mkdir(parents=True)

    bake = bake_world(seed=seed, preset=preset, out_dir=project_path)
    # Drop in-memory arrays before writing sidecar config.
    bake.pop("_heights", None)
    bake.pop("_colors", None)
    foliage = prepare_foliage_assets(project_path)
    foliage.update(prepare_urban_materials(project_path))
    bake["foliage"] = foliage
    objects_manifest = generate_library(project_path / "assets" / "objects", seed=seed + 17, variants=3)
    bake["objects"] = objects_manifest
    buildings_manifest = generate_building_library(
        project_path / "assets" / "buildings", seed=seed + 41, variants=3
    )
    bake["building_library"] = buildings_manifest
    from gamefactory.content.characters.face import generate_face_library
    from gamefactory.content.characters.humans import prepare_human_assets
    from gamefactory.content.worldgen.landscape import prepare_landscape_assets

    faces_manifest = generate_face_library(project_path / "assets" / "faces", seed=seed + 77, count=12)
    bake["faces"] = faces_manifest
    bake["humans"] = prepare_human_assets(project_path)
    bake["landscape"] = prepare_landscape_assets(project_path)
    (project_path / "world_bake.json").write_text(json.dumps({k: v for k, v in bake.items() if not str(k).startswith("_")}, indent=2))

    scripts = project_path / "scripts"
    common_out = scripts / "common"
    common_out.mkdir(parents=True, exist_ok=True)
    common = KIT_DIR / "common"
    for name in ("MeshBuilder.gd", "Looks.gd", "toon.gdshader", "Config.gd"):
        src = common / name
        if src.exists():
            shutil.copy(src, common_out / name)
    shutil.copy(KIT_DIR / "worldview" / "WorldViewer.gd", scripts / "WorldViewer.gd")
    shutil.copy(KIT_DIR / "worldview" / "VegetationFactory.gd", scripts / "VegetationFactory.gd")
    shutil.copy(KIT_DIR / "worldview" / "ArchitectureFactory.gd", scripts / "ArchitectureFactory.gd")
    shutil.copy(KIT_DIR / "worldview" / "FaceFactory.gd", scripts / "FaceFactory.gd")
    shutil.copy(KIT_DIR / "worldview" / "InteractScaffold.gd", scripts / "InteractScaffold.gd")

    # Minimal config so Looks.tier() works without a game kit.
    (project_path / "game_config.json").write_text(
        json.dumps({"look": {"preset": bake.get("lighting", "golden_hour"), "tier": "standard"}}, indent=2)
    )
    (project_path / "project.godot").write_text(
        PROJECT_GODOT.format(title=title)
        + '\n[autoload]\n\nConfig="*res://scripts/common/Config.gd"\n'
    )
    scene_dir = project_path / "scenes"
    scene_dir.mkdir(parents=True, exist_ok=True)
    (scene_dir / "WorldView.tscn").write_text(SCENE)
    return bake


def run_viewer(
    project_path: Path,
    godot_bin: Path,
    *,
    seed: int = 2626,
    preset: str = "heartland",
) -> Dict[str, Any]:
    bake = scaffold_world_viewer(project_path, seed=seed, preset=preset)
    return bake
