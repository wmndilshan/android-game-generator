"""Tests for procedural world-object tools (trees/rocks/grass)."""

from gamefactory.content.worldgen.objects.library import generate_library, generate_object
from gamefactory.content.worldgen.objects.species import SPECIES


def test_oak_space_colonize_has_branches_and_leaves():
    recipe = generate_object("oak", seed=7, variants=1)[0]
    assert recipe["algorithm"] == "space_colonize"
    assert len(recipe["branches"]) > 20
    assert len(recipe["leaves"]) > 40


def test_pine_whorl_is_deterministic():
    a = generate_object("pine", seed=3, variants=1)[0]
    b = generate_object("pine", seed=3, variants=1)[0]
    assert a["branches"] == b["branches"]
    assert a["leaves"] == b["leaves"]


def test_rock_and_grass_recipes(tmp_path):
    rock = generate_object("rock", seed=1, variants=1)[0]
    grass = generate_object("grass_clump", seed=1, variants=1)[0]
    assert len(rock["vertices"]) > 20 and rock["faces"]
    assert len(grass["blades"]) > 10
    manifest = generate_library(tmp_path, seed=9, species=["oak", "rock"], variants=2)
    assert set(manifest["objects"]) == {"oak", "rock"}
    assert set(SPECIES) >= {"oak", "pine", "bush", "rock", "grass_clump"}
