from pathlib import Path

from gamefactory.core.config import BUILD_DIR, PROJECT_PATH
from gamefactory.build.godot import find_godot, run_godot

_PRESET = """[preset.{index}]

name="{name}"
platform="Android"
runnable=true
dedicated_server=false
custom_features=""
export_filter="all_resources"
include_filter=""
exclude_filter=""
export_path="res://../build/{subdir}/{filename}"
encryption_include_filters=""
encryption_exclude_filters=""
encrypt_pck=false
encrypt_directory=false

[preset.{index}.options]

gradle_build/use_gradle_build={gradle}
gradle_build/export_format={export_format}
architectures/armeabi-v7a={v7}
architectures/arm64-v8a={v8}
architectures/x86_64={x64}
version/code=1
version/name="1.0"
package/unique_name="{package}"
package/name="{app_name}"
screen/orientation={orient}
permissions/internet=false
permissions/vibrate=true
"""

DEFAULT_PACKAGE = "com.example.game"


DEFAULT_ABIS = ("arm64-v8a", "armeabi-v7a")


def create_android_export_presets(project_path: str, package: str = DEFAULT_PACKAGE, app_name: str = "Game", abis: tuple = DEFAULT_ABIS, orientation: str = "landscape") -> str:
    presets = [
        dict(index=0, name="Android", subdir="debug", filename="game_debug.apk", gradle="false", export_format=0),
        dict(index=1, name="Android AAB", subdir="release", filename="game_release.aab", gradle="true", export_format=1),
    ]
    path = Path(project_path) / "export_presets.cfg"
    path.write_text("\n".join(_PRESET.format(package=package, app_name=app_name, v7=str("armeabi-v7a" in abis).lower(), v8=str("arm64-v8a" in abis).lower(), orient=1 if orientation == "portrait" else 0, x64=str("x86_64" in abis).lower(), **p) for p in presets))
    return str(path)


def godot_build_debug(project_path: str = str(PROJECT_PATH)) -> dict:
    if not find_godot():
        return {"success": False, "error": "Godot not installed", "type": "CRITICAL"}
    if not (Path(project_path) / "project.godot").exists():
        return {"success": False, "error": "project.godot missing", "type": "CRITICAL"}

    try:
        result = run_godot(["--headless", "--path", project_path, "--editor", "--quit"], timeout=300)
    except Exception as e:
        return {"success": False, "error": str(e), "type": "CRITICAL"}

    output = result.stdout + result.stderr
    failed = "SCRIPT ERROR" in output or "Failed to" in output
    response = {"success": not failed, "output": output[:4000], "returncode": result.returncode}
    if failed:
        response["type"] = "HIGH"
    return response


def _export(project_path: str, mode: str, preset: str, output: Path, key: str, timeout: int = 600) -> dict:
    if not find_godot():
        return {"success": False, "error": "Godot not installed"}
    if not (Path(project_path) / "export_presets.cfg").exists():
        create_android_export_presets(project_path)

    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        result = run_godot(["--headless", "--path", project_path, mode, preset, str(output)], timeout=timeout)
    except Exception as e:
        return {"success": False, "error": str(e)}

    return {
        "success": output.exists(),
        "output": (result.stdout + result.stderr)[:5000],
        key: str(output) if output.exists() else None,
        "returncode": result.returncode,
    }


def godot_export_android_debug(project_path: str = str(PROJECT_PATH)) -> dict:
    return _export(project_path, "--export-debug", "Android", BUILD_DIR / "debug" / "game_debug.apk", "apk_path")


def godot_export_android_release(project_path: str = str(PROJECT_PATH)) -> dict:
    return _export(project_path, "--export-release", "Android", BUILD_DIR / "release" / "game_release.apk", "apk_path")


def godot_export_android_aab(project_path: str = str(PROJECT_PATH)) -> dict:
    return _export(project_path, "--export-release", "Android AAB", BUILD_DIR / "release" / "game_release.aab", "aab_path")
