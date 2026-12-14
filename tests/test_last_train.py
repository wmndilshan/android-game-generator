import json
import re
from pathlib import Path

import pytest

from gamefactory.content.story import normalize_story, validate_story
from gamefactory.content.story_sim import apply_effects, available, explore, find_playthrough, new_state, play, score

FIXTURE = Path(__file__).parent / "fixtures" / "last_train.json"


@pytest.fixture(scope="module")
def story():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_script_validates_and_every_ending_is_reachable(story):
    assert validate_story(story) == []
    result = explore(story)
    assert result["endings"] == ["A", "B", "C", "D"]
    assert result["stuck"] == [] and result["unvisited"] == [] and not result["truncated"]


def test_ending_a_requires_evidence_preparation_and_signal(story):
    path = find_playthrough(story, "A")
    result = play(story, path)
    vars_ = result["state"]["vars"]
    assert result["ending"] == "A"
    assert vars_["Evidence"] >= 4 and vars_["Preparation"] >= 2 and "signal_changed" in result["state"]["flags"]


def test_ending_b_without_ending_a_conditions(story):
    path = find_playthrough(story, "B", predicate=lambda s: "signal_changed" not in s["flags"])
    result = play(story, path)
    assert result["ending"] == "B" and "boarded_train" in result["state"]["flags"]


def test_ending_c_rescue_and_survival(story):
    result = play(story, find_playthrough(story, "C"))
    assert result["ending"] == "C" and result["state"]["vars"]["Survival"] == 1


def test_ending_d_early_escape_is_a_normal_ending(story):
    result = play(story, find_playthrough(story, "D"))
    assert result["ending"] == "D" and "score" in result


def test_revisiting_a_collected_clue_never_scores_twice(story):
    state = new_state(story)
    gives = [e["give"] for e in sum((c["effects"] for n in story["nodes"] for c in n["choices"]), []) if e.get("give")]
    item = gives[0]
    apply_effects(story, state, [{"give": item}])
    after_first = dict(state["vars"])
    apply_effects(story, state, [{"give": item}])
    assert state["vars"] == after_first
    once = [(n, c) for n in story["nodes"] for c in n["choices"] if c.get("once")]
    assert once, "searches must be once-only"


def test_once_choices_disappear_after_use(story):
    node = next(n for n in story["nodes"] if any(c.get("once") for c in n["choices"]))
    state = new_state(story)
    first = available(node, state)
    index = next(i for i in first if node["choices"][i].get("once"))
    state["used"].add(node["choices"][index].get("id"))
    assert index not in available(node, state)


def test_trust_values_change_and_are_clamped(story):
    helped = play(story, ["c1_reply", "c2_help"] + [None] * 0 or [])
    state = new_state(story)
    apply_effects(story, state, [{"var": "NethmiTrust", "add": 99}])
    assert state["vars"]["NethmiTrust"] == 5
    apply_effects(story, state, [{"var": "NethmiTrust", "add": -99}])
    assert state["vars"]["NethmiTrust"] == 0
    assert helped["trail"][:2] == ["n1_arrival", "n2_encounter"]
    help_choice = next(c for n in story["nodes"] for c in n["choices"] if c["id"] == "c2_help")
    assert any(e.get("var") == "NethmiTrust" and e["add"] == 2 for e in help_choice["effects"])


def test_unavailable_choices_are_hidden(story):
    final = next(n for n in story["nodes"] if n["id"] == "n8_final")
    state = new_state(story)
    visible = [final["choices"][i]["id"] for i in available(final, state)]
    assert "n8_final_1" not in visible and "n8_final_3" not in visible
    assert "n8_final_4" in visible


def test_score_formula_and_labels(story):
    state = new_state(story)
    state["vars"].update({"Evidence": 5, "NethmiTrust": 5, "JayasenaTrust": 5, "Preparation": 3, "Survival": 1})
    total, label = score(story, state)
    assert round(total) == 100 and label == story["scoring"]["labels"][0]["label"]
    state["vars"].update({"Evidence": 0, "NethmiTrust": 0, "JayasenaTrust": 0, "Preparation": 0, "Survival": 0})
    assert score(story, state)[0] == 0


def test_every_player_facing_string_is_sinhala_only(story):
    story = normalize_story(json.loads(json.dumps(story)))
    strings = []
    for node in story["nodes"]:
        strings += [line["text"] for line in node["lines"]] + [node["prompt"], node["chapter"]] + [c["text"] for c in node["choices"]]
    strings += [i["name"] for i in story["items"]] + [i["description"] for i in story["items"]]
    strings += [e["title"] for e in story["endings"]] + [e["text"] for e in story["endings"]] + list(story["ui"].values())
    strings += [v["label"] for v in story["variables"]] + [c["name"] for c in story["characters"]]
    assert story["language"] == "si"
    assert not [s for s in strings if re.search(r"[A-Za-z]", s or "")]


def test_state_reset_restores_initial_values(story):
    state = new_state(story)
    apply_effects(story, state, [{"var": "Evidence", "add": 3}, {"flag": "x"}])
    fresh = new_state(story)
    assert fresh["vars"]["Evidence"] == 0 and fresh["vars"]["Survival"] == 1 and not fresh["flags"] and not fresh["items"]


def test_sinhala_title_has_no_english_suffix():
    story = normalize_story({"title": "අවසන් දුම්රිය (The Last Train)", "nodes": [], "characters": [], "endings": []})
    assert story["title"] == "අවසන් දුම්රිය" and story["language"] == "si"


def test_ambience_sounds_are_generated_for_story_projects(tmp_path):
    from gamefactory.kits import scaffold_project
    from gamefactory.content.phases import phase1_understand
    from gamefactory.ir.schema import create_ir_from_prompt

    ir = create_ir_from_prompt("", phase1_understand("an episode style romance drama with choices"))
    ir["story"] = json.loads(FIXTURE.read_text(encoding="utf-8"))
    scaffold_project(ir, tmp_path)
    for name in ("rain", "thunder", "horn", "static", "drip"):
        assert (tmp_path / "audio" / "sfx" / f"{name}.wav").exists()
    assert (tmp_path / "fonts" / "NotoSansSinhala-Regular.ttf").exists()
    assert 'theme/custom_font="res://fonts/NotoSansSinhala-Regular.ttf"' in (tmp_path / "project.godot").read_text()
    assert json.loads((tmp_path / "game_config.json").read_text())["language"] == "si"
