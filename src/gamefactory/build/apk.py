import os
import re
import subprocess
from pathlib import Path
from typing import Dict, Optional

from gamefactory.android.apk_verification import APKVerifier
from gamefactory.core.config import PROJECT_PATH, TOOLS_DIR
from gamefactory.core.toolchain import find_aapt, find_java
from gamefactory.build import build

RELEASE_KEYSTORE = TOOLS_DIR / "keystores" / "release.keystore"
RELEASE_ALIAS = "gamefactory"
RELEASE_PASSWORD_ENV = "GAMEFACTORY_RELEASE_KEYSTORE_PASSWORD"


def package_id(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "", title.lower()) or "game"
    if slug[0].isdigit():
        slug = "g" + slug
    return f"com.gamefactory.{slug}"


def ensure_release_keystore() -> Dict[str, str]:
    password = os.environ.get(RELEASE_PASSWORD_ENV, "gamefactory-dev")
    if not RELEASE_KEYSTORE.exists():
        java = find_java()
        if not java:
            raise RuntimeError("Java is required to create a release keystore")
        RELEASE_KEYSTORE.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                str(Path(java).with_name("keytool")), "-genkeypair", "-keystore", str(RELEASE_KEYSTORE),
                "-alias", RELEASE_ALIAS, "-storepass", password, "-keypass", password,
                "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
                "-dname", "CN=Game Factory,O=Game Factory,C=US",
            ],
            check=True,
            capture_output=True,
        )
    return {
        "GODOT_ANDROID_KEYSTORE_RELEASE_PATH": str(RELEASE_KEYSTORE),
        "GODOT_ANDROID_KEYSTORE_RELEASE_USER": RELEASE_ALIAS,
        "GODOT_ANDROID_KEYSTORE_RELEASE_PASSWORD": password,
    }


def apk_info(apk_path: str) -> Dict[str, Optional[str]]:
    for aapt in find_aapt():
        result = subprocess.run([aapt, "dump", "badging", apk_path], capture_output=True, text=True, timeout=30)
        if result.returncode == 0:
            text = result.stdout
            return {
                "package": _first(r"package: name='([^']+)'", text),
                "version_code": _first(r"versionCode='([^']+)'", text),
                "version_name": _first(r"versionName='([^']+)'", text),
                "min_sdk": _first(r"sdkVersion:'([^']+)'", text),
                "label": _first(r"application-label:'([^']+)'", text),
                "launchable_activity": _first(r"launchable-activity: name='([^']+)'", text),
            }
    return {}


def _first(pattern: str, text: str) -> Optional[str]:
    match = re.search(pattern, text)
    return match.group(1) if match else None


def build_apk(variant: str = "debug", title: str = "Game", project_path: str = str(PROJECT_PATH), abis: tuple = build.DEFAULT_ABIS, orientation: str = "landscape") -> dict:
    """Export a signed APK (debug or release) and verify it."""
    if variant not in ("debug", "release"):
        return {"success": False, "error": f"unknown variant {variant!r}"}

    build.create_android_export_presets(project_path, package=package_id(title), app_name=title, abis=abis, orientation=orientation)
    if variant == "release":
        os.environ.update(ensure_release_keystore())
        result = build.godot_export_android_release(project_path)
    else:
        result = build.godot_export_android_debug(project_path)

    path = result.get("apk_path")
    if not result.get("success") or not path:
        return {"success": False, "variant": variant, "error": result.get("error") or "export failed", "output": result.get("output", "")[-1500:]}

    verification = APKVerifier().verify_all(path)
    return {
        "success": verification.get("overall_status", verification.get("status")) != "FAIL",
        "variant": variant,
        "apk_path": path,
        "size_mb": round(Path(path).stat().st_size / 1_048_576, 1),
        "info": apk_info(path),
        "verification": verification,
    }
