"""
ANDROID Tool Registry - adb wrappers
"""
import subprocess
from pathlib import Path

from gamefactory.core.config import WORKSPACE
from gamefactory.core.toolchain import find_adb


def _adb_bin():
    return find_adb() or "adb"

def adb_devices() -> dict:
    try:
        result = subprocess.run([_adb_bin(), "devices"], capture_output=True, text=True, timeout=10)
        return {"success": True, "output": result.stdout, "devices": result.stdout}
    except Exception as e:
        return {"success": False, "error": str(e), "devices": []}

def adb_install(apk_path: str) -> dict:
    try:
        result = subprocess.run([_adb_bin(), "install", "-r", apk_path], capture_output=True, text=True, timeout=60)
        return {"success": result.returncode == 0, "output": result.stdout + result.stderr}
    except Exception as e:
        return {"success": False, "error": str(e)}

def adb_uninstall(package: str) -> dict:
    try:
        result = subprocess.run([_adb_bin(), "uninstall", package], capture_output=True, text=True, timeout=30)
        return {"success": result.returncode == 0, "output": result.stdout + result.stderr}
    except Exception as e:
        return {"success": False, "error": str(e)}

def adb_launch(package: str, activity: str = None) -> dict:
    try:
        launch = f"{package}/{activity}" if activity else package
        cmd = [_adb_bin(), "shell", "am", "start", "-n", launch] if activity else [_adb_bin(), "shell", "monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1"]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        return {"success": result.returncode == 0, "output": result.stdout + result.stderr}
    except Exception as e:
        return {"success": False, "error": str(e)}

def adb_logcat(filter_str: str = "*:V", lines: int = 100) -> dict:
    try:
        result = subprocess.run([_adb_bin(), "logcat", "-d", "-t", str(lines)], capture_output=True, text=True, timeout=10)
        output = result.stdout
        if filter_str != "*:V":
            output = "\n".join([l for l in output.splitlines() if filter_str in l])
        return {"success": True, "output": output[:10000]}
    except Exception as e:
        return {"success": False, "error": str(e)}

def adb_screenshot(output_path: str = f"{WORKSPACE}/build/screenshots/screenshot.png") -> dict:
    try:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        tmp_device = "/sdcard/screenshot.png"
        subprocess.run([_adb_bin(), "shell", "screencap", "-p", tmp_device], capture_output=True, timeout=10)
        result = subprocess.run([_adb_bin(), "pull", tmp_device, output_path], capture_output=True, text=True, timeout=15)
        return {"success": Path(output_path).exists(), "path": output_path, "output": result.stdout + result.stderr}
    except Exception as e:
        return {"success": False, "error": str(e)}

def adb_shell(command: str) -> dict:
    try:
        result = subprocess.run([_adb_bin(), "shell", command], capture_output=True, text=True, timeout=15)
        return {"success": result.returncode == 0, "output": result.stdout + result.stderr}
    except Exception as e:
        return {"success": False, "error": str(e)}
