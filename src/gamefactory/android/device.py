import base64
import io
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

from gamefactory.core.toolchain import find_adb

CRASH_MARKERS = ("FATAL EXCEPTION", "Fatal signal", "ANR in", "SCRIPT ERROR", "has died")


class DeviceError(RuntimeError):
    pass


@dataclass
class UIElement:
    text: str
    resource_id: str
    content_desc: str
    class_name: str
    clickable: bool
    bounds: Tuple[int, int, int, int]

    @property
    def center(self) -> Tuple[int, int]:
        left, top, right, bottom = self.bounds
        return (left + right) // 2, (top + bottom) // 2


@dataclass
class DeviceState:
    package: str
    activity: str
    width: int
    height: int
    png: bytes = field(repr=False, default=b"")


class AndroidDevice:
    """A physical Android device driven through adb (action space modelled on mobile-use)."""

    def __init__(self, serial: Optional[str] = None, allow_emulator: bool = True):
        self.adb = find_adb()
        if not self.adb:
            raise DeviceError("adb binary not found")
        self.serial = serial or self._single_device(allow_emulator)
        if self.serial.startswith("emulator-") and not allow_emulator:
            raise DeviceError(f"{self.serial} is an emulator; a physical device is required")
        self._size: Optional[Tuple[int, int]] = None

    def _single_device(self, allow_emulator: bool) -> str:
        states = wait_for_devices()
        if not allow_emulator:
            states = {serial: state for serial, state in states.items() if not serial.startswith("emulator-")}
        devices = [serial for serial, state in states.items() if state == "device"]
        physical = [serial for serial in devices if not serial.startswith("emulator-")]
        devices = physical or devices
        if not devices:
            blocked = {serial: state for serial, state in states.items() if state != "device"}
            if blocked:
                raise DeviceError(f"device not ready {blocked}: unlock the phone and accept the USB debugging prompt, then retry")
            raise DeviceError("no device or emulator connected (check the cable and `adb devices`)")
        if len(devices) > 1:
            raise DeviceError(f"multiple devices connected {devices}; pass an explicit serial")
        return devices[0]

    def _run(self, *args: str, timeout: int = 30, binary: bool = False) -> subprocess.CompletedProcess:
        return subprocess.run([self.adb, "-s", self.serial, *args], capture_output=True, text=not binary, timeout=timeout)

    def shell(self, command: str, timeout: int = 30) -> str:
        result = self._run("shell", command, timeout=timeout)
        return (result.stdout or "") + (result.stderr or "")

    @property
    def model(self) -> str:
        return self.shell("getprop ro.product.model").strip()

    @property
    def android_version(self) -> str:
        return self.shell("getprop ro.build.version.release").strip()

    def abis(self) -> List[str]:
        return [abi for abi in self.shell("getprop ro.product.cpu.abilist").strip().split(",") if abi]

    def memory_mb(self) -> Optional[int]:
        match = re.search(r"MemTotal:\s+(\d+)", self.shell("head -1 /proc/meminfo"))
        return int(match.group(1)) // 1024 if match else None

    def supports_vulkan(self) -> bool:
        return "android.hardware.vulkan.version" in self.shell("pm list features")

    def window_size(self) -> Tuple[int, int]:
        if self._size is None:
            match = re.search(r"(\d+)x(\d+)", self.shell("wm size").splitlines()[-1])
            if not match:
                raise DeviceError("could not read screen size")
            self._size = (int(match.group(1)), int(match.group(2)))
        return self._size

    def wake(self) -> None:
        self.shell("input keyevent KEYCODE_WAKEUP")
        self.shell("wm dismiss-keyguard")

    def screenshot(self) -> bytes:
        result = self._run("exec-out", "screencap", "-p", binary=True, timeout=30)
        if result.returncode != 0 or not result.stdout.startswith(b"\x89PNG"):
            raise DeviceError("screenshot failed (is the screen on and unlocked?)")
        return result.stdout

    def save_screenshot(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(self.screenshot())
        return path

    def screenshot_scaled(self, max_side: int = 1024) -> Tuple[bytes, float]:
        """A JPEG downscaled for model input, and the factor to multiply its coordinates by to get device pixels."""
        from PIL import Image

        image = Image.open(io.BytesIO(self.screenshot())).convert("RGB")
        full = max(image.size)
        image.thumbnail((max_side, max_side))
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=80)
        return buffer.getvalue(), full / max(image.size)

    def screenshot_b64(self, max_side: int = 1024) -> str:
        return base64.b64encode(self.screenshot_scaled(max_side)[0]).decode()

    def current_app(self) -> Tuple[str, str]:
        focus = self.shell("dumpsys window | grep -E 'mCurrentFocus|mFocusedApp'")
        match = re.search(r"([\w.]+)/([\w.$]+)", focus)
        return (match.group(1), match.group(2)) if match else ("", "")

    def state(self, with_screenshot: bool = True) -> DeviceState:
        package, activity = self.current_app()
        width, height = self.window_size()
        return DeviceState(package, activity, width, height, self.screenshot() if with_screenshot else b"")

    def ui_elements(self) -> List[UIElement]:
        xml_text = self.shell("uiautomator dump /data/local/tmp/gf_ui.xml >/dev/null && cat /data/local/tmp/gf_ui.xml", timeout=40)
        start = xml_text.find("<?xml")
        if start < 0:
            return []
        elements = []
        for node in ET.fromstring(xml_text[start : xml_text.rfind("</hierarchy>") + len("</hierarchy>")]).iter("node"):
            bounds = tuple(int(v) for v in re.findall(r"\d+", node.get("bounds", "")))
            if len(bounds) != 4:
                continue
            elements.append(
                UIElement(
                    node.get("text", ""),
                    node.get("resource-id", ""),
                    node.get("content-desc", ""),
                    node.get("class", ""),
                    node.get("clickable") == "true",
                    bounds,
                )
            )
        return elements

    def tap(self, x: int, y: int) -> None:
        self.shell(f"input tap {int(x)} {int(y)}")

    def long_press(self, x: int, y: int, duration_ms: int = 1500) -> None:
        self.swipe(x, y, x, y, duration_ms)

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 300) -> None:
        self.shell(f"input swipe {int(x1)} {int(y1)} {int(x2)} {int(y2)} {int(duration_ms)}")

    def type_text(self, text: str) -> None:
        escaped = text.replace("\\", "\\\\").replace(" ", "%s").replace("'", "\\'").replace('"', '\\"').replace("&", "\\&")
        self.shell(f"input text '{escaped}'")

    def key(self, keycode: str) -> None:
        self.shell(f"input keyevent {keycode if keycode.startswith('KEYCODE_') or keycode.isdigit() else 'KEYCODE_' + keycode.upper()}")

    def home(self) -> None:
        self.key("HOME")

    def back(self) -> None:
        self.key("BACK")

    def install(self, apk: Path, grant_permissions: bool = True) -> None:
        flags = ["-r", "-t"] + (["-g"] if grant_permissions else [])
        result = self._run("install", *flags, str(apk), timeout=240)
        output = (result.stdout or "") + (result.stderr or "")
        if result.returncode != 0 or "Success" not in output:
            raise DeviceError(f"install failed: {output.strip()[-400:]}")

    def uninstall(self, package: str) -> None:
        self._run("uninstall", package, timeout=60)

    def is_installed(self, package: str) -> bool:
        return f"package:{package}" in self.shell(f"pm list packages {package}").split()

    def launch(self, package: str) -> None:
        """Start the app. Heavy games make `monkey` and `am start -W` block while the activity loads, so a timeout is checked against the process list instead of failing."""
        for command in (f"am start -n {package}/com.godot.game.GodotApp", f"monkey -p {package} -c android.intent.category.LAUNCHER 1"):
            try:
                output = self.shell(command, timeout=60)
            except subprocess.TimeoutExpired:
                if self.is_running(package):
                    return
                continue
            if "No activities found" in output or "Error type" in output:
                continue
            return
        if not self.is_running(package):
            raise DeviceError(f"{package} did not start (no launchable activity or the launch timed out)")

    def stop(self, package: str) -> None:
        self.shell(f"am force-stop {package}")

    def is_running(self, package: str) -> bool:
        try:
            return bool(self.shell(f"pidof {package}").strip())
        except subprocess.TimeoutExpired:
            return False

    def clear_logcat(self) -> None:
        self._run("logcat", "-c")

    def logcat(self, lines: int = 300, tags: Optional[List[str]] = None) -> str:
        filters = [f"{tag}:V" for tag in tags] + ["*:S"] if tags else []
        return self._run("logcat", "-d", "-t", str(lines), *filters, timeout=30).stdout or ""

    def crashes(self, package: Optional[str] = None, lines: int = 1000) -> List[str]:
        log = self.logcat(lines)
        found = [line for line in log.splitlines() if any(marker in line for marker in CRASH_MARKERS)]
        return [line for line in found if not package or package in line or "godot" in line.lower()]

    def performance(self, package: str) -> Dict[str, float]:
        metrics: Dict[str, float] = {}
        meminfo = self.shell(f"dumpsys meminfo {package}")
        match = re.search(r"TOTAL PSS:\s+(\d+)", meminfo) or re.search(r"TOTAL\s+(\d+)", meminfo)
        if match:
            metrics["memory_pss_mb"] = round(int(match.group(1)) / 1024, 1)
        gfx = self.shell(f"dumpsys gfxinfo {package}")
        frames = re.search(r"Total frames rendered:\s+(\d+)", gfx)
        janky = re.search(r"Janky frames:\s+(\d+)\s+\(([\d.]+)%\)", gfx)
        if frames:
            metrics["frames_rendered"] = int(frames.group(1))
        if janky:
            metrics["janky_percent"] = float(janky.group(2))
        return metrics

    def wait(self, seconds: float) -> None:
        time.sleep(seconds)

    REMOTE_RECORDING = "/sdcard/gamefactory_recording.mp4"

    def has_screenrecord(self) -> bool:
        return "screenrecord" in self.shell("ls /system/bin/screenrecord 2>/dev/null; command -v screenrecord")

    def start_recording(self, max_seconds: int = 170, bit_rate: int = 4_000_000) -> "Recorder":
        """Begin recording: on-device screenrecord (mp4) when present, otherwise a sampled-screenshot animation (webp)."""
        if not self.has_screenrecord():
            return FrameRecorder(self)
        process = subprocess.Popen(
            [self.adb, "-s", self.serial, "shell", f"screenrecord --bit-rate {bit_rate} --time-limit {max_seconds} {self.REMOTE_RECORDING}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return ScreenrecordRecorder(self, process)

    def stop_recording(self, recorder: "Recorder", destination: Path) -> Path:
        return recorder.stop(destination)

    def record(self, seconds: int, destination: Path) -> Path:
        recorder = self.start_recording(max_seconds=max(seconds + 5, 10))
        time.sleep(seconds)
        return self.stop_recording(recorder, destination)

    def describe(self) -> Dict[str, object]:
        width, height = self.window_size()
        from gamefactory.android.screenbridge import is_wireless_serial

        return {
            "serial": self.serial,
            "model": self.model,
            "android": self.android_version,
            "width": width,
            "height": height,
            "emulator": self.serial.startswith("emulator-"),
            "transport": "wifi" if is_wireless_serial(self.serial) else "usb",
        }


def device_states() -> Dict[str, str]:
    adb = find_adb()
    if not adb:
        return {}
    output = subprocess.run([adb, "devices"], capture_output=True, text=True, timeout=30).stdout
    return dict(line.split("\t", 1) for line in output.splitlines()[1:] if "\t" in line)


def wait_for_devices(timeout: float = 20.0) -> Dict[str, str]:
    """Poll while a device is still authorizing or offline, so a fresh adb server has time to handshake."""
    deadline = time.time() + timeout
    states = device_states()
    while states and "device" not in states.values() and time.time() < deadline:
        time.sleep(2)
        states = device_states()
    return states


def list_devices() -> List[str]:
    return [serial for serial, state in device_states().items() if state == "device"]


class ScreenrecordRecorder:
    def __init__(self, device: AndroidDevice, process: subprocess.Popen):
        self.device, self.process = device, process

    def stop(self, destination: Path) -> Path:
        destination = destination.with_suffix(".mp4")
        self.device.shell("pkill -2 screenrecord")
        try:
            self.process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.process.kill()
        time.sleep(1.0)
        destination.parent.mkdir(parents=True, exist_ok=True)
        result = self.device._run("pull", AndroidDevice.REMOTE_RECORDING, str(destination), timeout=120)
        self.device.shell(f"rm -f {AndroidDevice.REMOTE_RECORDING}")
        if result.returncode != 0 or not destination.exists() or destination.stat().st_size == 0:
            raise DeviceError("could not retrieve the screen recording")
        return destination


class FrameRecorder:
    """Fallback for phones without screenrecord: samples screenshots into an animated WebP."""

    def __init__(self, device: AndroidDevice, interval: float = 0.8, width: int = 480, max_frames: int = 150):
        import threading

        self.device, self.interval, self.width, self.max_frames = device, interval, width, max_frames
        self.frames: List[bytes] = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.is_set() and len(self.frames) < self.max_frames:
            started = time.time()
            try:
                self.frames.append(self.device.screenshot())
            except DeviceError:
                pass
            self._stop.wait(max(0.0, self.interval - (time.time() - started)))

    def stop(self, destination: Path) -> Path:
        from PIL import Image

        self._stop.set()
        self._thread.join(timeout=10)
        if not self.frames:
            raise DeviceError("no frames were captured")
        images = []
        for png in self.frames:
            image = Image.open(io.BytesIO(png)).convert("RGB")
            image.thumbnail((self.width, self.width * 3))
            images.append(image)
        destination = destination.with_suffix(".webp")
        destination.parent.mkdir(parents=True, exist_ok=True)
        images[0].save(destination, save_all=True, append_images=images[1:], duration=int(self.interval * 1000), loop=0, quality=70)
        return destination


Recorder = Union[ScreenrecordRecorder, FrameRecorder]
