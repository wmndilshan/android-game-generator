import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Optional

from gamefactory.core.config import PROJECT_PATH
from gamefactory.core.toolchain import find_godot
from gamefactory.build.godot import godot_env

DEFAULT_DISPLAY = ":0"


def desktop_display() -> Optional[str]:
    """The X display Godot can open a window on, or None on a headless machine."""
    display = os.environ.get("DISPLAY")
    if display:
        return display
    return DEFAULT_DISPLAY if Path("/tmp/.X11-unix/X0").exists() else None


def capture_screenshots(project_path: Path = PROJECT_PATH, out_dir: Optional[Path] = None, timeout: int = 90, tier: Optional[str] = None) -> Dict[str, object]:
    """Render the game on the desktop GPU and save gameplay, hero and wide shots as PNGs.

    With `tier`, a temporary copy of the project is switched to that quality tier first, so the real project is untouched.
    """
    if tier:
        from gamefactory.content.profile import apply_profile, profile_for

        with tempfile.TemporaryDirectory(prefix="gf-tier-") as scratch:
            preview = Path(scratch) / "project"
            shutil.copytree(project_path, preview, ignore=shutil.ignore_patterns("build"))
            profile = profile_for(tier)
            apply_profile(preview, profile)
            return _render(preview, Path(out_dir or Path(project_path).parent / "build" / "art" / "latest"), timeout, str(profile["renderer"]))
    return _render(Path(project_path), Path(out_dir or Path(project_path).parent / "build" / "art" / "latest"), timeout, _project_renderer(Path(project_path)))


def _project_renderer(project_path: Path) -> str:
    try:
        match = re.search(r'renderer/rendering_method="([a-z_]+)"', (project_path / "project.godot").read_text())
        return match.group(1) if match else "gl_compatibility"
    except OSError:
        return "gl_compatibility"


def _render(project_path: Path, out_dir: Path, timeout: int, renderer: str) -> Dict[str, object]:
    godot = find_godot()
    display = desktop_display()
    if not godot:
        return {"ok": False, "error": "Godot binary not found", "shots": []}
    if not display:
        return {"ok": False, "error": "no X display available for rendering", "shots": []}

    if renderer != "gl_compatibility" and not os.environ.get("GAMEFACTORY_DESKTOP_VULKAN"):
        renderer = "gl_compatibility"  # software Vulkan drivers crash on shader compilation; preview with the closest reliable renderer
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.png"):
        old.unlink()

    portrait = _orientation(project_path) == "portrait"
    resolution = "540x960" if portrait else "960x540"
    env = {**godot_env(), "DISPLAY": display}
    command = [
        godot, "--path", str(project_path), "--rendering-driver", "opengl3" if renderer == "gl_compatibility" else "vulkan", "--rendering-method", renderer,
        "--resolution", resolution, "--position", "0,0", "--", f"--gf-capture={out_dir}",
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "capture timed out", "shots": sorted(p.name for p in out_dir.glob("*.png"))}

    shots: List[str] = sorted(p.name for p in out_dir.glob("*.png"))
    problems = [line.strip() for line in (result.stdout + result.stderr).splitlines() if "SCRIPT ERROR" in line or "Parse Error" in line]
    return {"ok": bool(shots) and not problems, "dir": str(out_dir), "shots": shots, "errors": problems[:8]}


def _orientation(project_path: Path) -> str:
    try:
        return json.loads((project_path / "game_config.json").read_text()).get("orientation", "landscape")
    except (OSError, ValueError):
        return "landscape"
