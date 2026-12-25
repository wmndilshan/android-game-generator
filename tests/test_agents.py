import json

import pytest

from gamefactory.core.config import PROJECT_PATH
from gamefactory.pipeline import graph as factory_graph
from gamefactory.pipeline.llm import BudgetExceeded, UsageTracker
from gamefactory.pipeline.state import FactoryState
from gamefactory.pipeline.tools.project import PathError, extract_errors, make_project_tools, resolve


def state(**overrides) -> FactoryState:
    base: FactoryState = {"options": {"android": True, "use_device": True, "max_repairs": 2, "art_rounds": 0}, "repair_attempts": 0}
    base.update(overrides)
    return base


def test_routing_happy_path():
    s = state(validation={"valid": True}, build={"success": True}, device={"ok": True}, playtest={"ok": True, "crashes": []})
    assert factory_graph.next_node("validate", s) == "build"
    assert factory_graph.next_node("build", s) == "deploy"
    assert factory_graph.next_node("deploy", s) == "playtest"
    assert factory_graph.next_node("playtest", s) == "polish"
    assert factory_graph.next_node("polish", s) == "deliver"
    assert factory_graph.next_node("polish", {**s, "polished": True}) == "validate"


def test_routing_repairs_on_any_playtest_failure():
    soft = state(playtest={"ok": False, "crashes": [], "issues": ["janky frames 80%"]}, repair_attempts=0)
    assert factory_graph.next_node("playtest", soft) == "repair"
    hard = state(playtest={"ok": False, "crashes": ["fatal"], "issues": []}, repair_attempts=0)
    assert factory_graph.next_node("playtest", hard) == "repair"


def test_routing_repairs_then_gives_up():
    failing = state(validation={"valid": False, "errors": ["x"]})
    assert factory_graph.next_node("validate", failing) == "repair"
    exhausted = state(validation={"valid": False, "errors": ["x"]}, repair_attempts=2)
    assert factory_graph.next_node("validate", exhausted) == "deliver"
    assert factory_graph.next_node("repair", failing) == "validate"


def test_routing_skips_android_and_device():
    s = state(validation={"valid": True})
    s["options"]["android"] = False
    assert factory_graph.next_node("validate", s) == "deliver"
    s = state(build={"success": True})
    s["options"]["use_device"] = False
    assert factory_graph.next_node("build", s) == "deliver"
    assert factory_graph.next_node("deploy", state(device={"skipped": True, "ok": False})) == "deliver"


def test_graph_runs_nodes_in_order(monkeypatch):
    visited = []

    def stub(name, update):
        def run(_state):
            visited.append(name)
            return update

        return run

    updates = {
        "clarify": {}, "understand": {"ir": {}}, "research": {}, "plan": {}, "write_story": {}, "find_assets": {}, "scaffold": {},
        "implement_next": {},
        "validate": {"validation": {"valid": True, "errors": []}},
        "build": {"build": {"success": True}},
        "deliver": {"status": "success"},
    }
    others = {name: stub(name, {}) for name in ("iterate", "repair", "deploy", "playtest", "polish", "art_capture", "art_review", "art_fix")}
    monkeypatch.setattr(factory_graph, "NODES", {name: stub(name, update) for name, update in updates.items()} | others)
    result = factory_graph.build_graph().invoke({"prompt": "x", "options": {"android": True, "use_device": False, "art_rounds": 0}, "log": []})
    assert visited == ["clarify", "understand", "research", "plan", "write_story", "find_assets", "scaffold", "implement_next", "validate", "build", "deliver"]
    assert result["status"] == "success"


def test_structured_output_is_not_counted_as_work():
    from gamefactory.pipeline.stages._impl import _real_tool_calls

    class Message:
        tool_calls = [{"name": "DesignBrief", "args": {}}, {"name": "web_search", "args": {"query": "platformer"}}]

    assert _real_tool_calls(Message(), "DesignBrief") == 1


def test_usage_tracker_enforces_budget():
    tracker = UsageTracker(max_calls=2)
    tracker.on_chat_model_start({}, [])
    tracker.on_chat_model_start({}, [])
    with pytest.raises(BudgetExceeded):
        tracker.on_chat_model_start({}, [])
    assert tracker.summary()["calls"] == 2


def test_project_paths_are_confined():
    for bad in ("../etc/passwd", "/etc/passwd", ".godot/x", "a b.gd", "scripts/../../x"):
        with pytest.raises(PathError):
            resolve(PROJECT_PATH, bad)


def test_project_tools_edit_cycle(tmp_path):
    tools = {t.name: t for t in make_project_tools(tmp_path)}
    assert "Wrote scripts/a.gd" in tools["write_file"].invoke({"path": "scripts/a.gd", "content": "extends Node\nvar x = 1\n"})
    assert "Replaced 1" in tools["replace_text"].invoke({"path": "scripts/a.gd", "find": "x = 1", "replace": "x = 2"})
    assert "x = 2" in tools["read_file"].invoke({"path": "scripts/a.gd"})
    assert "isn't in" in tools["replace_text"].invoke({"path": "scripts/a.gd", "find": "nope", "replace": ""})
    assert "cannot be written" in tools["write_file"].invoke({"path": "project.godot", "content": "x"})
    assert "cannot be written" in tools["write_file"].invoke({"path": "bin/evil.sh", "content": "x"})
    assert "scripts/a.gd" in tools["list_files"].invoke({})
    assert "Deleted" in tools["delete_file"].invoke({"path": "scripts/a.gd"})


def test_extract_errors_keeps_only_error_lines():
    output = "loading\nSCRIPT ERROR: Parse Error: bad\n   at: res://a.gd:3\nERROR: Failed to load script\nok"
    assert extract_errors(output) == ["SCRIPT ERROR: Parse Error: bad", "ERROR: Failed to load script"]


def test_state_is_json_serialisable():
    from gamefactory.pipeline.runner import initial_state

    json.dumps(initial_state("a zombie game", offline=True))


def test_durable_app_registers_function():
    from gamefactory.server.app import create_app

    paths = {getattr(route, "path", None) for route in create_app().routes}
    assert "/api/inngest" in paths and "/api/projects" in paths


def test_export_presets_follow_target_abis(tmp_path):
    from gamefactory.build.build import create_android_export_presets

    content = open(create_android_export_presets(str(tmp_path), abis=("armeabi-v7a",))).read()
    assert "architectures/armeabi-v7a=true" in content and "architectures/arm64-v8a=false" in content
    both = open(create_android_export_presets(str(tmp_path))).read()
    assert "architectures/armeabi-v7a=true" in both and "architectures/arm64-v8a=true" in both


def test_rate_limited_agent_runs_are_retried(monkeypatch):
    from gamefactory.pipeline.stages import _impl as nodes

    class GoogleRateLimitError(Exception):
        pass

    calls = []

    def flaky(*args, **kwargs):
        calls.append(1)
        if len(calls) < 3:
            raise GoogleRateLimitError("429 RESOURCE_EXHAUSTED")
        return "done", None, 0

    sleeps = []
    monkeypatch.setattr(nodes, "_stream_agent_once", flaky)
    monkeypatch.setattr(nodes.time, "sleep", sleeps.append)
    assert nodes._stream_agent([], "system", "request", 10) == ("done", None)
    assert sleeps == [30, 60]

    monkeypatch.setattr(nodes, "_stream_agent_once", lambda *a, **k: (_ for _ in ()).throw(ValueError("boom")))
    with pytest.raises(ValueError):
        nodes._stream_agent([], "system", "request", 10)


def test_iterate_carries_the_project_ir(monkeypatch):
    from gamefactory.pipeline import nodes
    from gamefactory.ir.schema import get_default_ir

    monkeypatch.setattr("gamefactory.ir.schema.load_ir", get_default_ir)
    update = nodes.iterate({"mode": "iterate", "request": "x", "options": {"offline": True}, "plan": []})
    assert update["ir"]["game"]["title"] == "Untitled Game" and "assets" in update


def test_art_loop_routing():
    base = state(validation={"valid": True})
    base["options"]["art_rounds"] = 3
    assert factory_graph.next_node("validate", base) == "art_capture"
    assert factory_graph.next_node("art_capture", base) == "art_review"
    running = {**base, "art": {"round": 1, "done": False}}
    assert factory_graph.next_node("art_review", running) == "art_fix"
    assert factory_graph.next_node("art_fix", running) == "art_capture"
    finished = {**base, "art": {"round": 3, "done": True}}
    assert factory_graph.next_node("art_review", finished) == "build"
    assert factory_graph.next_node("validate", finished) == "build"
    finished["options"]["android"] = False
    assert factory_graph.next_node("art_fix", finished) == "deliver"


def test_surface_queries_exist_for_every_asset_kit():
    from gamefactory.pipeline import nodes

    for kit in ("shooter", "racing", "runner", "platformer", "blank"):
        assert nodes._surface_queries("forest", kit)
    snow = nodes._surface_queries("snow", "platformer")
    assert any(role == "ice" for _, _, role in snow)
    packs = nodes._pack_queries("snow", "platformer")
    assert packs
    assert all("blaster" not in q.lower() and "weapon" not in q.lower() for q, _, _ in packs)
    assert nodes._sfx_query("platformer")[0] == "jump"


def test_critical_asset_notes_ignore_pack_sfx_misses():
    from gamefactory.pipeline import nodes

    notes = [
        "download failed, using generated surfaces: blaster-kit: download link not found",
        "download failed, using generated surfaces: impact-sounds: download link not found",
        "no licensed match for 'snowy pine tree' (model); using generated scenery",
        "no licensed match for 'dirt ground' (texture); using generated ground",
    ]
    critical = nodes._critical_asset_notes(notes)
    assert critical == ["no licensed match for 'dirt ground' (texture); using generated ground"]


def test_deliver_marks_partial_for_feature_gaps_and_missing_device(tmp_path, monkeypatch):
    from gamefactory.pipeline import nodes

    monkeypatch.setattr(nodes, "WORKSPACE", tmp_path)
    monkeypatch.setattr(nodes, "BUILD_DIR", tmp_path / "build")
    (tmp_path / "build" / "reports").mkdir(parents=True)
    monkeypatch.setattr(nodes, "godot_get_version", lambda: "test")
    monkeypatch.setattr(nodes, "emit", lambda *args, **kwargs: None)

    plan = [
        {"id": "feat-core", "kind": "feature", "status": "failed", "title": "Core"},
        {"id": "feat-covered", "kind": "feature", "status": "skipped", "title": "Covered"},
        {"id": "validate", "kind": "test", "status": "done", "title": "Validate"},
    ]
    result = nodes.deliver(
        {
            "ir": {"game": {"title": "Test"}},
            "plan": plan,
            "validation": {"valid": True},
            "build": {"success": True},
            "options": {"android": True, "use_device": True},
            "findings": [{"id": "exposure_low", "severity": "high", "status": "open"}],
            "asset_notes": ["no licensed match for 'dirt ground' (texture); using generated ground"],
            "llm_usage": {"calls": 12, "input_tokens": 100, "output_tokens": 50},
            "log": [],
        }
    )
    assert result["status"] == "partial"
    assert set(result["report"]["problems"]) >= {"device", "playtest", "features", "art", "assets"}
    assert result["report"]["feature_gaps"] == ["feat-core"]
    assert "feat-covered" not in result["report"]["feature_gaps"]
    assert result["report"]["llm_usage"]["calls"] == 12
