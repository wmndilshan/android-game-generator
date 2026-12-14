"""Generate a reusable library of real-looking world object recipes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from gamefactory.content.worldgen.objects.grass import generate_grass_clump
from gamefactory.content.worldgen.objects.rocks import generate_rock
from gamefactory.content.worldgen.objects.skeleton import generate_skeleton
from gamefactory.content.worldgen.objects.species import SPECIES
from gamefactory.content.worldgen.rng import SeededRNG


def generate_object(species: str, seed: int = 1, variants: int = 1) -> List[Dict[str, Any]]:
    if species not in SPECIES:
        raise KeyError(f"unknown species {species!r}; choose from {sorted(SPECIES)}")
    base = dict(SPECIES[species])
    out: List[Dict[str, Any]] = []
    for i in range(max(1, variants)):
        rng = SeededRNG(f"{seed}:{species}:{i}")
        params = dict(base)
        # Per-variant morph so the forest isn't clones of one silhouette.
        if "height" in params:
            params["height"] = float(params["height"]) * rng.float(0.82, 1.22)
        if "trunk_radius" in params:
            params["trunk_radius"] = float(params["trunk_radius"]) * rng.float(0.88, 1.18)
        if "crown_radius" in params:
            params["crown_radius"] = float(params["crown_radius"]) * rng.float(0.85, 1.2)
        if "leaf_scale" in params:
            params["leaf_scale"] = float(params["leaf_scale"]) * rng.float(0.9, 1.15)
        if "whorls" in params:
            params["whorls"] = max(6, int(params["whorls"]) + rng.int(-2, 2))
        if "levels" in params:
            params["levels"] = max(2, int(params["levels"]) + rng.int(-1, 1))
        algo = str(params.get("algorithm"))
        if algo == "rock":
            recipe = generate_rock(params, rng)
        elif algo == "grass":
            recipe = generate_grass_clump(params, rng)
        else:
            recipe = generate_skeleton(species, params, rng)
        recipe["id"] = f"{species}_{seed}_{i}"
        recipe["seed"] = seed + i
        recipe["materials"] = {
            "bark": params.get("bark", "bark_diffuse"),
            "leaf": params.get("leaf", "leaf_card"),
        }
        if "tint" in params:
            recipe["tint"] = list(params["tint"])
        out.append(recipe)
    return out


def generate_library(
    out_dir: Path,
    *,
    seed: int = 1000,
    species: Optional[Iterable[str]] = None,
    variants: int = 3,
) -> Dict[str, Any]:
    """Write object recipes to out_dir and return a manifest."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    chosen = list(species) if species else list(SPECIES.keys())
    manifest: Dict[str, Any] = {"seed": seed, "objects": {}}
    for name in chosen:
        n = variants if name not in ("grass_clump", "rock") else max(2, min(3, variants))
        recipes = generate_object(name, seed=seed, variants=n)
        paths = []
        for recipe in recipes:
            path = out_dir / f"{recipe['id']}.json"
            path.write_text(json.dumps(recipe, indent=2))
            paths.append(path.name)
        manifest["objects"][name] = paths
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest
