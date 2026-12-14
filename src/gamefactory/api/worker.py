import argparse
import sys
import time
import traceback
from typing import Any, Dict, Optional

from gamefactory.pipeline.runner import pending_question, stream_run
from gamefactory.core.events import bind_project, emit, store

ANSWER_TIMEOUT_SECONDS = 24 * 3600


def wait_for_answer(project_id: str, after_seq: int) -> Optional[str]:
    deadline = time.time() + ANSWER_TIMEOUT_SECONDS
    while time.time() < deadline:
        for event in store().events_since(project_id, after_seq):
            after_seq = event["seq"]
            if event["type"] == "question.answered":
                return event["payload"]["answer"]
        time.sleep(1)
    return None


def run(project_id: str, mode: str, request: str, thread_suffix: str, resume_run: bool = False) -> str:
    db = store()
    project = db.get_project(project_id)
    if project is None:
        raise SystemExit(f"unknown project {project_id}")
    options: Dict[str, Any] = project["options"]
    thread = project_id + thread_suffix
    db.update_project(project_id, status="running")
    emit("status", {"status": "running", "mode": mode}, project_id=project_id)
    bind_project(project_id)

    resume = None
    prompt: Optional[str] = None if resume_run else project["prompt"]
    final: Dict[str, Any] = {}
    while True:
        for chunk in stream_run(prompt, thread, resume=resume, project_id=project_id, mode=mode, request=request, **options):
            for node, update in chunk.items():
                if node != "__interrupt__" and update and "report" in update:
                    final = update["report"]
        question = pending_question(thread)
        if not question:
            break
        asked = emit("question.asked", question, project_id=project_id)
        resume = wait_for_answer(project_id, (asked or {}).get("seq", 0))
        if resume is None:
            return "failed"
        prompt = None
    return final.get("status", "failed")


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("project_id")
    parser.add_argument("--mode", default="create")
    parser.add_argument("--request", default="")
    parser.add_argument("--thread-suffix", default="")
    parser.add_argument("--resume", action="store_true", help="Continue from the last checkpoint")
    args = parser.parse_args(argv)
    try:
        status = run(args.project_id, args.mode, args.request, args.thread_suffix, args.resume)
    except Exception as error:
        traceback.print_exc()
        emit("error", {"message": f"{type(error).__name__}: {error}"[:500]}, project_id=args.project_id)
        status = "failed"
    store().update_project(args.project_id, status=status)
    emit("status", {"status": status}, project_id=args.project_id)
    return 0 if status == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
