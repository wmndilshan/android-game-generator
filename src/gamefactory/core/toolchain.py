import shutil
import subprocess
from pathlib import Path
from typing import List, Optional

from gamefactory.core.config import ANDROID_SDK, EXPORT_TEMPLATES_DIR, GODOT_BIN, JAVA_HOME, TOOLS_DIR


def _first_existing(candidates: List[Optional[Path]]) -> Optional[str]:
    for candidate in candidates:
        if candidate and candidate.is_file():
            return str(candidate)
    return None


def find_godot() -> Optional[str]:
    return _first_existing([GODOT_BIN]) or shutil.which("godot")


def _java_works(java: str) -> bool:
    try:
        return subprocess.run([java, "-version"], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def find_java() -> Optional[str]:
    candidates = [_first_existing([JAVA_HOME / "bin" / "java"]), shutil.which("java")]
    return next((java for java in candidates if java and _java_works(java)), None)


def java_home() -> Path:
    java = find_java()
    return Path(java).resolve().parent.parent if java else JAVA_HOME


def find_adb() -> Optional[str]:
    return (
        _first_existing([ANDROID_SDK / "platform-tools" / "adb", Path.home() / "Android" / "Sdk" / "platform-tools" / "adb"])
        or shutil.which("adb")
    )


def sdk_roots() -> List[Path]:
    return [ANDROID_SDK, Path.home() / "Android" / "Sdk"]


def find_aapt() -> List[str]:
    found = []
    for name in ("aapt2", "aapt"):
        for root in sdk_roots():
            found.extend(str(p) for p in sorted((root / "build-tools").glob(f"*/{name}"), reverse=True))
        system = shutil.which(name)
        if system:
            found.append(system)
    return found


def export_template_dirs() -> List[Path]:
    return [EXPORT_TEMPLATES_DIR, TOOLS_DIR / "godot" / "templates"]
