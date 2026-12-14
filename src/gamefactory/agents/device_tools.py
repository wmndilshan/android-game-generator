import time
from pathlib import Path
from typing import List, Optional

from langchain_core.tools import BaseTool, tool

from gamefactory.android.device import AndroidDevice
from gamefactory.config import BUILD_DIR


def make_device_tools(serial: Optional[str] = None) -> List[BaseTool]:
    device = AndroidDevice(serial)

    @tool
    def device_info() -> str:
        """Model, Android version, screen size and the app currently in the foreground."""
        package, activity = device.current_app()
        width, height = device.window_size()
        return f"{device.model}, Android {device.android_version}, {width}x{height}, foreground={package}/{activity}"

    @tool
    def device_screenshot() -> str:
        """Save a screenshot to disk and return its path."""
        return str(device.save_screenshot(BUILD_DIR / "screenshots" / f"shot_{int(time.time() * 1000)}.png"))

    @tool
    def device_ui_elements() -> str:
        """List on-screen UI elements with text and tap coordinates (system UI and native views; game canvases are opaque)."""
        elements = [e for e in device.ui_elements() if e.text or e.content_desc]
        return "\n".join(f"{e.text or e.content_desc!r} at {e.center} clickable={e.clickable}" for e in elements[:60]) or "No labelled elements."

    @tool
    def device_tap(x: int, y: int) -> str:
        """Tap at pixel coordinates."""
        device.tap(x, y)
        return f"tapped ({x}, {y})"

    @tool
    def device_swipe(x1: int, y1: int, x2: int, y2: int, duration_ms: int = 300) -> str:
        """Swipe or drag between two points."""
        device.swipe(x1, y1, x2, y2, duration_ms)
        return "swiped"

    @tool
    def device_key(key: str) -> str:
        """Press a key such as HOME, BACK, ENTER."""
        device.key(key)
        return f"pressed {key}"

    @tool
    def device_launch(package: str) -> str:
        """Launch an installed app by package name."""
        device.launch(package)
        return f"launched {package}"

    @tool
    def device_install(apk_path: str) -> str:
        """Install an APK, replacing any previous version."""
        device.install(Path(apk_path))
        return "installed"

    @tool
    def device_crashes(package: str = "") -> str:
        """Return recent crash/ANR lines from logcat."""
        return "\n".join(device.crashes(package or None)[:20]) or "No crashes in recent logcat."

    @tool
    def device_performance(package: str) -> str:
        """Memory and frame-rendering statistics for a running app."""
        return str(device.performance(package))

    return [device_info, device_screenshot, device_ui_elements, device_tap, device_swipe, device_key, device_launch, device_install, device_crashes, device_performance]
