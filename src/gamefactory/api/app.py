import asyncio
import json
import mimetypes
import uuid
from pathlib import Path
from typing import Any, Dict, List

import inngest.fast_api
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from gamefactory.pipeline.llm import provider
from gamefactory.pipeline.tools.research import search_available
from gamefactory.android.device import device_states
from gamefactory.api import runs
from gamefactory.core.events import emit, store
from gamefactory.jobs.durable import client, generate_game, request_game, send_answer, send_cancel

TERMINAL = ("success", "partial", "failed", "cancelled")
ARTIFACT_DIRS = {"dist": "dist", "screenshots": "build/screenshots", "recordings": "build/recordings", "art": "build/art"}
ALLOWED_ORIGINS = [f"http://{host}:{port}" for host in ("localhost", "127.0.0.1") for port in (3000, 3100)]


class ProjectRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    options: Dict[str, Any] = {}
    durable: bool = False


class AnswerRequest(BaseModel):
    answer: str


class MessageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


def _send(coroutine) -> None:
    try:
        asyncio.run(coroutine)
    except Exception as error:
        raise HTTPException(503, f"Inngest is unreachable: {error}") from error


def _require(project_id: str) -> Dict[str, Any]:
    project = store().get_project(project_id)
    if not project:
        raise HTTPException(404, "unknown project")
    return project


def _snapshot(project_id: str) -> Dict[str, Any]:
    project = _require(project_id)
    return {**project, "running": runs.is_running(project_id)}


def create_app() -> FastAPI:
    app = FastAPI(title="Game Factory")
    app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["*"], allow_headers=["*"])

    @app.get("/api/config")
    def config() -> Dict[str, Any]:
        return {"llm": provider(), "search": search_available(), "devices": device_states()}

    @app.get("/api/projects")
    def list_projects() -> List[Dict[str, Any]]:
        return store().list_projects()

    @app.post("/api/projects", status_code=201)
    def create_project(body: ProjectRequest) -> Dict[str, Any]:
        project_id = uuid.uuid4().hex[:12]
        options = {"android": True, **body.options}
        store().create_project(project_id, body.prompt, options, mode="durable" if body.durable else "local")
        emit("project.created", {"prompt": body.prompt, "options": options}, project_id=project_id)
        emit("message", {"role": "user", "text": body.prompt}, project_id=project_id)
        if body.durable:
            _send(request_game(project_id))
        else:
            runs.spawn_worker(project_id)
        return _snapshot(project_id)

    @app.get("/api/projects/{project_id}")
    def get_project(project_id: str) -> Dict[str, Any]:
        return _snapshot(project_id)

    @app.get("/api/projects/{project_id}/events")
    async def stream_events(project_id: str, request: Request, after: int = 0, once: bool = False) -> StreamingResponse:
        _require(project_id)
        last_id = int(request.headers.get("last-event-id") or after)

        async def generate():
            cursor, idle = last_id, 0
            while not await request.is_disconnected():
                events = await asyncio.to_thread(store().events_since, project_id, cursor)
                for event in events:
                    cursor = event["seq"]
                    yield f"id: {cursor}\ndata: {json.dumps(event)}\n\n"
                if once and not events:
                    return
                idle = 0 if events else idle + 1
                if idle and idle % 50 == 0:
                    yield ": keep-alive\n\n"
                await asyncio.sleep(0.3)

        return StreamingResponse(generate(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.post("/api/projects/{project_id}/answers")
    def answer(project_id: str, body: AnswerRequest) -> Dict[str, str]:
        project = _require(project_id)
        emit("question.answered", {"answer": body.answer}, project_id=project_id)
        if project["mode"] == "durable":
            _send(send_answer(project_id, body.answer))
        return {"ok": "true"}

    @app.post("/api/projects/{project_id}/messages", status_code=202)
    def iterate(project_id: str, body: MessageRequest) -> Dict[str, Any]:
        project = _require(project_id)
        if runs.is_running(project_id) or project["status"] == "running":
            raise HTTPException(409, "the agent is still working on this project")
        emit("message", {"role": "user", "text": body.text}, project_id=project_id)
        if project["mode"] == "durable":
            _send(request_game(project_id, mode="iterate", request=body.text))
        else:
            runs.spawn_worker(project_id, mode="iterate", request=body.text, thread_suffix=f"-it{uuid.uuid4().hex[:6]}")
        return _snapshot(project_id)

    @app.post("/api/projects/{project_id}/resume", status_code=202)
    def resume(project_id: str) -> Dict[str, Any]:
        """Continue an interrupted local run from its last LangGraph checkpoint."""
        project = _require(project_id)
        if runs.is_running(project_id):
            raise HTTPException(409, "this project is already running")
        if project["mode"] == "durable":
            raise HTTPException(409, "durable projects resume automatically through Inngest")
        runs.spawn_worker(project_id, resume=True)
        return _snapshot(project_id)

    @app.post("/api/projects/{project_id}/cancel")
    def cancel(project_id: str) -> Dict[str, Any]:
        project = _require(project_id)
        if project["mode"] == "durable":
            _send(send_cancel(project_id))
        stopped = runs.cancel(project_id) or project["mode"] == "durable"
        if stopped:
            store().update_project(project_id, status="cancelled")
            emit("status", {"status": "cancelled"}, project_id=project_id)
        return {"cancelled": stopped}

    @app.get("/api/projects/{project_id}/artifacts/{kind}")
    def list_artifacts(project_id: str, kind: str) -> List[str]:
        directory = _artifact_dir(project_id, kind)
        return sorted(p.name for p in directory.iterdir() if p.is_file()) if directory.exists() else []

    @app.get("/api/projects/{project_id}/artifacts/{kind}/{name}")
    def artifact(project_id: str, kind: str, name: str) -> FileResponse:
        directory = _artifact_dir(project_id, kind)
        path = (directory / name).resolve()
        if directory.resolve() not in path.parents or not path.is_file():
            raise HTTPException(404, "no such artifact")
        return FileResponse(path, media_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream", filename=name if kind == "dist" else None)

    _mount_devices(app)
    inngest.fast_api.serve(app, client, [generate_game])
    return app


def _artifact_dir(project_id: str, kind: str) -> Path:
    _require(project_id)
    if kind not in ARTIFACT_DIRS:
        raise HTTPException(404, "unknown artifact kind")
    return runs.project_dir(project_id) / ARTIFACT_DIRS[kind]


def _mount_devices(app: FastAPI) -> None:
    try:
        from gamefactory.api.devices import router
    except ImportError:
        return
    app.include_router(router)
