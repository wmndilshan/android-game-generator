from pathlib import Path
from typing import Any, Callable, Dict, Optional

from langgraph.errors import GraphBubbleUp
from langgraph.graph import END, START, StateGraph

from gamefactory.pipeline import nodes
from gamefactory.pipeline.plan import STAGE_FOR_NODE, base_plan, progress, set_status
from gamefactory.pipeline.state import FactoryState
from gamefactory.core.config import AGENT_DIR
from gamefactory.core.events import CURRENT_PROJECT, emit

NODES: Dict[str, Callable[[FactoryState], Dict[str, Any]]] = {
    "clarify": nodes.clarify,
    "understand": nodes.understand,
    "research": nodes.research,
    "plan": nodes.plan,
    "write_story": nodes.write_story,
    "find_assets": nodes.find_assets,
    "scaffold": nodes.scaffold,
    "implement_next": nodes.implement_next,
    "iterate": nodes.iterate,
    "validate": nodes.validate,
    "art_capture": nodes.art_capture,
    "art_review": nodes.art_review,
    "art_fix": nodes.art_fix,
    "repair": nodes.repair,
    "build": nodes.build,
    "deploy": nodes.deploy,
    "playtest": nodes.playtest,
    "polish": nodes.polish,
    "deliver": nodes.deliver,
}

TARGETS: Dict[str, list] = {
    "clarify": ["understand"],
    "understand": ["research"],
    "research": ["plan"],
    "plan": ["write_story"],
    "write_story": ["find_assets"],
    "find_assets": ["scaffold"],
    "scaffold": ["implement_next"],
    "implement_next": ["implement_next", "validate"],
    "iterate": ["validate"],
    "validate": ["art_capture", "build", "deliver", "repair"],
    "art_capture": ["art_review"],
    "art_review": ["art_fix", "build", "deliver"],
    "art_fix": ["art_capture", "build", "deliver"],
    "repair": ["validate"],
    "build": ["deploy", "deliver", "repair"],
    "deploy": ["playtest", "deliver", "repair"],
    "playtest": ["polish", "deliver", "repair"],
    "polish": ["validate", "deliver"],
}

LINEAR = ["clarify", "understand", "research", "plan", "write_story", "find_assets", "scaffold"]
START_NODE = LINEAR[0]
ENTRY_TARGETS = ["clarify", "iterate"]


def entry_node(state: FactoryState) -> str:
    return "iterate" if state.get("mode") == "iterate" else START_NODE


def _can_repair(state: FactoryState) -> bool:
    return state.get("repair_attempts", 0) < state.get("options", {}).get("max_repairs", 3)


def _art_pending(state: FactoryState) -> bool:
    return state.get("options", {}).get("art_rounds", 3) > 0 and not state.get("art", {}).get("done")


def _repair_or_deliver(state: FactoryState) -> str:
    return "repair" if _can_repair(state) else "deliver"


def next_node(current: str, state: FactoryState) -> str:
    """Single source of truth for routing; used by LangGraph and by the Inngest durable runner."""
    options = state.get("options", {})
    if current in LINEAR[:-1]:
        return LINEAR[LINEAR.index(current) + 1]
    if current == "scaffold":
        return "implement_next"

    if current == "implement_next":
        from gamefactory.pipeline.plan import next_pending_feature

        return "implement_next" if next_pending_feature(state.get("plan", [])) else "validate"
    if current == "iterate":
        return "validate"

    if current == "validate":
        if state["validation"]["valid"]:
            if _art_pending(state):
                return "art_capture"
            return "build" if options.get("android") else "deliver"
        return _repair_or_deliver(state)

    if current == "art_capture":
        return "art_review"

    if current in ("art_review", "art_fix"):
        if not state.get("art", {}).get("done"):
            return "art_fix" if current == "art_review" else "art_capture"
        return "build" if options.get("android") else "deliver"

    if current == "repair":
        return "validate"

    if current == "build":
        if not state["build"]["success"]:
            return _repair_or_deliver(state)
        return "deploy" if options.get("use_device") else "deliver"

    if current == "deploy":
        if state["device"].get("skipped"):
            return "deliver"
        return "playtest" if state["device"]["ok"] else _repair_or_deliver(state)

    if current == "playtest":
        playtest = state["playtest"]
        if not playtest.get("ok", False):
            return _repair_or_deliver(state)
        return "polish"

    if current == "polish":
        return "validate" if state.get("polished") else "deliver"

    return END


REASON_ON_ROUTE = {"build": "build", "deploy": "device", "playtest": "playtest"}


def _stage_failed(name: str, merged: FactoryState) -> str:
    if name == "validate":
        return "done" if merged["validation"]["valid"] else "failed"
    if name == "build":
        return "done" if merged["build"]["success"] else "failed"
    if name == "deploy":
        return "skipped" if merged["device"].get("skipped") else "done" if merged["device"]["ok"] else "failed"
    if name == "playtest":
        return "done" if merged["playtest"]["ok"] else "failed"
    return "done"


def with_reason(name: str, fn: Callable[[FactoryState], Dict[str, Any]]) -> Callable[[FactoryState], Dict[str, Any]]:
    """Wrap a node with progress events, plan/todo bookkeeping and repair-reason tracking."""

    def wrapped(state: FactoryState) -> Dict[str, Any]:
        token = CURRENT_PROJECT.set(state.get("project_id"))
        visit = f"{name}:{state.get('repair_attempts', 0)}:{len(state.get('log', []))}"
        try:
            plan = state.get("plan")
            if not plan:
                plan = base_plan(state.get("options", {}), state.get("mode", "create"))
                emit("plan.created", {"todos": plan, "progress": progress(plan)}, key=f"plan0:{state.get('project_id')}")

            stage = STAGE_FOR_NODE.get(name)
            if stage and any(t["id"] == stage for t in plan):
                plan = set_status(plan, stage, "running")
                emit("todo.updated", {"id": stage, "status": "running", "progress": progress(plan)}, key=f"{visit}:run")
            emit("node.started", {"node": name}, key=f"{visit}:start")

            try:
                update = fn({**state, "plan": plan})
            except GraphBubbleUp:
                raise
            except Exception as error:
                if stage:
                    emit("todo.updated", {"id": stage, "status": "failed", "detail": str(error)[:200]}, key=f"{visit}:fail")
                emit("error", {"node": name, "message": f"{type(error).__name__}: {error}"[:500]})
                raise

            if name in nodes.AGENT_NODES:
                restored = nodes.protect_story_engine()
                if restored:
                    update = {**update, "log": [*update.get("log", []), f"restored the tested story engine files: {', '.join(restored)}"]}
            merged = {**state, **update}
            plan = update.get("plan", plan)
            if stage and any(t["id"] == stage for t in plan):
                status = _stage_failed(name, merged)
                plan = set_status(plan, stage, status)
                emit("todo.updated", {"id": stage, "status": status, "progress": progress(plan)}, key=f"{visit}:done")
            update["plan"] = plan
            # Keep a durable LLM usage snapshot on the graph state for deliver reporting.
            try:
                from gamefactory.pipeline.llm import USAGE

                update["llm_usage"] = USAGE.summary()
            except Exception:
                pass
            emit("node.finished", {"node": name, "log": update.get("log", [])}, key=f"{visit}:end")

            merged["plan"] = plan
            if next_node(name, merged) == "repair" and name in REASON_ON_ROUTE:
                update["repair_reason"] = REASON_ON_ROUTE[name]
            elif name == "validate":
                update["repair_reason"] = "validate"
            return update
        finally:
            CURRENT_PROJECT.reset(token)

    return wrapped


def build_graph(checkpointer: Optional[Any] = None):
    graph = StateGraph(FactoryState)
    for name, fn in NODES.items():
        graph.add_node(name, with_reason(name, fn))
    graph.add_conditional_edges(START, entry_node, ENTRY_TARGETS)
    for name in NODES:
        if name == "deliver":
            graph.add_edge(name, END)
        else:
            graph.add_conditional_edges(name, lambda state, current=name: next_node(current, state), TARGETS[name])
    return graph.compile(checkpointer=checkpointer)


def checkpoint_path() -> Path:
    AGENT_DIR.mkdir(parents=True, exist_ok=True)
    return AGENT_DIR / "graph.sqlite"
