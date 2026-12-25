import os
import shutil
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
_WORKSPACE = Path(tempfile.mkdtemp(prefix="gamefactory-test-"))
os.environ["GAMEFACTORY_WORKSPACE"] = str(_WORKSPACE)
os.environ["GAMEFACTORY_STATE"] = str(_WORKSPACE)
os.environ["GAMEFACTORY_DB"] = str(_WORKSPACE / "server.sqlite")

# The example project is optional (not shipped in every clone); tests that need
# the workspace project build their own.
_example = REPO_ROOT / "examples" / "zombie-survival"
if _example.is_dir():
    shutil.copytree(
        _example,
        _WORKSPACE / "project",
        ignore=shutil.ignore_patterns("game.json", "assets.json"),
    )


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_WORKSPACE, ignore_errors=True)
