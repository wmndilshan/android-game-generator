import json
import shutil
import subprocess

import pytest

from gamefactory.core.config import GODOT_BIN
from gamefactory.kits import KITS, build_config, choose_kit, scaffold_project
from gamefactory.content.phases import phase1_understand
from gamefactory.ir.schema import create_ir_from_prompt

PROMPTS = {
    "A first-person arena shooter against robots on a space station": ("shooter", "first_person"),
    "Third-person zombie survival in a dead forest with a boss": ("shooter", "third_person"),
    "Top-down dungeon crawler where I fight skeletons": ("shooter", "top_down"),
    "An arcade kart racing game on a seaside track": ("racing", "chase"),
    "A neon endless runner through a city": ("runner", "chase"),
    "A snowy mountain platformer with jumping and stars to collect": ("platformer", "side"),
    "A cozy puzzle game about arranging furniture": ("blank", "top_down"),
    "An episode style romance drama where my choices change the ending": ("story", "fixed"),
}


def ir_for(prompt: str) -> dict:
    return create_ir_from_prompt("", phase1_understand(prompt))


@pytest.mark.parametrize("prompt,expected", PROMPTS.items())
def test_each_prompt_gets_the_right_kit(prompt, expected):
    choice = choose_kit(ir_for(prompt))
    assert (choice["kit"], choice["camera"]) == expected


def test_collectibles_only_when_the_idea_asks_for_them():
    assert build_config(ir_for("Third-person zombie survival in a dead forest"))["collectibles"] is None
    config = build_config(ir_for("A platformer where I collect stars"))
    assert config["collectibles"]["label"] == "Stars" and config["hud"]["score_label"] == "Stars"


def test_config_objective_and_controls_follow_the_genre():
    racing = build_config(ir_for("kart racing"))
    assert racing["objective"]["type"] == "laps" and [b["action"] for b in racing["controls"]["buttons"]] == ["gas", "brake"]
    runner = build_config(ir_for("endless runner"))
    assert runner["orientation"] == "portrait" and runner["controls"]["joystick"] is False
    boss = build_config(ir_for("zombie survival with a boss"))
    assert boss["objective"]["type"] == "boss_defeated" and boss["enemies"]["boss"] is True


def test_declared_kit_wins_over_keywords():
    ir = ir_for("kart racing")
    ir["game"]["kit"] = "runner"
    assert choose_kit(ir)["kit"] == "runner"


def test_installed_assets_become_props_and_ground(tmp_path):
    assets = [
        {"kind": "model", "installed": {"scene": "res://scenes/props/rock.tscn"}},
        {"kind": "pack", "installed": {"scenes": "res://scenes/props/k/a.tscn, res://scenes/props/k/b.tscn"}},
        {"kind": "texture", "installed": {"material": "res://materials/grass.tres"}},
    ]
    config = build_config(ir_for("forest survival"), assets)
    assert config["props"]["scenes"] == ["res://scenes/props/rock.tscn", "res://scenes/props/k/a.tscn", "res://scenes/props/k/b.tscn"]
    assert config["ground_material"] == "res://materials/grass.tres"


@pytest.mark.parametrize("kit", sorted(KITS))
def test_scaffold_writes_a_complete_project(tmp_path, kit):
    ir = ir_for("forest survival")
    ir["game"]["kit"] = kit
    config = scaffold_project(ir, tmp_path)
    assert json.loads((tmp_path / "game_config.json").read_text())["kit"] == kit
    assert (tmp_path / "scripts" / "kit" / KITS[kit]["script"]).exists()
    for name in ("Config", "Game", "TouchHud", "World", "Joystick", "TouchButton", "Sfx", "Pickup", "VegetationFactory", "ArchitectureFactory"):
        assert (tmp_path / "scripts" / "common" / f"{name}.gd").exists()
    for name in ("Inventory", "QuestLog"):
        assert (tmp_path / "scripts" / "systems" / f"{name}.gd").exists()
    if kit == "platformer":
        kit_script = (tmp_path / "scripts" / "kit" / "Platformer.gd").read_text()
        assert "coyote" in kit_script and "player == null" in kit_script
        for name in ("IcePatch", "MovingPlatform", "CheckpointFlag"):
            assert (tmp_path / "scripts" / "common" / f"{name}.gd").exists()
    assert KITS[kit]["script"] in (tmp_path / "scenes" / "main" / "Main.tscn").read_text()
    assert (tmp_path / "audio" / "sfx" / "shoot.wav").exists()
    project = (tmp_path / "project.godot").read_text()
    assert 'run/main_scene="res://scenes/main/Title.tscn"' in project and "Config=" in project
    assert config["orientation"] == KITS[kit]["orientation"]


@pytest.mark.skipif(not GODOT_BIN.exists(), reason="Godot is not installed")
@pytest.mark.parametrize("kit", sorted(KITS))
def test_every_kit_runs_headless_without_script_errors(tmp_path, kit):
    ir = ir_for("forest survival with enemies and a boss")
    ir["game"]["kit"] = kit
    scaffold_project(ir, tmp_path)
    subprocess.run([str(GODOT_BIN), "--headless", "--path", str(tmp_path), "--import"], capture_output=True, timeout=180)
    result = subprocess.run([str(GODOT_BIN), "--headless", "--path", str(tmp_path), "res://scenes/main/Main.tscn", "--quit-after", "180"], capture_output=True, text=True, timeout=120)
    problems = [line for line in (result.stdout + result.stderr).splitlines() if "SCRIPT ERROR" in line or "Parse Error" in line]
    assert result.returncode == 0 and not problems, problems[:5]
    title = subprocess.run([str(GODOT_BIN), "--headless", "--path", str(tmp_path), "--quit-after", "60"], capture_output=True, text=True, timeout=120)
    assert not [l for l in (title.stdout + title.stderr).splitlines() if "SCRIPT ERROR" in l or "Parse Error" in l]
    shutil.rmtree(tmp_path / ".godot", ignore_errors=True)


def test_fallback_story_is_valid_and_repair_fixes_broken_scripts():
    from gamefactory.content.story import fallback_story, repair_story, validate_story

    assert validate_story(fallback_story()) == []
    broken = fallback_story()
    broken["nodes"][1]["choices"][0]["next"] = "missing"
    broken["nodes"][2]["location"] = "nowhere"
    broken["nodes"].append({"id": "orphan", "location": "cafe", "lines": [{"speaker": "narrator", "text": "x", "mood": "neutral"}], "choices": [], "present": [], "next": "", "ending": "", "chapter": "", "shot": "wide", "prompt": "", "chapter_end": False})
    assert validate_story(broken)
    assert validate_story(repair_story(broken)) == []


def test_story_kit_writes_story_and_actor_config(tmp_path):
    from gamefactory.content.story import fallback_story

    ir = ir_for("An episode style romance drama")
    ir["story"] = fallback_story()
    assets = [{"kind": "character", "role": "character:mara", "installed": {"scene": "res://scenes/characters/x.tscn"}}]
    config = scaffold_project(ir, tmp_path, assets)
    assert config["actors"] == {"mara": "res://scenes/characters/x.tscn"}
    assert json.loads((tmp_path / "story.json").read_text())["start"] == "c1_intro"
