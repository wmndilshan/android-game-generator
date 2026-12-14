import os
import signal
import subprocess
import sys
from pathlib import Path
from typing import Dict, Optional

from gamefactory.core.config import PROJECTS_ROOT, SERVER_DB, STATE_ROOT

_processes: Dict[str, subprocess.Popen] = {}


def project_dir(project_id: str) -> Path:
    return PROJECTS_ROOT / project_id


def worker_env(project_id: str) -> Dict[str, str]:
    env = os.environ.copy()
    env.update(GAMEFACTORY_WORKSPACE=str(project_dir(project_id)), GAMEFACTORY_STATE=str(STATE_ROOT), GAMEFACTORY_DB=str(SERVER_DB))
    return env


def spawn_worker(project_id: str, mode: str = "create", request: str = "", thread_suffix: str = "", resume: bool = False) -> int:
    """Run one project in its own process and workspace so projects never share files or Godot state."""
    workdir = project_dir(project_id)
    workdir.mkdir(parents=True, exist_ok=True)
    log = (workdir / "worker.log").open("ab")
    command = [sys.executable, "-m", "gamefactory.api.worker", project_id, "--mode", mode, f"--thread-suffix={thread_suffix}"]
    if request:
        command += [f"--request={request}"]
    if resume:
        command.append("--resume")
    process = subprocess.Popen(command, env=worker_env(project_id), stdout=log, stderr=log, start_new_session=True)
    _processes[project_id] = process
    (workdir / "worker.pid").write_text(str(process.pid))
    return process.pid


def is_running(project_id: str) -> bool:
    process = _processes.get(project_id)
    if process is not None:
        return process.poll() is None
    pid_file = project_dir(project_id) / "worker.pid"
    if not pid_file.exists():
        return False
    try:
        os.kill(int(pid_file.read_text()), 0)
        return True
    except (OSError, ValueError):
        return False


def cancel(project_id: str) -> bool:
    process: Optional[subprocess.Popen] = _processes.get(project_id)
    pid = process.pid if process else None
    if pid is None:
        pid_file = project_dir(project_id) / "worker.pid"
        pid = int(pid_file.read_text()) if pid_file.exists() else None
    if pid is None:
        return False
    try:
        os.killpg(os.getpgid(pid), signal.SIGTERM)
        return True
    except (OSError, ProcessLookupError):
        return False
