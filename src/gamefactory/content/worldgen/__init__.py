"""Owned procedural world generation for kits and the world viewer."""

from gamefactory.content.worldgen.bake import PRESETS as BAKE_PRESETS, bake_world
from gamefactory.content.worldgen.recipe import PRESETS, build_world_recipe, choose_preset
from gamefactory.content.worldgen.rng import SeededRNG, hash_seed

# Lazy: viewer pulls kits/scaffold; keep SeededRNG importable without that chain.
def scaffold_world_viewer(*args, **kwargs):
    from gamefactory.content.worldgen.viewer import scaffold_world_viewer as _scaffold

    return _scaffold(*args, **kwargs)

__all__ = [
    "BAKE_PRESETS",
    "PRESETS",
    "SeededRNG",
    "bake_world",
    "build_world_recipe",
    "choose_preset",
    "hash_seed",
    "scaffold_world_viewer",
]
