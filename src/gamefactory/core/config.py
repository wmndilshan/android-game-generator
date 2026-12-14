import os
from pathlib import Path

# core/config.py -> gamefactory/ -> src/ -> repo root
ROOT = Path(__file__).resolve().parents[3]


def _load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


_load_dotenv(ROOT / ".env")

STATE_ROOT = Path(os.environ.get("GAMEFACTORY_STATE", ROOT / "workspace")).resolve()
PROJECTS_ROOT = STATE_ROOT / "projects"
SERVER_DB = Path(os.environ.get("GAMEFACTORY_DB", STATE_ROOT / "server.sqlite")).resolve()

WORKSPACE = Path(os.environ.get("GAMEFACTORY_WORKSPACE", STATE_ROOT)).resolve()
PROJECT_PATH = WORKSPACE / "project"
BUILD_DIR = WORKSPACE / "build"
GAME_DIR = WORKSPACE / ".game"
AGENT_DIR = WORKSPACE / ".agent"
IR_PATH = GAME_DIR / "ir" / "game.json"

TOOLS_DIR = Path(os.environ.get("GAMEFACTORY_TOOLS", ROOT / ".tools")).resolve()
GODOT_VERSION = "4.4.1-stable"
GODOT_BIN = Path(os.environ.get("GODOT_BIN", TOOLS_DIR / "godot" / "godot"))
JAVA_HOME = Path(os.environ.get("JAVA_HOME", TOOLS_DIR / "jdk17"))
ANDROID_SDK = Path(os.environ.get("ANDROID_SDK_ROOT", TOOLS_DIR / "android-sdk"))
EXPORT_TEMPLATES_DIR = (
    Path.home() / ".local" / "share" / "godot" / "export_templates" / GODOT_VERSION.replace("-", ".")
)

WORKSPACE.mkdir(parents=True, exist_ok=True)
STATE_ROOT.mkdir(parents=True, exist_ok=True)
