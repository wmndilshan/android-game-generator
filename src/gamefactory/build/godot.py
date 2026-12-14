import os
import subprocess
from pathlib import Path

from gamefactory.core.config import ANDROID_SDK, PROJECT_PATH, TOOLS_DIR, WORKSPACE
from gamefactory.core.toolchain import find_godot, java_home

CONFIG_HOME = WORKSPACE / ".config"
DEBUG_KEYSTORE = TOOLS_DIR / "keystores" / "debug.keystore"

_EDITOR_SETTINGS = """[gd_resource type="EditorSettings" format=3]

[resource]
export/android/debug_keystore = "{keystore}"
export/android/debug_keystore_user = "androiddebugkey"
export/android/debug_keystore_pass = "android"
export/android/java_sdk_path = "{java}"
export/android/android_sdk_path = "{sdk}"
"""


def godot_env() -> dict:
    settings_dir = CONFIG_HOME / "godot"
    settings_dir.mkdir(parents=True, exist_ok=True)
    (settings_dir / "editor_settings-4.4.tres").write_text(
        _EDITOR_SETTINGS.format(keystore=DEBUG_KEYSTORE, java=java_home(), sdk=ANDROID_SDK)
    )
    env = os.environ.copy()
    env.update(
        XDG_CONFIG_HOME=str(CONFIG_HOME),
        JAVA_HOME=str(java_home()),
        ANDROID_HOME=str(ANDROID_SDK),
        ANDROID_SDK_ROOT=str(ANDROID_SDK),
    )
    return env


def run_godot(args: list, timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(
        [find_godot(), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        env=godot_env(),
    )


def godot_get_version() -> str:
    if not find_godot():
        return "Godot not installed"
    try:
        result = run_godot(["--version"], timeout=10)
        return (result.stdout + result.stderr).strip()
    except Exception as e:
        return f"Error getting version: {e}"


def godot_validate_project(project_path: str = str(PROJECT_PATH)) -> dict:
    report = {"valid": False, "errors": [], "warnings": []}

    if not (Path(project_path) / "project.godot").exists():
        report["errors"].append("project.godot not found")
        return report
    if not find_godot():
        report["errors"].append("Godot binary not found")
        return report

    try:
        result = run_godot(["--headless", "--path", project_path, "--quit"], timeout=30)
    except Exception as e:
        report["errors"].append(str(e))
        return report

    output = result.stdout + result.stderr
    report["output"] = output[:3000]
    if result.returncode == 0 and "SCRIPT ERROR" not in output and "Parse Error" not in output:
        report["valid"] = True
    else:
        report["errors"].append(output[:2000])
    return report


def godot_headless_check(project_path: str = str(PROJECT_PATH)) -> dict:
    return godot_validate_project(project_path)


def godot_import_assets(project_path: str = str(PROJECT_PATH)) -> dict:
    return _run(["--headless", "--path", project_path, "--import"], timeout=300)


def godot_run_project(project_path: str = str(PROJECT_PATH), timeout: int = 10) -> dict:
    return _run(["--headless", "--path", project_path, "--quit-after", "2"], timeout=timeout)


def godot_run_scene(scene: str, project_path: str = str(PROJECT_PATH)) -> dict:
    return _run(["--headless", "--path", project_path, scene, "--quit-after", "2"], timeout=15)


def _run(args: list, timeout: int) -> dict:
    if not find_godot():
        return {"success": False, "message": "Godot not installed"}
    try:
        result = run_godot(args, timeout=timeout)
    except Exception as e:
        return {"success": False, "message": str(e)}
    return {
        "success": result.returncode == 0,
        "output": result.stdout + result.stderr,
        "returncode": result.returncode,
    }


RUNTIME_ERROR_MARKERS = ("SCRIPT ERROR", "Parse Error", "Failed to load script")


def godot_smoke_test(project_path: str = str(PROJECT_PATH), frames: int = 240, timeout: int = 90) -> dict:
    """Run the game headless for a few seconds so errors that only appear at runtime (null access, bad calls) are caught."""
    report = {"valid": False, "errors": [], "output": ""}
    if not find_godot():
        report["errors"].append("Godot binary not found")
        return report
    try:
        result = run_godot(["--headless", "--path", project_path, "--quit-after", str(frames)], timeout=timeout)
    except Exception as error:
        report["errors"].append(str(error))
        return report
    output = result.stdout + result.stderr
    report["output"] = output[-3000:]
    problems = [line.strip() for line in output.splitlines() if any(marker in line for marker in RUNTIME_ERROR_MARKERS)]
    report["valid"] = not problems
    report["errors"] = problems[:12]
    return report
