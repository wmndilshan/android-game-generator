"""Gameplay Executor - Executes semantic actions strictly on a real physical Android device."""

import json
import os
import time
from typing import Any, Dict, Optional

from gamefactory.android.runtime import AndroidRuntimeProvider


class PhysicalDeviceEnforcementError(RuntimeError):
    """Raised when physical device constraints are violated"""
    pass


class GameplayExecutor:
    REAL_PHYSICAL_DEVICE_ONLY: bool = True

    def __init__(self, runtime_provider: AndroidRuntimeProvider, input_manifest: Optional[Dict[str, Any]] = None):
        self.runtime_provider = runtime_provider
        self.input_manifest = input_manifest or self._load_input_manifest()
        self._verify_physical_device_constraints()

    def _load_input_manifest(self) -> Dict[str, Any]:
        """Attempts to load input_manifest.json from the active Godot project directory"""
        try:
            from gamefactory.core.config import WORKSPACE
            manifest_file = WORKSPACE / "project" / "input_manifest.json"
            if manifest_file.exists():
                return json.loads(manifest_file.read_text())
        except Exception:
            pass
        return {}

    def _verify_physical_device_constraints(self):
        """Strict physical device verification check"""
        if not self.REAL_PHYSICAL_DEVICE_ONLY:
            raise PhysicalDeviceEnforcementError("REAL_PHYSICAL_DEVICE_ONLY must be True")

        provider_name = self.runtime_provider.__class__.__name__
        if provider_name != "PhysicalADBDeviceProvider":
            raise PhysicalDeviceEnforcementError(
                f"Invalid provider {provider_name}. Only PhysicalADBDeviceProvider allowed for physical runtime QA."
            )

        banned_env_vars = ["EMULATOR_DEVICE_ID", "ANDROID_EMULATOR_FORCE_32BIT", "QEMU_AUDIO_DRV"]
        for var in banned_env_vars:
            if os.environ.get(var):
                raise PhysicalDeviceEnforcementError(f"Emulator environment variable {var} detected. Emulators are strictly prohibited.")

        detect = self.runtime_provider.detect()
        if detect.get("status") != "AVAILABLE":
            raise PhysicalDeviceEnforcementError(
                f"Physical Android device is not available: {detect.get('reason')}. Fallback to emulator is forbidden."
            )

        if detect.get("is_emulator", True):
            raise PhysicalDeviceEnforcementError("Detected device is an emulator or simulator. Physical hardware required.")

    def execute_action(self, action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Translates semantic mobile actions into physical ADB hardware inputs.
        """
        params = params or {}

        res = {"width": 1080, "height": 1920}
        if hasattr(self.runtime_provider, "_get_resolution"):
            res = self.runtime_provider._get_resolution()
        raw_w = res.get("width", 1080)
        raw_h = res.get("height", 1920)

        w = raw_w
        h = raw_h

        is_landscape = (w > h)
        if hasattr(self.runtime_provider, "shell"):
            res_orient = self.runtime_provider.shell("dumpsys input | grep SurfaceOrientation")
            if res_orient.get("status") == "PASS":
                out = res_orient.get("output", "")
                if "SurfaceOrientation: 1" in out or "SurfaceOrientation: 3" in out:
                    is_landscape = True
                    w = max(raw_w, raw_h)
                    h = min(raw_w, raw_h)
                elif "SurfaceOrientation: 0" in out or "SurfaceOrientation: 2" in out:
                    is_landscape = False
                    w = min(raw_w, raw_h)
                    h = max(raw_w, raw_h)

        center_x = w // 2
        center_y = h // 2
        right_x = int(w * 0.75)
        left_x = int(w * 0.25)
        btn_action_x = int(w * 0.85)
        btn_action_y = int(h * 0.75)
        btn_jump_y = int(h * 0.88)

        def resolve_coord(val: Any, max_dim: int, default: int) -> int:
            if val is None:
                return default
            try:
                f_val = float(val)
                if 0.0 <= f_val <= 1.0:
                    return int(f_val * max_dim)
                return int(f_val)
            except (ValueError, TypeError):
                return default

        control_def = {}
        if self.input_manifest and "controls" in self.input_manifest:
            control_def = self.input_manifest["controls"].get(action, {})

        coord_meta = {
            "action": action,
            "screen": {"width": w, "height": h},
            "orientation": "landscape" if is_landscape else "portrait",
            "normalized": [round(center_x / w, 2), round(center_y / h, 2)],
            "resolved": [center_x, center_y]
        }

        t_start = time.time()

        if action == "launch":
            dur = params.get("duration", 2)
            time.sleep(dur)
            res_dict = {"status": "PASS", "action": "launch", "duration": dur}

        elif action == "wait":
            dur = params.get("duration", 2)
            time.sleep(dur)
            res_dict = {"status": "PASS", "action": "wait", "duration": dur}

        elif action in ["move_forward", "forward", "swipe_up"]:
            dur_ms = params.get("duration_ms", 800)
            y_start = int(h * 0.75)
            y_end = int(h * 0.35)
            coord_meta["normalized"] = [round(center_x / w, 2), round(y_start / h, 2)]
            coord_meta["resolved"] = [center_x, y_start]
            res_dict = self.runtime_provider.swipe(center_x, y_start, center_x, y_end, dur_ms)

        elif action in ["move_backward", "backward", "swipe_down"]:
            dur_ms = params.get("duration_ms", 800)
            y_start = int(h * 0.35)
            y_end = int(h * 0.75)
            coord_meta["normalized"] = [round(center_x / w, 2), round(y_start / h, 2)]
            coord_meta["resolved"] = [center_x, y_start]
            res_dict = self.runtime_provider.swipe(center_x, y_start, center_x, y_end, dur_ms)

        elif action in ["move_left", "left"]:
            dur_ms = params.get("duration_ms", 700)
            coord_meta["normalized"] = [round(right_x / w, 2), round(center_y / h, 2)]
            coord_meta["resolved"] = [right_x, center_y]
            res_dict = self.runtime_provider.swipe(right_x, center_y, left_x, center_y, dur_ms)

        elif action in ["move_right", "right"]:
            dur_ms = params.get("duration_ms", 700)
            coord_meta["normalized"] = [round(left_x / w, 2), round(center_y / h, 2)]
            coord_meta["resolved"] = [left_x, center_y]
            res_dict = self.runtime_provider.swipe(left_x, center_y, right_x, center_y, dur_ms)

        elif action in ["steer_left"]:
            tap_x = int(control_def.get("normalized", [0.15, 0.85])[0] * w)
            tap_y = int(control_def.get("normalized", [0.15, 0.85])[1] * h)
            coord_meta["normalized"] = [round(tap_x / w, 2), round(tap_y / h, 2)]
            coord_meta["resolved"] = [tap_x, tap_y]
            res_dict = self.runtime_provider.tap(tap_x, tap_y)

        elif action in ["steer_right"]:
            tap_x = int(control_def.get("normalized", [0.35, 0.85])[0] * w)
            tap_y = int(control_def.get("normalized", [0.35, 0.85])[1] * h)
            coord_meta["normalized"] = [round(tap_x / w, 2), round(tap_y / h, 2)]
            coord_meta["resolved"] = [tap_x, tap_y]
            res_dict = self.runtime_provider.tap(tap_x, tap_y)

        elif action in ["accelerate", "throttle"]:
            dur_ms = params.get("duration_ms", 600)
            tap_x = int(control_def.get("normalized", [0.88, 0.85])[0] * w)
            tap_y = int(control_def.get("normalized", [0.88, 0.85])[1] * h)
            coord_meta["normalized"] = [round(tap_x / w, 2), round(tap_y / h, 2)]
            coord_meta["resolved"] = [tap_x, tap_y]
            res_dict = self.runtime_provider.swipe(tap_x, tap_y, tap_x, tap_y, dur_ms)

        elif action in ["brake"]:
            tap_x = int(control_def.get("normalized", [0.50, 0.88])[0] * w)
            tap_y = int(control_def.get("normalized", [0.50, 0.88])[1] * h)
            coord_meta["normalized"] = [round(tap_x / w, 2), round(tap_y / h, 2)]
            coord_meta["resolved"] = [tap_x, tap_y]
            res_dict = self.runtime_provider.tap(tap_x, tap_y)

        elif action in ["restart", "tap_restart"]:
            tap_x = int(control_def.get("normalized", [0.50, 0.50])[0] * w)
            tap_y = int(control_def.get("normalized", [0.50, 0.50])[1] * h)
            coord_meta["normalized"] = [round(tap_x / w, 2), round(tap_y / h, 2)]
            coord_meta["resolved"] = [tap_x, tap_y]
            res_dict = self.runtime_provider.tap(tap_x, tap_y)

        elif action in ["attack", "tap_attack", "shoot"]:
            norm = control_def.get("normalized", [round(btn_action_x / w, 2), round(btn_action_y / h, 2)])
            act_x = int(norm[0] * w)
            act_y = int(norm[1] * h)
            coord_meta["normalized"] = [round(act_x / w, 2), round(act_y / h, 2)]
            coord_meta["resolved"] = [act_x, act_y]
            res_dict = self.runtime_provider.tap(act_x, act_y)

        elif action in ["jump", "double_jump"]:
            norm = control_def.get("normalized", [round(btn_action_x / w, 2), round(btn_jump_y / h, 2)])
            jmp_x = int(norm[0] * w)
            jmp_y = int(norm[1] * h)
            coord_meta["normalized"] = [round(jmp_x / w, 2), round(jmp_y / h, 2)]
            coord_meta["resolved"] = [jmp_x, jmp_y]
            res_dict = self.runtime_provider.tap(jmp_x, jmp_y)

        elif action in ["collect", "interact", "tap_center"]:
            res_dict = self.runtime_provider.tap(center_x, center_y)

        elif action in ["look", "navigate"]:
            res_dict = self.runtime_provider.swipe(center_x, int(h * 0.4), int(w * 0.8), int(h * 0.4), 600)

        elif action == "tap":
            x = resolve_coord(params.get("x"), w, center_x)
            y = resolve_coord(params.get("y"), h, center_y)
            res_dict = self.runtime_provider.tap(x, y)

        elif action in ["swipe"]:
            x1 = resolve_coord(params.get("x1"), w, center_x)
            y1 = resolve_coord(params.get("y1"), h, center_y)
            x2 = resolve_coord(params.get("x2"), w, center_x)
            y2 = resolve_coord(params.get("y2"), h, int(center_y * 0.5))
            dur_ms = params.get("duration_ms", 500)
            res_dict = self.runtime_provider.swipe(x1, y1, x2, y2, dur_ms)

        elif action in ["drag"]:
            x1 = resolve_coord(params.get("x1"), w, center_x)
            y1 = resolve_coord(params.get("y1"), h, center_y)
            x2 = resolve_coord(params.get("x2"), w, center_x)
            y2 = resolve_coord(params.get("y2"), h, int(center_y * 0.5))
            dur_ms = params.get("duration_ms", 1000)
            res_dict = self.runtime_provider.swipe(x1, y1, x2, y2, dur_ms)

        elif action in ["hold", "long_press"]:
            x = resolve_coord(params.get("x"), w, center_x)
            y = resolve_coord(params.get("y"), h, center_y)
            dur_ms = params.get("duration_ms", 1200)
            res_dict = self.runtime_provider.swipe(x, y, x, y, dur_ms)

        elif action in ["release"]:
            dur = params.get("duration", 0.2)
            time.sleep(dur)
            res_dict = {"status": "PASS", "action": "release", "duration": dur}

        elif action in ["pause", "resume", "restart"]:
            dur = params.get("duration", 1)
            time.sleep(dur)
            res_dict = {"status": "PASS", "action": action, "duration": dur}

        else:
            res_dict = {"status": "NOT_RUN", "reason": f"Unknown action: {action}", "action": action}

        t_elapsed = time.time() - t_start
        res_dict["execution_time_sec"] = t_elapsed
        res_dict["input_coordinates"] = coord_meta
        return res_dict
