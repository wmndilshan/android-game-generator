"""Tests for owned building/indoor architecture tools."""

from gamefactory.content.worldgen.architecture.house import generate_house
from gamefactory.content.worldgen.architecture.library import generate_building_library
from gamefactory.content.worldgen.architecture.settlement import place_settlement
from gamefactory.content.worldgen.architecture.town import generate_town
from gamefactory.content.worldgen.architecture.urban import generate_urban_building
from gamefactory.content.worldgen.bake import bake_world
from gamefactory.content.worldgen.heightfield import HeightfieldSpec, generate_heightmap
from gamefactory.content.worldgen.rng import SeededRNG


def test_cottage_has_rooms_walls_openings_and_furniture():
    house = generate_house(seed=42, style="cottage")
    assert house["kind"] == "house"
    assert len(house["rooms"]) >= 3
    assert any(r["type"] == "living" for r in house["rooms"])
    assert any(w["kind"] == "exterior" for w in house["walls"])
    assert any(w["kind"] == "interior" for w in house["walls"])
    doors = [o for o in house["openings"] if o["kind"] == "door"]
    windows = [o for o in house["openings"] if o["kind"] == "window"]
    assert doors and windows
    assert house["furniture"]
    assert house["roof"]["kind"] in ("gable", "hip", "flat")
    assert "facade" in house
    assert house["facade"]["window_layout"] in ("two_pane", "three_pane", "shuttered")
    front_door = next(o for o in doors if o["wall_id"] == "ext-s")
    assert front_door["sill"] == 0.0
    assert float(front_door["width"]) >= 1.0


def test_cabin_and_farmhouse_styles_differ():
    cabin = generate_house(seed=7, style="cabin")
    farm = generate_house(seed=7, style="farmhouse")
    assert cabin["style"] == "cabin"
    assert farm["style"] == "farmhouse"
    assert farm["footprint"]["width"] >= cabin["footprint"]["width"]
    assert cabin["rooms"]
    assert any(r["type"] == "bedroom" for r in farm["rooms"]) or any(
        r["type"] == "kitchen" for r in farm["rooms"]
    )


def test_house_is_deterministic():
    a = generate_house(seed=99, style="cottage")
    b = generate_house(seed=99, style="cottage")
    assert a == b


def test_building_library_writes_manifest(tmp_path):
    manifest = generate_building_library(tmp_path, seed=11, variants=2)
    assert {"cottage", "cabin", "farmhouse"}.issubset(manifest["buildings"])
    for style, files in manifest["buildings"].items():
        assert len(files) == 2
        assert (tmp_path / files[0]).exists()


def test_settlement_places_buildings_on_heightfield():
    spec = HeightfieldSpec(seed=5, res_x=48, res_z=48, size_x=160, size_z=160, max_height=20)
    heights = generate_heightmap(spec)
    placed = place_settlement(
        heights,
        spec.res_x,
        spec.res_z,
        spec.size_x,
        spec.size_z,
        SeededRNG("settle-test"),
        count=3,
        water_level=1.0,
    )
    assert len(placed) >= 1
    for item in placed:
        assert "building" in item
        assert item["building"]["rooms"]
        assert item["y"] > 1.0


def test_full_bake_includes_buildings(tmp_path):
    bake = bake_world(seed=2626, preset="heartland", out_dir=tmp_path)
    assert bake["stats"]["buildings"] >= 1
    assert len(bake["buildings"]) == bake["stats"]["buildings"]
    first = bake["buildings"][0]
    assert first["building"]["walls"]
    assert first["building"]["openings"]


def _front_window_signature(building: dict) -> tuple:
    wins = [
        (round(float(o["offset"]), 2), round(float(o["width"]), 2), bool(o.get("shutters")))
        for o in building.get("openings", [])
        if o.get("kind") == "window" and o.get("wall_id") == "ext-s" and float(o.get("sill", 0)) < 2.5
    ]
    return tuple(sorted(wins))


def _facade_detail_signature(building: dict) -> tuple:
    facade = building.get("facade", {})
    roof = building.get("roof", {})
    return (
        facade.get("window_layout"),
        facade.get("door_style"),
        round(float(facade.get("porch_depth", 0)), 2),
        int(facade.get("porch_steps", 1)),
        bool(facade.get("porch_posts")),
        round(float(facade.get("door_trim", 0)), 3),
        facade.get("window_mullion"),
        bool(facade.get("belt_course")),
        bool(facade.get("quoins")),
        bool(facade.get("cornice")),
        int(facade.get("cornice_layers", 2)),
        roof.get("kind"),
        round(float(roof.get("pitch", 0)), 2),
        round(float(roof.get("overhang", 0)), 2),
        bool(roof.get("chimney")),
    )


def test_urban_facade_varies_by_seed():
    a = generate_urban_building(101, "townhouse", lot_w=8.0, lot_d=10.0)
    b = generate_urban_building(909, "townhouse", lot_w=8.0, lot_d=10.0)
    assert a["facade"]["window_layout"] in ("two_pane", "three_pane", "shuttered")
    assert b["facade"]["door_style"] in ("centered", "offset_left", "offset_right")
    assert a["facade"]["window_mullion"] in ("cross", "vertical", "none")
    assert 1 <= int(a["facade"]["porch_steps"]) <= 3
    assert isinstance(a["facade"]["porch_posts"], bool)
    assert 2 <= int(a["facade"]["cornice_layers"]) <= 3
    assert a.get("openings")
    front_doors = [o for o in a["openings"] if o.get("kind") == "door" and o.get("wall_id") == "ext-s"]
    assert front_doors and front_doors[0]["sill"] == 0.0
    # Different seeds should diverge in openings and/or roof/detail keys.
    assert _front_window_signature(a) != _front_window_signature(b) or _facade_detail_signature(a) != _facade_detail_signature(b)


def test_urban_facade_detail_fields_deterministic():
    a = generate_urban_building(55, "shop", lot_w=9.0, lot_d=10.0)
    b = generate_urban_building(55, "shop", lot_w=9.0, lot_d=10.0)
    assert a["facade"] == b["facade"]
    assert "porch_steps" in a["facade"]
    assert "porch_posts" in a["facade"]
    assert "window_mullion" in a["facade"]
    assert "cornice_layers" in a["facade"]


def test_house_facade_varies_by_seed():
    a = generate_house(seed=12, style="cottage")
    b = generate_house(seed=88, style="cottage")
    assert a["facade"]["window_layout"] in ("two_pane", "three_pane", "shuttered")
    assert "chimney" in a["roof"]
    assert _front_window_signature(a) != _front_window_signature(b) or _facade_detail_signature(a) != _facade_detail_signature(b)


def test_town_has_enterable_buildings_with_interior_props():
    spec = HeightfieldSpec(seed=42, res_x=64, res_z=64, size_x=256, size_z=256, max_height=24)
    heights = generate_heightmap(spec)
    town = generate_town(
        heights,
        spec.res_x,
        spec.res_z,
        spec.size_x,
        spec.size_z,
        SeededRNG("town-arch-test"),
        water_level=2.0,
    )
    buildings = town["buildings"]
    assert 35 <= len(buildings) <= 70
    assert float(town["pad"]["radius"]) >= 70.0
    for item in buildings:
        building = item["building"]
        assert building.get("exterior_only") is not True
        assert building.get("rooms")
        front = [
            o
            for o in building.get("openings", [])
            if o.get("kind") == "door" and o.get("wall_id") == "ext-s"
        ]
        assert front
        assert front[0]["sill"] == 0.0
        assert float(front[0]["width"]) >= 1.5
        props = building.get("interior_props") or []
        kinds = {p.get("kind") for p in props}
        assert "rug" in kinds
        assert "lamp" in kinds
        assert kinds & {"table", "counter", "shelf"}
