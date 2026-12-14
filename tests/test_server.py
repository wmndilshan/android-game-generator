import json

import pytest
from fastapi.testclient import TestClient

from gamefactory.api import runs
from gamefactory.api.store import Store
from gamefactory.core.events import bind_project, emit, store
from gamefactory.pipeline import graph as factory_graph
from gamefactory.pipeline.plan import TodoTracker, base_plan, default_features, insert_features, next_pending_feature, progress, resolve_depth, set_status


@pytest.fixture
def db(tmp_path):
    return Store(tmp_path / "events.sqlite")


def test_events_are_ordered_and_idempotent(db):
    db.create_project("p1", "a game", {})
    first = db.append_event("p1", "message", {"text": "hi"}, key="k1")
    assert db.append_event("p1", "message", {"text": "hi again"}, key="k1") is None
    second = db.append_event("p1", "todo.updated", {"id": "plan"})
    assert [e["seq"] for e in db.events_since("p1")] == [first["seq"], second["seq"]]
    assert [e["type"] for e in db.events_since("p1", after_seq=first["seq"])] == ["todo.updated"]


def test_emit_is_a_noop_without_a_bound_project():
    assert emit("message", {"text": "x"}) is None


def test_emit_uses_the_bound_project():
    store().create_project("bound", "p", {})
    token = bind_project("bound")
    try:
        emit("message", {"text": "hello"})
    finally:
        from gamefactory.core.events import CURRENT_PROJECT

        CURRENT_PROJECT.reset(token)
    assert store().events_since("bound")[0]["payload"] == {"text": "hello"}


def test_plan_state_machine():
    plan = base_plan({"android": True, "use_device": True})
    assert [t["id"] for t in plan][:3] == ["understand", "research", "plan"]
    assert "deploy" in [t["id"] for t in plan]
    plan = insert_features(plan, default_features({"mechanics": ["shooting"], "entities": [{"id": "z"}]}))
    ids = [t["id"] for t in plan]
    assert ids.index("scaffold") < ids.index("feat-controls") < ids.index("validate")
    plan = set_status(plan, "feat-controls", "done")
    assert next_pending_feature(plan)["id"] != "feat-controls"
    assert progress(plan)["done"] == 1
    assert insert_features(plan, [{"id": "controls", "title": "dup"}]) == plan


def test_depth_auto_detects_systems_and_can_be_forced():
    assert resolve_depth("a snowy platformer") == "standard"
    assert resolve_depth("an rpg with a quest and an inventory") == "deep"
    assert resolve_depth("an rpg with a quest", {"depth": "standard"}) == "standard"
    assert resolve_depth("a jumper", {"depth": "deep"}) == "deep"
    ir = {"game": {"kit": "platformer"}}
    base = default_features(ir)
    deep = default_features(ir, deep=True)
    assert len(deep) == len(base) + 2
    assert any(feature["id"] == "checkpoint-score" for feature in deep)


def test_update_todo_tool_changes_plan_and_emits():
    store().create_project("todo", "p", {})
    token = bind_project("todo")
    try:
        tracker = TodoTracker(insert_features(base_plan({}), [{"id": "hud", "title": "HUD"}]))
        tool = tracker.tool()
        assert "feat-hud -> done" in tool.invoke({"id": "feat-hud", "status": "done", "detail": "ok"})
        assert "Unknown todo" in tool.invoke({"id": "nope", "status": "done"})
    finally:
        from gamefactory.core.events import CURRENT_PROJECT

        CURRENT_PROJECT.reset(token)
    event = store().events_since("todo")[0]
    assert event["type"] == "todo.updated" and event["payload"]["status"] == "done"


def test_feature_loop_routing():
    plan = insert_features(base_plan({"android": True}), [{"id": "a", "title": "A"}, {"id": "b", "title": "B"}])
    state = {"plan": plan, "options": {"android": True}}
    assert factory_graph.next_node("scaffold", state) == "implement_next"
    assert factory_graph.next_node("implement_next", state) == "implement_next"
    done = {**state, "plan": set_status(set_status(plan, "feat-a", "done"), "feat-b", "skipped")}
    assert factory_graph.next_node("implement_next", done) == "validate"


def test_instrumented_node_records_plan_and_events():
    store().create_project("inst", "p", {})
    node = factory_graph.with_reason("plan", lambda state: {"log": ["planned"], "plan": state["plan"]})
    update = node({"project_id": "inst", "options": {"android": False}, "log": []})
    statuses = {t["id"]: t["status"] for t in update["plan"]}
    assert statuses["plan"] == "done"
    types = [e["type"] for e in store().events_since("inst")]
    assert types[0] == "plan.created" and "node.started" in types and "node.finished" in types


@pytest.fixture
def client(monkeypatch):
    spawned = []
    monkeypatch.setattr(runs, "spawn_worker", lambda *args, **kwargs: spawned.append((args, kwargs)) or 123)
    monkeypatch.setattr(runs, "is_running", lambda project_id: False)
    from gamefactory.api.app import create_app

    test_client = TestClient(create_app())
    test_client.spawned = spawned
    return test_client


def test_create_project_and_stream_events(client):
    created = client.post("/api/projects", json={"prompt": "a zombie game", "options": {"offline": True}})
    assert created.status_code == 201
    project_id = created.json()["id"]
    assert client.spawned[0][0] == (project_id,)

    store().append_event(project_id, "todo.updated", {"id": "plan", "status": "done"})
    body = client.get(f"/api/projects/{project_id}/events?once=true").text
    events = [json.loads(line[5:]) for line in body.splitlines() if line.startswith("data:")]
    assert [e["type"] for e in events] == ["project.created", "message", "todo.updated"]

    later = client.get(f"/api/projects/{project_id}/events?once=true&after={events[0]['seq']}").text
    assert json.loads(later.splitlines()[1][5:])["type"] == "message"
    assert client.get(f"/api/projects/{project_id}/events?once=true", headers={"Last-Event-ID": str(events[-1]["seq"])}).text == ""


def test_artifacts_are_confined(client, tmp_path):
    project_id = client.post("/api/projects", json={"prompt": "something fun"}).json()["id"]
    dist = runs.project_dir(project_id) / "dist"
    dist.mkdir(parents=True)
    (dist / "game.apk").write_bytes(b"apk")
    assert client.get(f"/api/projects/{project_id}/artifacts/dist").json() == ["game.apk"]
    assert client.get(f"/api/projects/{project_id}/artifacts/dist/game.apk").content == b"apk"
    assert client.get(f"/api/projects/{project_id}/artifacts/dist/..%2F..%2Fserver.sqlite").status_code == 404
    assert client.get(f"/api/projects/{project_id}/artifacts/secrets/x").status_code == 404


def test_answers_and_unknown_project(client):
    project_id = client.post("/api/projects", json={"prompt": "something fun"}).json()["id"]
    assert client.post(f"/api/projects/{project_id}/answers", json={"answer": "A"}).status_code == 200
    assert store().events_since(project_id)[-1]["type"] == "question.answered"
    assert client.get("/api/projects/nope").status_code == 404
