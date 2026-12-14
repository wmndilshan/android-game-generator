"""Tests for the real heightfield world-bake pipeline (world viewer)."""

from gamefactory.content.worldgen.bake import bake_world
from gamefactory.content.worldgen.heightfield import HeightfieldSpec, generate_heightmap
from gamefactory.content.worldgen.rivers import carve_rivers
from gamefactory.content.worldgen.rng import SeededRNG


def test_heightmap_is_deterministic_and_has_relief():
    spec = HeightfieldSpec(seed=7, res_x=48, res_z=48, size_x=120, size_z=120, max_height=24)
    a = generate_heightmap(spec)
    b = generate_heightmap(spec)
    assert a == b
    assert max(a) - min(a) > 4.0


def test_river_carve_lowers_channel():
    spec = HeightfieldSpec(seed=11, res_x=40, res_z=40, size_x=100, size_z=100, max_height=20, mountain_density=0.6)
    heights = generate_heightmap(spec)
    before = sum(heights) / len(heights)
    carved, rivers = carve_rivers(heights, spec.res_x, spec.res_z, spec.size_x, spec.size_z, SeededRNG(11), river_count=1)
    assert rivers
    assert sum(carved) / len(carved) < before
    assert min(carved) < min(heights)


def test_full_bake_writes_binaries(tmp_path):
    bake = bake_world(seed=2626, preset="heartland", out_dir=tmp_path)
    assert (tmp_path / "world_bake.json").exists()
    assert (tmp_path / "heights.bin").exists()
    assert (tmp_path / "colors.bin").exists()
    assert bake["stats"]["trees"] > 0
    assert bake["stats"]["rivers"] >= 1
    assert bake["stats"]["buildings"] >= 1
    assert bake["stats"]["max_h"] > bake["stats"]["min_h"]
