import asyncio
import json
import logging
import os
import subprocess
import sys
from datetime import timedelta
from typing import Any, Dict, List

import inngest

from gamefactory.pipeline.graph import entry_node, next_node
from gamefactory.pipeline.runner import initial_state
from gamefactory.api import runs
from gamefactory.core.events import emit, store
from gamefactory.jobs.step import MARKER

EVENT_REQUESTED = "gamefactory/game.requested"
EVENT_ANSWER = "gamefactory/answer"
EVENT_CANCELLED = "gamefactory/game.cancelled"
EVENT_COMPLETED = "gamefactory/game.completed"
MAX_STEPS = 80
NODE_TIMEOUT_SECONDS = 3600

client = inngest.Inngest(
    app_id="gamefactory",
    logger=logging.getLogger("uvicorn"),
    is_production=bool(os.environ.get("INNGEST_SIGNING_KEY")),
)


class StepFailed(RuntimeError):
    pass


def _run_node(project_id: str, node: str, state: Dict[str, Any]) -> Dict[str, Any]:
    """Execute one graph node in the project's own workspace process and return its state update."""
    result = subprocess.run(
        [sys.executable, "-m", "gamefactory.workflows.step"],
        input=json.dumps({"node": node, "state": state}, default=str),
        capture_output=True,
        text=True,
        env=runs.worker_env(project_id),
        timeout=NODE_TIMEOUT_SECONDS,
    )
    if result.returncode != 0 or MARKER not in result.stdout:
        raise StepFailed(f"{node} failed: {result.stderr.strip()[-600:]}")
    return json.loads(result.stdout.rsplit(MARKER, 1)[1])


def _merge(state: Dict[str, Any], update: Dict[str, Any]) -> Dict[str, Any]:
    merged = {**state, **update}
    merged["log"] = [*state.get("log", []), *update.get("log", [])]
    return merged


@client.create_function(
    fn_id="generate-game",
    trigger=inngest.TriggerEvent(event=EVENT_REQUESTED),
    retries=2,
    concurrency=[inngest.Concurrency(limit=2)],
    cancel=[inngest.Cancel(event=EVENT_CANCELLED, if_exp="event.data.project_id == async.data.project_id")],
)
async def generate_game(ctx: inngest.Context) -> Dict[str, Any]:
    """Durable factory run: each graph node is one Inngest step in the project's own process, so a crash resumes at the last finished node."""
    project_id = ctx.event.data["project_id"]
    project = store().get_project(project_id)
    mode = ctx.event.data.get("mode", "create")
    state: Dict[str, Any] = initial_state(project["prompt"], project_id=project_id, mode=mode, request=ctx.event.data.get("request", ""), **project["options"])

    store().update_project(project_id, status="running")
    emit("status", {"status": "running", "mode": mode, "durable": True}, key=f"durable-start:{ctx.run_id}", project_id=project_id)

    node = entry_node(state)
    if node == "clarify":
        state = await _clarify(ctx, state)

    try:
        for _ in range(MAX_STEPS):
            if node == "clarify":
                node = next_node(node, state)
                continue
            step_id = f"{node}-{state.get('repair_attempts', 0)}-{len(state.get('log', []))}"

            async def run_step(current: Dict[str, Any] = state, name: str = node) -> Dict[str, Any]:
                return await asyncio.to_thread(_run_node, project_id, name, current)

            update = await ctx.step.run(step_id, run_step)
            state = _merge(state, update)
            if node == "deliver":
                break
            node = next_node(node, state)
    except Exception as error:
        store().update_project(project_id, status="failed")
        emit("error", {"message": str(error)[:500]}, key=f"durable-fail:{ctx.run_id}", project_id=project_id)
        raise

    status = state.get("status", "failed")
    store().update_project(project_id, status=status)
    emit("status", {"status": status}, key=f"durable-end:{ctx.run_id}", project_id=project_id)
    await ctx.step.send_event("announce", inngest.Event(name=EVENT_COMPLETED, data={"project_id": project_id, "status": status}))
    return {"status": status}


async def _clarify(ctx: inngest.Context, state: Dict[str, Any]) -> Dict[str, Any]:
    from gamefactory.pipeline.nodes import ask_questions

    project_id = state["project_id"]

    async def ask() -> List[Dict[str, Any]]:
        return await asyncio.to_thread(ask_questions, state)

    questions = await ctx.step.run("clarify-questions", ask)
    answers = []
    for index, question in enumerate(questions):
        emit("question.asked", question, key=f"q:{ctx.run_id}:{index}", project_id=project_id)
        reply = await ctx.step.wait_for_event(
            f"answer-{index}",
            event=EVENT_ANSWER,
            if_exp="event.data.project_id == async.data.project_id",
            timeout=timedelta(hours=24),
        )
        text = (reply.data or {}).get("answer", "") if reply else ""
        answers.append({"dimension": question["dimension"], "question": question["question"], "answer": text})
    return {**state, "answers": answers} if answers else state


def create_app():
    from gamefactory.api.app import create_app as server_app

    return server_app()


async def request_game(project_id: str, mode: str = "create", request: str = "") -> list:
    return await client.send(inngest.Event(name=EVENT_REQUESTED, data={"project_id": project_id, "mode": mode, "request": request}))


async def send_answer(project_id: str, answer: str) -> list:
    return await client.send(inngest.Event(name=EVENT_ANSWER, data={"project_id": project_id, "answer": answer}))


async def send_cancel(project_id: str) -> list:
    return await client.send(inngest.Event(name=EVENT_CANCELLED, data={"project_id": project_id}))
