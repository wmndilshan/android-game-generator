import io
import time
from typing import Any, Dict, List

from PIL import Image, ImageChops, ImageStat

from gamefactory.android.actions import Action, execute
from gamefactory.android.device import AndroidDevice
from gamefactory.core.config import BUILD_DIR


def _image(png: bytes) -> Image.Image:
    return Image.open(io.BytesIO(png)).convert("RGB")


def is_blank(png: bytes, threshold: float = 4.0) -> bool:
    """A frame with almost no variance is a black, white or frozen-colour screen."""
    return max(ImageStat.Stat(_image(png).convert("L")).stddev) < threshold


def frame_change(before: bytes, after: bytes) -> float:
    diff = ImageChops.difference(_image(before).resize((180, 400)), _image(after).resize((180, 400))).convert("L")
    return sum(diff.histogram()[i] * i for i in range(256)) / (180 * 400 * 255)


MIN_FRAME_CHANGE = 0.008
MAX_JANKY_PERCENT = 55.0
MIN_FRAMES_RENDERED = 30


def _perf_issues(performance: Dict[str, Any]) -> List[str]:
    issues: List[str] = []
    jank = performance.get("janky_percent")
    frames = performance.get("frames_rendered")
    if isinstance(jank, (int, float)) and jank > MAX_JANKY_PERCENT:
        issues.append(f"janky frames {jank:.0f}% (limit {MAX_JANKY_PERCENT:.0f}%)")
    if isinstance(frames, (int, float)) and frames < MIN_FRAMES_RENDERED:
        issues.append(f"only {int(frames)} frames rendered during playtest")
    return issues


def scripted_playtest(device: AndroidDevice, package: str) -> Dict[str, Any]:
    """Deterministic probe: poke the game with touch input and check the screen reacts."""
    width, height = device.window_size()
    if width < height:
        width, height = height, width
    probes = [
        ("tap_center", Action("tap", {"coordinate": (width // 2, height // 2)})),
        ("drag_joystick", Action("swipe", {"start": (width // 5, height * 3 // 4), "end": (width // 3, height * 3 // 4), "duration_ms": 900})),
        ("tap_action_button", Action("tap", {"coordinate": (width * 4 // 5, height * 3 // 4)})),
        ("swipe_look", Action("swipe", {"start": (width * 3 // 5, height // 2), "end": (width * 4 // 5, height // 2), "duration_ms": 400})),
    ]
    issues: List[str] = []
    changes: Dict[str, float] = {}
    shots = BUILD_DIR / "screenshots"
    before = device.screenshot()
    if is_blank(before):
        issues.append("screen is blank before input probes")
    for name, action in probes:
        execute(device, action)
        time.sleep(1.2)
        after = device.screenshot()
        changes[name] = round(frame_change(before, after), 4)
        device.save_screenshot(shots / f"{package}_{name}.png")
        if is_blank(after):
            issues.append(f"blank screen after {name}")
        before = after
    if is_blank(before):
        issues.append("final frame is blank")
    if not any(delta > MIN_FRAME_CHANGE for delta in changes.values()):
        issues.append("screen never changed enough in response to touch input")
    crashes = device.crashes(package)
    if not device.is_running(package):
        issues.append("app is no longer running after input")
        tail = [line for line in device.logcat(400).splitlines() if "godot" in line.lower() or package in line][-8:]
        crashes += [f"app exited: {line.strip()[-200:]}" for line in tail] or ["app exited without a logcat trace"]
    # Deduplicate while preserving order.
    seen = set()
    issues = [item for item in issues if not (item in seen or seen.add(item))]
    return {"mode": "scripted", "frame_change": changes, "issues": issues, "crashes": crashes[:10], "ok": not issues and not crashes}


def llm_playtest(device: AndroidDevice, package: str, steps: int, model: Any, title: str = "the game") -> Dict[str, Any]:
    """Vision-driven exploratory test using the mobile-use style agent loop."""
    from gamefactory.pipeline.mobile_agent import DEVICE_AGENT_PROMPT, PLAYTEST_GOAL, MobileAgent

    agent = MobileAgent(device, model, max_steps=steps, system_prompt=DEVICE_AGENT_PROMPT)
    records = agent.run(PLAYTEST_GOAL.format(title=title))
    issues = [r.issue for r in records if r.issue]
    crashes = device.crashes(package)
    return {
        "mode": "llm",
        "steps": len(records),
        "actions": [f"{r.action}: {r.reflection or r.thought}" for r in records],
        "issues": issues,
        "crashes": crashes[:10],
        "ok": not issues and not crashes,
    }
