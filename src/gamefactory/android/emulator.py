import shutil
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Optional

from gamefactory.android.device import device_states
from gamefactory.core.config import ANDROID_SDK
from gamefactory.core.toolchain import sdk_roots

SYSTEM_IMAGE = "system-images;android-34;google_apis;x86_64"


def _sdk_tool(*relative: str) -> Optional[Path]:
    for root in [ANDROID_SDK, *sdk_roots()]:
        candidate = root.joinpath(*relative)
        if candidate.is_file():
            return candidate
    return None


def emulator_binary() -> Optional[str]:
    found = _sdk_tool("emulator", "emulator")
    return str(found) if found else shutil.which("emulator")


def list_avds() -> List[str]:
    binary = emulator_binary()
    if not binary:
        return []
    result = subprocess.run([binary, "-list-avds"], capture_output=True, text=True, timeout=30)
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def setup_hint() -> str:
    return (
        "Android emulator is not installed. Install it with:\n"
        f"  sdkmanager 'emulator' '{SYSTEM_IMAGE}'\n"
        f"  avdmanager create avd -n gamefactory -k '{SYSTEM_IMAGE}' -d pixel_6"
    )


def status() -> Dict[str, object]:
    binary = emulator_binary()
    return {"installed": bool(binary), "avds": list_avds() if binary else [], "hint": None if binary else setup_hint()}


def start(avd: str, timeout: int = 180) -> str:
    """Boot an AVD headless and return its adb serial once Android has finished booting."""
    binary = emulator_binary()
    if not binary:
        raise RuntimeError(setup_hint())
    before = set(device_states())
    subprocess.Popen(
        [binary, "-avd", avd, "-no-window", "-no-audio", "-no-snapshot", "-gpu", "swiftshader_indirect"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    deadline = time.time() + timeout
    while time.time() < deadline:
        new = [serial for serial, state in device_states().items() if serial not in before and serial.startswith("emulator-") and state == "device"]
        if new:
            from gamefactory.android.device import AndroidDevice

            device = AndroidDevice(new[0], allow_emulator=True)
            if device.shell("getprop sys.boot_completed").strip() == "1":
                return new[0]
        time.sleep(3)
    raise TimeoutError(f"emulator {avd} did not finish booting in {timeout}s")
