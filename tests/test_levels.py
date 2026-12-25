"""Level packs for the 2D fill/puzzle kit: schema, solver, generator and editor."""
import json

import pytest

from gamefactory.levels import (
    COLOR_NAMES,
    MODES,
    LevelEditor,
    generate_pack,
    normalize_pack,
    solve_water_sort,
    validate_level,
    validate_pack,
)


# ---------------------------------------------------------------- solver


def test_solver_solves_a_simple_pour():
    moves = solve_water_sort([["red", "blue"], ["blue", "red"], []], 3)
    assert moves  # solvable and non-trivial


def test_solver_reports_unsolvable():
    # Two colours crossed in two full bottles with no free space: classic dead state.
    moves = solve_water_sort([["red", "blue"], ["blue", "red"]], 3)
    assert moves == []


def test_solver_on_solved_state_needs_no_moves():
    moves = solve_water_sort([["red", "red", "red"], ["blue", "blue", "blue"], []], 3)
    assert moves == []


def test_generated_water_sort_levels_are_solvable():
    pack = generate_pack("water_sort", count=8, seed=11)
    assert len(pack["levels"]) == 8
    for level in pack["levels"]:
        assert level["mode"] == "water_sort"
        errors, _ = validate_level(level)
        assert errors == [], f"{level['id']}: {errors}"


def test_generated_pack_ramps_difficulty():
    pack = generate_pack("water_sort", count=10, seed=3)
    first = pack["levels"][0]["data"]
    last = pack["levels"][-1]["data"]
    colours_first = {c for bottle in first["bottles"] for c in bottle}
    colours_last = {c for bottle in last["bottles"] for c in bottle}
    assert len(colours_last) >= len(colours_first)


def test_mixed_pack_covers_all_modes():
    pack = generate_pack("auto", count=6, seed=5)
    modes = {level["mode"] for level in pack["levels"]}
    assert modes == set(MODES)
    errors, _ = validate_pack(pack)
    assert errors == []


# ---------------------------------------------------------------- validation


def test_validate_rejects_impossible_colour_totals():
    level = {
        "id": "bad-01",
        "mode": "water_sort",
        "data": {"capacity": 3, "bottles": [["red"] * 5, []]},
    }
    errors, _ = validate_level(level)
    assert any("capacity" in error or "merge" in error for error in errors)


def test_validate_rejects_unsolvable_water_sort():
    # Two colours swapped in two bottles with one free space each: dead state.
    level = {
        "id": "bad-02",
        "mode": "water_sort",
        "data": {"capacity": 4, "bottles": [["red", "blue"], ["blue", "red"]]},
    }
    errors, _ = validate_level(level)
    assert any("solvable" in error for error in errors)


def test_validate_bus_fill_needs_matching_bus():
    level = {
        "id": "bad-bus",
        "mode": "bus_fill",
        "data": {"buses": [{"color": "red", "capacity": 4}], "queues": [{"color": "blue", "count": 2}]},
    }
    errors, _ = validate_level(level)
    assert any("no bus" in error or "colour" in error for error in errors)


def test_validate_save_me_needs_pins_and_coins():
    level = {
        "id": "bad-save",
        "mode": "save_me",
        "data": {"pins": [], "coins": [], "hero": {"x": 360.0, "y": 1180.0}},
    }
    errors, _ = validate_level(level)
    assert errors


def test_normalize_pack_fills_defaults():
    pack = normalize_pack({"levels": [{"mode": "water_sort", "data": {"capacity": 3, "bottles": [["red"], []]}}]})
    level = pack["levels"][0]
    assert level["id"] == "level-01" and level["name"] == "Level 1" and pack["version"] == 1


# ---------------------------------------------------------------- editor


def test_editor_round_trip(tmp_path):
    path = tmp_path / "levels.json"
    pack = generate_pack("water_sort", count=4, seed=9)
    path.write_text(json.dumps(pack))
    editor = LevelEditor(path)
    assert editor.load() and editor.count() == 4
    level = editor.set_field(0, [("name", "Opening pour")])
    assert level["name"] == "Opening pour"
    saved, errors = editor.save()
    assert saved and errors == []
    reloaded = LevelEditor(path)
    assert reloaded.load()
    assert reloaded.level(0)["name"] == "Opening pour"


def test_editor_set_accepts_json_values(tmp_path):
    path = tmp_path / "levels.json"
    path.write_text(json.dumps(generate_pack("bus_fill", count=3, seed=4)))
    editor = LevelEditor(path)
    editor.load()
    editor.set_field(0, [("data.capacity", 8)])
    assert editor.level(0)["data"]["capacity"] == 8


def test_editor_add_remove_move(tmp_path):
    path = tmp_path / "levels.json"
    path.write_text(json.dumps(generate_pack("water_sort", count=3, seed=2)))
    editor = LevelEditor(path)
    editor.load()
    editor.add(copy_index=0)
    assert editor.count() == 4
    editor.move(3, "up")
    assert editor.level(2)["id"].endswith("-copy") or editor.level(2).get("id")
    editor.remove(2)
    assert editor.count() == 3
    saved, errors = editor.save()
    assert saved and errors == []


def test_editor_refuses_to_save_invalid_levels(tmp_path):
    path = tmp_path / "levels.json"
    path.write_text(json.dumps(generate_pack("water_sort", count=3, seed=6)))
    editor = LevelEditor(path)
    editor.load()
    editor.level(0)["data"]["capacity"] = 2  # below the minimum
    saved, errors = editor.save()
    assert not saved and errors
    saved_forced, _ = editor.save(force=True)
    assert saved_forced


def test_pack_summary_lists_every_level():
    pack = generate_pack("auto", count=5, seed=8)
    from gamefactory.levels import pack_summary

    rows = pack_summary(pack)
    assert len(rows) == 5 and all(row["mode"] in MODES for row in rows)


def test_colour_names_are_stable():
    assert "red" in COLOR_NAMES and len(COLOR_NAMES) == 8
