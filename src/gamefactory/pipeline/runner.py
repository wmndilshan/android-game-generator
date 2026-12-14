import sqlite3
import time
from typing import Any, Dict, Iterator, Optional

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from gamefactory.pipeline.graph import build_graph, checkpoint_path
from gamefactory.pipeline.llm import reset_usage
from gamefactory.pipeline.state import FactoryState, Options

DEFAULT_OPTIONS: Options = {
    "android": True,
    "release": False,
    "use_device": False,
    "interactive": False,
    "offline": False,
    "max_repairs": 3,
    "playtest_steps": 12,
    "max_llm_calls": 80,
    "art_rounds": 3,
    "depth": "auto",
}


def new_thread_id() -> str:
    return f"game-{int(time.time())}"


def initial_state(prompt: str, project_id: Optional[str] = None, mode: str = "create", request: str = "", **options: Any) -> FactoryState:
    state: FactoryState = {"prompt": prompt, "options": {**DEFAULT_OPTIONS, **options}, "repair_attempts": 0, "log": [], "mode": mode, "request": request}
    if project_id:
        state["project_id"] = project_id
    return state


def stream_run(prompt: Optional[str], thread_id: str, resume: Any = None, project_id: Optional[str] = None, mode: str = "create", request: str = "", **options: Any) -> Iterator[Dict[str, Any]]:
    """Run (or resume) the factory graph, yielding each node's update. State is checkpointed to SQLite per step."""
    merged = {**DEFAULT_OPTIONS, **options}
    reset_usage(merged["max_llm_calls"])
    connection = sqlite3.connect(str(checkpoint_path()), check_same_thread=False)
    graph = build_graph(SqliteSaver(connection))
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 100}

    if resume is not None:
        payload: Any = Command(resume=resume)
    elif prompt is None:
        payload = None
    else:
        payload = initial_state(prompt, project_id=project_id, mode=mode, request=request, **options)

    try:
        for chunk in graph.stream(payload, config, stream_mode="updates"):
            yield chunk
    finally:
        connection.close()


def pending_question(thread_id: str) -> Optional[Dict[str, Any]]:
    connection = sqlite3.connect(str(checkpoint_path()), check_same_thread=False)
    try:
        snapshot = build_graph(SqliteSaver(connection)).get_state({"configurable": {"thread_id": thread_id}})
        interrupts = [i for task in snapshot.tasks for i in task.interrupts]
        return interrupts[0].value if interrupts else None
    finally:
        connection.close()
