"""puzzle2d kit: routing, config, scaffolded project and shipped files."""
import json

import pytest

from gamefactory.kits import KITS, build_config, choose_kit, scaffold_project
from gamefactory.content.phases import phase1_understand
from gamefactory.ir.schema import create_ir_from_prompt

PROMPTS = {
    "A bottle fill game where I pour water between bottles to sort colours": ("puzzle2d", "fixed"),
    "Water sort puzzle with colourful liquids in tubes": ("puzzle2d", "fixed"),
    "Bus fill game: send the waiting crowd onto the right colour bus": ("puzzle2d", "fixed"),
    "Colour bus fill hyper-casual puzzle where riders board matching buses": ("puzzle2d", "fixed"),
    "Save me pull the pin game: drop the gold on the hero, avoid lava": ("puzzle2d", "fixed"),
    "A 2D match-3 puzzle game about gems": ("puzzle2d", "fixed"),
    "A sokoban crate puzzle in 2D": ("puzzle2d", "fixed"),
}


def ir_for(prompt: str) -> dict:
    return create_ir_from_prompt("", phase1_understand(prompt))


@pytest.mark.parametrize("prompt,expected", PROMPTS.items())
def test_fill_prompts_route_to_puzzle2d(prompt, expected):
    assert (choose_kit(ir_for(prompt))["kit"], choose_kit(ir_for(prompt))["camera"]) == expected


def test_declared_puzzle2d_kit_wins():
    ir = ir_for("A first-person arena shooter against robots on a space station")
    ir["game"]["kit"] = "puzzle2d"
    assert choose_kit(ir)["kit"] == "puzzle2d"


def test_shooter_prompts_still_route_to_shooter():
    choice = choose_kit(ir_for("A first-person arena shooter against robots on a space station"))
    assert choice["kit"] == "shooter"


def test_config_for_puzzle2d_is_2d_first():
    config = build_config(ir_for("Bottle fill water sort puzzle"))
    assert config["kit"] == "puzzle2d"
    assert config["orientation"] == "portrait"
    assert config["controls"]["joystick"] is False and config["controls"]["buttons"] == []
    assert config["objective"]["type"] == "levels"
    assert config["hud"]["score_label"] == "Level"
    assert config["gameplay"]["mode"] in ("water_sort", "bus_fill", "save_me", "auto")
    assert config["editor"]["enabled"] == "auto"
    assert config["world_gen"]["enabled"] is False


def test_scaffold_project_builds_2d_project(tmp_path):
    from gamefactory.levels import validate_pack

    project = tmp_path / "game"
    config = scaffold_project(ir_for("Save me pull the pin puzzle game"), project, assets=[])
    assert config["kit"] == "puzzle2d"
    # Node2D root scene, not Node3D
    main = (project / "scenes" / "main" / "Main.tscn").read_text()
    assert 'type="Node2D"' in main and "Puzzle2D.gd" in main
    # levels.json exists, is valid and mode-guessed
    pack = json.loads((project / "levels.json").read_text())
    errors, _ = validate_pack(pack)
    assert errors == []
    assert pack["levels"] and pack["levels"][0]["mode"] == "save_me"
    assert config["objective"]["target"] == len(pack["levels"])
    # kit scripts copied in
    assert (project / "scripts" / "kit" / "Puzzle2D.gd").is_file()
    assert (project / "scripts" / "kit" / "BottleFill.gd").is_file()
    assert (project / "scripts" / "kit" / "BusFill.gd").is_file()
    assert (project / "scripts" / "kit" / "SaveMe.gd").is_file()
    assert (project / "scripts" / "kit" / "Editor2D.gd").is_file()
    assert (project / "scripts" / "kit" / "AUTHORING.md").is_file()
    assert (project / "scripts" / "common" / "Levels.gd").is_file()
    # 3D-only kit entries are absent from the config
    game_config = json.loads((project / "game_config.json").read_text())
    assert game_config["props"]["count"] == 0 and game_config["actors"] == {}


def test_kits_catalog_lists_puzzle2d():
    assert KITS["puzzle2d"]["script"] == "Puzzle2D.gd"
    assert KITS["puzzle2d"]["orientation"] == "portrait"


def test_plan_features_exist_for_puzzle2d():
    from gamefactory.pipeline.plan import FEATURES_BY_KIT

    ids = {feature["id"] for feature in FEATURES_BY_KIT["puzzle2d"]}
    assert {"levels", "core", "flow", "juice"} <= ids
