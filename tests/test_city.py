"""Tests for owned city / urban architecture generators."""

from gamefactory.content.worldgen.architecture.city import generate_city
from gamefactory.content.worldgen.architecture.urban import generate_urban_building
from gamefactory.content.worldgen.bake import bake_world
from gamefactory.content.worldgen.heightfield import HeightfieldSpec, generate_heightmap
from gamefactory.content.worldgen.rng import SeededRNG


def test_urban_apartment_is_multi_story():
    apt = generate_urban_building(seed=11, style="apartment", lot_w=12, lot_d=14)
    assert apt["kind"] == "urban"
    assert apt["stories"] >= 3
    assert apt["interior_height"] >= apt["stories"] * 2.5
    assert any(o["kind"] == "window" for o in apt["openings"])
    assert any(o["kind"] == "door" for o in apt["openings"])


def test_shop_and_townhouse_styles():
    shop = generate_urban_building(seed=3, style="shop")
    house = generate_urban_building(seed=3, style="townhouse")
    assert shop["style"] == "shop"
    assert house["stories"] >= 2
    assert shop["rooms"]


def test_city_layout_has_roads_and_buildings():
    spec = HeightfieldSpec(seed=9, res_x=48, res_z=48, size_x=180, size_z=180, max_height=12, mountain_density=0.25)
    heights = generate_heightmap(spec)
    city = generate_city(
        heights,
        spec.res_x,
        spec.res_z,
        spec.size_x,
        spec.size_z,
        SeededRNG("city-test"),
        water_level=1.0,
        blocks_x=2,
        blocks_z=2,
    )
    assert len(city["roads"]) >= 4
    assert len(city["buildings"]) >= 8
    assert city["plazas"]
    assert "spawn" in city


def test_city_bake_preset(tmp_path):
    bake = bake_world(seed=42, preset="city", out_dir=tmp_path)
    assert bake["preset"] == "city"
    assert bake["stats"]["buildings"] >= 15
    assert "city" in bake
    assert bake["city"]["roads"]
    assert bake["city"]["spawn"]


def test_town_bake_is_enterable(tmp_path):
    bake = bake_world(seed=7, preset="town", out_dir=tmp_path)
    assert bake["preset"] == "town"
    assert bake["stats"]["buildings"] >= 8
    assert bake["city"]["kind"] == "town"
    # Town buildings must keep walkable interiors + a front door.
    enterable = 0
    for item in bake["buildings"]:
        building = item["building"]
        assert building.get("exterior_only") is not True
        doors = [o for o in building.get("openings", []) if o.get("kind") == "door"]
        assert doors
        if building.get("rooms"):
            enterable += 1
    assert enterable >= 6
