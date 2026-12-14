"""Prepare realistic foliage textures for the world viewer.

Copies CC0 diffuse/normal maps from the asset cache and generates alpha-cutout
grass / leaf cards (owned PIL processing — not third-party art).
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Dict, List

from PIL import Image, ImageDraw, ImageFilter

from gamefactory.core.config import STATE_ROOT

CACHE = STATE_ROOT / ".cache" / "assets"


def _first_existing(candidates: List[Path]) -> Path | None:
    for path in candidates:
        if path.exists():
            return path
    return None


def asset_sources() -> Dict[str, Path]:
    """Resolve preferred texture/model paths from the local CC0 cache."""
    return {
        "grass_diffuse": _first_existing(
            [
                CACHE / "ambientcg/texture/1k/Grass001/Grass001_diffuse.jpg",
                CACHE / "ambientcg/texture/Grass005/Grass005_diffuse.jpg",
                CACHE / "polyhaven/texture/grass_ground/grass_ground_diffuse.jpg",
            ]
        ),
        "grass_normal": _first_existing(
            [
                CACHE / "ambientcg/texture/1k/Grass001/Grass001_nor_gl.jpg",
                CACHE / "ambientcg/texture/Grass005/Grass005_nor_gl.jpg",
            ]
        ),
        "ground_diffuse": _first_existing(
            [
                CACHE / "polyhaven/texture/1k/forest_ground_04/forest_ground_04_diffuse.jpg",
                CACHE / "polyhaven/texture/forest_ground_04/forest_ground_04_diffuse.jpg",
                CACHE / "polyhaven/texture/1k/aerial_grass_rock/aerial_grass_rock_diffuse.jpg",
            ]
        ),
        "ground_normal": _first_existing(
            [
                CACHE / "polyhaven/texture/1k/forest_ground_04/forest_ground_04_nor_gl.jpg",
                CACHE / "polyhaven/texture/1k/aerial_grass_rock/aerial_grass_rock_nor_gl.jpg",
            ]
        ),
        "bark_diffuse": _first_existing(
            [
                CACHE / "ambientcg/texture/1k/Bark016/Bark016_diffuse.jpg",
                CACHE / "polyhaven/model/1k/pine_tree_01/textures/pine_tree_01_bark_diff_1k.jpg",
            ]
        ),
        "bark_normal": _first_existing(
            [
                CACHE / "ambientcg/texture/1k/Bark016/Bark016_nor_gl.jpg",
                CACHE / "polyhaven/model/1k/pine_tree_01/textures/pine_tree_01_bark_nor_gl_1k.jpg",
            ]
        ),
        "leaf_diffuse": _first_existing(
            [
                CACHE / "polyhaven/texture/1k/forest_leaves_03/forest_leaves_03_diffuse.jpg",
                CACHE / "polyhaven/model/1k/pine_tree_01/textures/pine_tree_01_twig_diff_1k.jpg",
            ]
        ),
        "pine_needle": _first_existing(
            [
                CACHE / "polyhaven/model/1k/pine_tree_01/textures/pine_tree_01_twig_diff_1k.jpg",
            ]
        ),
        "rock_model": _first_existing(
            [
                CACHE / "polyhaven/model/1k/rock_09/rock_09.gltf",
                CACHE / "polyhaven/model/rock_09/rock_09.gltf",
            ]
        ),
        "bush_model": _first_existing(
            [
                CACHE / "polyhaven/model/1k/wild_rooibos_bush/wild_rooibos_bush.gltf",
            ]
        ),
        "kenney_pine": _first_existing(
            [
                CACHE / "kenney/pack/nature-kit/tree_pinedefaulta.glb",
                CACHE / "kenney/pack/nature-kit/tree_detailed.glb",
            ]
        ),
        "kenney_oak": _first_existing(
            [
                CACHE / "kenney/pack/nature-kit/tree_oak.glb",
                CACHE / "kenney/pack/nature-kit/tree_default.glb",
            ]
        ),
        "kenney_bush": _first_existing(
            [
                CACHE / "kenney/pack/nature-kit/plant_bushdetailed.glb",
                CACHE / "kenney/pack/nature-kit/plant_bush.glb",
            ]
        ),
        "kenney_grass": _first_existing(
            [
                CACHE / "kenney/pack/nature-kit/grass_large.glb",
                CACHE / "kenney/pack/nature-kit/grass.glb",
            ]
        ),
        "kenney_rock": _first_existing(
            [
                CACHE / "kenney/pack/nature-kit/rock_largea.glb",
                CACHE / "kenney/pack/nature-kit/rock_smalla.glb",
            ]
        ),
    }


def _alpha_from_green(img: Image.Image, soft: float = 0.35) -> Image.Image:
    rgba = img.convert("RGBA")
    pixels = rgba.load()
    w, h = rgba.size
    for y in range(h):
        for x in range(w):
            r, g, b, _a = pixels[x, y]
            # Prefer green foliage; crush dark bark-y pixels to transparent.
            green = g - max(r, b) * 0.55
            lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
            score = max(green * 1.4, lum * 0.25)
            alpha = int(max(0, min(255, (score - soft * 255) * (255 / max(1.0, (1.0 - soft) * 255)))))
            pixels[x, y] = (r, g, b, alpha)
    return rgba


def make_grass_card(grass_diffuse: Path, out: Path, size: int = 256) -> Path:
    """Vertical tuft card: real grass albedo + soft blade alpha mask."""
    base = Image.open(grass_diffuse).convert("RGB").resize((size, size), Image.Resampling.LANCZOS)
    card = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    for i in range(14):
        x = int(size * (0.18 + 0.64 * (i / 13.0)))
        top = int(size * (0.05 + (i % 5) * 0.02))
        width = max(2, size // 55)
        draw.polygon([(x - width, size - 2), (x + width, size - 2), (x, top)], fill=220 - (i % 4) * 20)
    mask = mask.filter(ImageFilter.GaussianBlur(radius=1.2))
    grass_rgba = base.copy().convert("RGBA")
    grass_rgba.putalpha(mask)
    card = Image.alpha_composite(card, grass_rgba)
    out.parent.mkdir(parents=True, exist_ok=True)
    card.save(out)
    return out


def make_leaf_card(leaf_diffuse: Path, out: Path, size: int = 256) -> Path:
    crop = Image.open(leaf_diffuse).convert("RGB")
    w, h = crop.size
    side = min(w, h)
    crop = crop.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2))
    crop = crop.resize((size, size), Image.Resampling.LANCZOS)
    card = _alpha_from_green(crop, soft=0.28)
    # Soft circular falloff so cards don't look square.
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse((8, 8, size - 8, size - 8), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(radius=6))
    r, g, b, a = card.split()
    a = Image.composite(a, Image.new("L", (size, size), 0), mask)
    Image.merge("RGBA", (r, g, b, a)).save(out)
    return out


def prepare_foliage_assets(project_path: Path) -> Dict[str, str]:
    """Copy/generate foliage assets into project_path/assets and return res paths."""
    sources = asset_sources()
    assets = project_path / "assets"
    tex = assets / "textures"
    models = assets / "models"
    tex.mkdir(parents=True, exist_ok=True)
    models.mkdir(parents=True, exist_ok=True)
    manifest: Dict[str, str] = {}

    def copy_tex(key: str, name: str) -> None:
        src = sources.get(key)
        if src is None:
            return
        dest = tex / name
        shutil.copy2(src, dest)
        manifest[key] = f"res://assets/textures/{name}"

    copy_tex("grass_diffuse", "grass_diffuse.jpg")
    copy_tex("grass_normal", "grass_normal.jpg")
    copy_tex("ground_diffuse", "ground_diffuse.jpg")
    copy_tex("ground_normal", "ground_normal.jpg")
    copy_tex("bark_diffuse", "bark_diffuse.jpg")
    copy_tex("bark_normal", "bark_normal.jpg")
    copy_tex("leaf_diffuse", "leaf_diffuse.jpg")
    copy_tex("pine_needle", "pine_needle.jpg")

    grass_src = sources.get("grass_diffuse")
    if grass_src:
        make_grass_card(grass_src, tex / "grass_card.png")
        manifest["grass_card"] = "res://assets/textures/grass_card.png"
    leaf_src = sources.get("leaf_diffuse") or sources.get("pine_needle")
    if leaf_src:
        make_leaf_card(leaf_src, tex / "leaf_card.png")
        manifest["leaf_card"] = "res://assets/textures/leaf_card.png"
    pine_src = sources.get("pine_needle") or leaf_src
    if pine_src:
        make_leaf_card(pine_src, tex / "pine_card.png")
        manifest["pine_card"] = "res://assets/textures/pine_card.png"

    def copy_model(key: str, name: str) -> None:
        src = sources.get(key)
        if src is None:
            return
        dest_dir = models / name
        if dest_dir.exists():
            shutil.rmtree(dest_dir)
        dest_dir.mkdir(parents=True)
        # Copy sidecar bin/textures for gltf.
        for item in src.parent.iterdir():
            target = dest_dir / item.name
            if item.is_dir():
                shutil.copytree(item, target)
            else:
                shutil.copy2(item, target)
        manifest[key] = f"res://assets/models/{name}/{src.name}"

    copy_model("rock_model", "rock_09")
    copy_model("bush_model", "wild_rooibos_bush")

    # Kenney props only for rocks/grass fallback — never ship toy tree GLBs
    # (canopies are procedural PBR leaf cards + Polyhaven bush/rock).
    for key, filename in (
        ("kenney_bush", "plant_bush.glb"),
        ("kenney_grass", "grass_clump.glb"),
        ("kenney_rock", "rock.glb"),
    ):
        src = sources.get(key)
        if src is None:
            continue
        dest = models / filename
        shutil.copy2(src, dest)
        manifest[key] = f"res://assets/models/{filename}"

    (assets / "foliage_manifest.json").write_text(
        __import__("json").dumps(manifest, indent=2)
    )
    return manifest
