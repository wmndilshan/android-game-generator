"""Tests for owned procedural world recipes (Game Factory worldgen)."""

from gamefactory.content.worldgen import PRESETS, SeededRNG, build_world_recipe, choose_preset, hash_seed
from gamefactory.generation.kits import build_config, scaffold_project
from gamefactory.generation.phases import phase1_understand
from gamefactory.ir.schema import create_ir_from_prompt


def test_rng_is_deterministic_and_forks_independently():
    a = SeededRNG(42)
    b = SeededRNG(42)
    assert [a.next() for _ in range(8)] == [b.next() for _ in range(8)]
    assert SeededRNG(7).fork("trees").next() != SeededRNG(7).fork("props").next()
    assert hash_seed("forest") == hash_seed("forest")


def test_recipe_is_deterministic_for_same_inputs():
    first = build_world_recipe(seed=99, environment="forest", kit="shooter", half_size=84.0)
    second = build_world_recipe(seed=99, environment="forest", kit="shooter", half_size=84.0)
    assert first == second
    assert first["enabled"] is True
    assert first["preset"] == "heartland"
    assert first["style"] == "cinematic"
    assert first["river"]["enabled"] is True
    assert first["river"]["banks"] is True
    assert first["vegetation"]["trees"] > 0
    assert first["vegetation"]["tall_grass"] > 0
    assert first["props"]["min_dist"] > 0


def test_presets_cover_common_environments():
    assert choose_preset("forest", "shooter") == "heartland"
    assert choose_preset("desert", "shooter") == "desert_dunes"
    assert choose_preset("island", "blank") == "island_coast"
    assert choose_preset("forest", "story") == "city_plaza"
    assert set(PRESETS) >= {"heartland", "forest_hills", "desert_dunes", "island_coast", "alpine"}


def test_cinematic_frontier_look_for_wilderness_prompts():
    ir = create_ir_from_prompt("", phase1_understand("Beautiful open world wilderness survival with a scenic frontier forest"))
    config = build_config(ir)
    assert config["look"]["preset"] == "golden_hour"
    assert config["look"]["tier"] == "high"
    assert config["world_gen"]["style"] == "cinematic"
    assert config["palette"]["sky_horizon"].lower().startswith("#")


def test_low_tier_reduces_vegetation_budget():
    standard = build_world_recipe(seed=1, environment="forest", kit="shooter", look_tier="standard")
    low = build_world_recipe(seed=1, environment="forest", kit="shooter", look_tier="low")
    assert low["vegetation"]["grass"] < standard["vegetation"]["grass"]
    assert low["vegetation"]["trees"] < standard["vegetation"]["trees"]


def test_build_config_embeds_world_gen():
    ir = create_ir_from_prompt("", phase1_understand("Third-person zombie survival in a dead forest with a boss"))
    config = build_config(ir)
    assert "world_gen" in config
    assert config["world_gen"]["seed"] == config["seed"]
    assert config["world_gen"]["preset"] in PRESETS
    assert config["props"]["count"] == config["world_gen"]["props"]["count"]


def test_scaffold_copies_worldgen_script(tmp_path):
    ir = create_ir_from_prompt("", phase1_understand("A cozy puzzle game about collecting glowing orbs in a forest"))
    config = scaffold_project(ir, tmp_path)
    assert (tmp_path / "scripts" / "common" / "WorldGen.gd").exists()
    assert (tmp_path / "scripts" / "common" / "World.gd").exists()
    assert config["world_gen"]["enabled"] is True
    assert '"world_gen"' in (tmp_path / "game_config.json").read_text()
