#!/usr/bin/env python3
"""Install the Godot binary, export templates and debug keystore into .tools/."""

import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gamefactory.android.scrcpy import RELEASE_URL, SERVER_JAR  # noqa: E402
from gamefactory.core.config import EXPORT_TEMPLATES_DIR, GODOT_BIN, GODOT_VERSION  # noqa: E402
from gamefactory.core.toolchain import find_java  # noqa: E402
from gamefactory.build.godot import DEBUG_KEYSTORE  # noqa: E402

BASE_URL = f"https://github.com/godotengine/godot/releases/download/{GODOT_VERSION}"


def download(url: str, destination: Path) -> None:
    print(f"Downloading {url}")
    urllib.request.urlretrieve(url, destination)


def install_binary() -> None:
    if GODOT_BIN.exists():
        print(f"Godot already installed at {GODOT_BIN}")
        return
    archive_name = f"Godot_v{GODOT_VERSION}_linux.x86_64"
    GODOT_BIN.parent.mkdir(parents=True, exist_ok=True)
    archive = GODOT_BIN.parent / f"{archive_name}.zip"
    download(f"{BASE_URL}/{archive_name}.zip", archive)
    with zipfile.ZipFile(archive) as bundle:
        bundle.extract(archive_name, GODOT_BIN.parent)
    (GODOT_BIN.parent / archive_name).rename(GODOT_BIN)
    GODOT_BIN.chmod(0o755)
    archive.unlink()


def install_export_templates() -> None:
    if EXPORT_TEMPLATES_DIR.exists() and any(EXPORT_TEMPLATES_DIR.iterdir()):
        print(f"Export templates already installed at {EXPORT_TEMPLATES_DIR}")
        return
    archive = GODOT_BIN.parent / f"Godot_v{GODOT_VERSION}_export_templates.tpz"
    download(f"{BASE_URL}/{archive.name}", archive)
    staging = GODOT_BIN.parent / "templates"
    shutil.rmtree(staging, ignore_errors=True)
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(GODOT_BIN.parent)
    EXPORT_TEMPLATES_DIR.parent.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(EXPORT_TEMPLATES_DIR, ignore_errors=True)
    shutil.move(str(staging), str(EXPORT_TEMPLATES_DIR))
    archive.unlink()


def install_scrcpy_server() -> None:
    if SERVER_JAR.exists():
        return
    SERVER_JAR.parent.mkdir(parents=True, exist_ok=True)
    download(RELEASE_URL, SERVER_JAR)


def create_debug_keystore() -> None:
    if DEBUG_KEYSTORE.exists():
        return
    java = find_java()
    if not java:
        print("Java not found; skipping debug keystore")
        return
    DEBUG_KEYSTORE.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            str(Path(java).with_name("keytool")), "-genkeypair", "-v",
            "-keystore", str(DEBUG_KEYSTORE), "-alias", "androiddebugkey",
            "-storepass", "android", "-keypass", "android",
            "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
            "-dname", "CN=Android Debug,O=Android,C=US",
        ],
        check=True,
        capture_output=True,
    )
    print(f"Debug keystore created at {DEBUG_KEYSTORE}")


if __name__ == "__main__":
    install_binary()
    install_export_templates()
    create_debug_keystore()
    install_scrcpy_server()
    print(subprocess.run([str(GODOT_BIN), "--version"], capture_output=True, text=True).stdout.strip())
