import shutil
from pathlib import Path
from typing import Dict, List

from PIL import Image

from gamefactory.assets.models import AssetRecord
from gamefactory.core.config import PROJECT_PATH
from gamefactory.build.godot import godot_import_assets

_MODEL_SCENE = """[gd_scene load_steps=2 format=3]

[ext_resource type="PackedScene" path="res://{path}" id="1"]

[node name="{node}" type="Node3D"]

[node name="Model" parent="." instance=ExtResource("1")]
transform = Transform3D({scale}, 0, 0, 0, {scale}, 0, 0, 0, {scale}, 0, 0, 0)
"""

_MATERIAL = """[gd_resource type="StandardMaterial3D" load_steps={steps} format=3]

{resources}
[resource]
{properties}
"""


def _node_name(asset_id: str) -> str:
    return "".join(part.capitalize() for part in asset_id.split("_"))


IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png")


def normalised_scale(dimensions_m: List[float]) -> float:
    """Bring wildly mis-sized models into a playable range (a 40 m tree or a 5 cm pebble)."""
    largest = max(dimensions_m) if dimensions_m else 0.0
    if largest <= 0.0:
        return 1.0
    if largest > 12.0:
        return round(9.0 / largest, 4)
    if largest < 0.5:
        return round(min(1.0 / largest, 8.0), 4)
    return 1.0


def downscale_images(folder: Path, max_side: int) -> List[str]:
    """Shrink oversized textures in place so low-memory phones are not killed by 2k maps; returns what changed."""
    changed: List[str] = []
    for path in folder.rglob("*"):
        if path.suffix.lower() in IMAGE_SUFFIXES and path.is_file():
            try:
                with Image.open(path) as image:
                    if max(image.size) <= max_side:
                        continue
                    resized = image.copy()
                resized.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
                resized.save(path)
            except (OSError, ValueError):
                continue
            changed.append(path.name)
    return changed


def install_asset(asset: AssetRecord, project_path: Path = PROJECT_PATH, max_texture: int = 1024) -> Dict[str, str]:
    """Copy a downloaded asset into the Godot project and generate a ready-to-use scene or material."""
    source = Path(asset.local_dir)
    if not source.exists():
        raise FileNotFoundError(f"{asset.id} has not been downloaded")

    folder = {"model": "models", "texture": "textures", "hdri": "hdri", "pack": "models", "audio": "audio", "character": "characters"}[asset.kind]
    target = project_path / "assets" / folder / asset.id
    shutil.copytree(source, target, dirs_exist_ok=True)
    shrunk = downscale_images(target, max_texture)

    if asset.kind == "model":
        scene = project_path / "scenes" / "props" / f"{asset.id}.tscn"
        scene.parent.mkdir(parents=True, exist_ok=True)
        main = next((f.name for f in sorted(target.glob("*.gl*")) if f.suffix in (".gltf", ".glb")), f"{asset.id}.gltf") if not (target / f"{asset.id}.gltf").exists() else f"{asset.id}.gltf"
        scene.write_text(_MODEL_SCENE.format(path=f"assets/models/{asset.id}/{main}", node=_node_name(asset.id), scale=normalised_scale(asset.dimensions_m)))
        return {"asset": asset.id, "scene": f"res://scenes/props/{asset.id}.tscn", "scale": str(normalised_scale(asset.dimensions_m)), "textures_downscaled": str(len(shrunk))}

    if asset.kind == "character":
        gltf = next((f for f in asset.files if f.endswith((".gltf", ".glb"))), None) or next((f.name for f in sorted(target.glob("*.gl*")) if f.suffix in (".gltf", ".glb")), None)
        scene = project_path / "scenes" / "characters" / f"{asset.id}.tscn"
        scene.parent.mkdir(parents=True, exist_ok=True)
        scene.write_text(_MODEL_SCENE.format(path=f"assets/characters/{asset.id}/{gltf}", node=_node_name(asset.id[:12]), scale=1.0))
        return {"asset": asset.id, "scene": f"res://scenes/characters/{asset.id}.tscn", "name": asset.name, "author": asset.author, "textures_downscaled": str(len(shrunk))}

    if asset.kind == "pack":
        scenes = []
        for file in asset.files:
            name = Path(file).stem
            scene = project_path / "scenes" / "props" / asset.id / f"{name}.tscn"
            scene.parent.mkdir(parents=True, exist_ok=True)
            scene.write_text(_MODEL_SCENE.format(path=f"assets/models/{asset.id}/{file}", node=_node_name(name), scale=1.0))
            scenes.append(f"res://scenes/props/{asset.id}/{name}.tscn")
        return {"asset": asset.id, "scene_count": str(len(scenes)), "scenes": ", ".join(scenes[:40])}

    if asset.kind == "audio":
        return {"asset": asset.id, "audio": ", ".join(f"res://assets/audio/{asset.id}/{file}" for file in asset.files[:40])}

    if asset.kind == "texture":
        material = project_path / "materials" / f"{asset.id}.tres"
        material.parent.mkdir(parents=True, exist_ok=True)
        material.write_text(_texture_material(asset, folder))
        return {"asset": asset.id, "material": f"res://materials/{asset.id}.tres"}

    return {"asset": asset.id, "hdri": f"res://assets/hdri/{asset.id}/{asset.id}.hdr"}


def write_assets_report(records: List[AssetRecord], installed: List[Dict[str, str]], project_path: Path = PROJECT_PATH) -> Path:
    rows = []
    for record, info in zip(records, installed):
        folder = Path(project_path) / "assets" / {"model": "models", "texture": "textures", "hdri": "hdri", "pack": "models", "audio": "audio", "character": "characters"}[record.kind] / record.id
        size = sum(f.stat().st_size for f in folder.rglob("*") if f.is_file()) if folder.exists() else 0
        rows.append({"id": record.id, "kind": record.kind, "license": record.license, "megabytes": round(size / 1_048_576, 2), **info})
    path = Path(project_path) / "assets_report.json"
    path.write_text(__import__("json").dumps(rows, indent=2))
    return path


def _texture_material(asset: AssetRecord, folder: str) -> str:
    slots = {"diffuse": "albedo_texture", "nor_gl": "normal_texture", "rough": "roughness_texture", "ao": "ao_texture"}
    resources, properties = [], []
    for file in asset.files:
        suffix = Path(file).stem.removeprefix(f"{asset.id}_")
        if suffix in slots:
            index = len(resources) + 1
            resources.append(f'[ext_resource type="Texture2D" path="res://assets/{folder}/{asset.id}/{file}" id="{index}"]')
            properties.append(f'{slots[suffix]} = ExtResource("{index}")')
            if suffix == "nor_gl":
                properties.append("normal_enabled = true")
            if suffix == "ao":
                properties.append("ao_enabled = true")
    properties.append("uv1_scale = Vector3(4, 4, 4)")
    return _MATERIAL.format(steps=len(resources) + 1, resources="\n".join(resources) + "\n", properties="\n".join(properties))


def write_credits(assets: List[AssetRecord], project_path: Path = PROJECT_PATH) -> Path:
    lines = ["# Credits", ""]
    lines += [f"- {a.name} by {a.author or 'unknown'} ({a.license}) - {a.source_url}" for a in assets]
    path = project_path / "CREDITS.md"
    path.write_text("\n".join(lines) + "\n")
    return path


def import_project_assets(project_path: Path = PROJECT_PATH) -> dict:
    return godot_import_assets(str(project_path))
