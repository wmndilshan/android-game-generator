import os
import shutil
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
_WORKSPACE = Path(tempfile.mkdtemp(prefix="gamefactory-test-"))
os.environ["GAMEFACTORY_WORKSPACE"] = str(_WORKSPACE)
os.environ["GAMEFACTORY_STATE"] = str(_WORKSPACE)
os.environ["GAMEFACTORY_DB"] = str(_WORKSPACE / "server.sqlite")

shutil.copytree(
    REPO_ROOT / "examples" / "zombie-survival",
    _WORKSPACE / "project",
    ignore=shutil.ignore_patterns("game.json", "assets.json"),
)


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_WORKSPACE, ignore_errors=True)
