"""Gameplay Observer - Collects real-time physical device observations."""

import json
import time
from pathlib import Path
from typing import Any, Dict

from gamefactory.android.runtime import AndroidRuntimeProvider


class GameplayObserver:
    def __init__(self, runtime_provider: AndroidRuntimeProvider, evidence_dir: Path):
        self.runtime_provider = runtime_provider
        self.evidence_dir = Path(evidence_dir)
        self.screenshots_dir = self.evidence_dir / "screenshots"
        self.screenshots_dir.mkdir(parents=True, exist_ok=True)

    def observe(self, test_id: str, phase: str = "after") -> Dict[str, Any]:
        """
        Captures live state: logcat, telemetry events, and real device screenshot.
        """
        timestamp = int(time.time())

        logcat_res = self.runtime_provider.logcat(clear=False)

        telemetry_events = []
        if logcat_res.get("status") == "PASS":
            logs = logcat_res.get("logs", "")
            for line in logs.splitlines():
                if "[TELEMETRY]" in line:
                    try:
                        j_start = line.find("{")
                        if j_start != -1:
                            event = json.loads(line[j_start:])
                            telemetry_events.append(event)
                    except:
                        pass

        screenshot_path = str(self.screenshots_dir / f"{test_id}_{phase}_{timestamp}.png")
        scr_meta = {"test_id": test_id, "phase": phase, "timestamp": timestamp}
        scr_res = self.runtime_provider.screenshot(screenshot_path, metadata=scr_meta)

        vis_sanity = self._verify_png(screenshot_path) if scr_res.get("status") == "PASS" else {"status": "BLOCKED"}

        return {
            "timestamp": time.time(),
            "test_id": test_id,
            "phase": phase,
            "logcat": logcat_res,
            "telemetry_events": telemetry_events,
            "telemetry_count": len(telemetry_events),
            "screenshot": scr_res,
            "visual_sanity": vis_sanity
        }

    def _verify_png(self, path: str, max_age_sec: int = 120) -> Dict[str, Any]:
        p = Path(path)
        if not p.exists():
            return {"status": "FAIL", "reason": "Screenshot file missing"}
        data = p.read_bytes()
        if len(data) < 2048:
            return {"status": "FAIL", "reason": f"File unexpectedly small ({len(data)} bytes)"}
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            return {"status": "FAIL", "reason": "Invalid PNG signature"}

        try:
            width = int.from_bytes(data[16:20], "big")
            height = int.from_bytes(data[20:24], "big")
            if width <= 0 or height <= 0:
                return {"status": "FAIL", "reason": f"Invalid frame dimensions ({width}x{height})"}
        except Exception as e:
            return {"status": "FAIL", "reason": f"Corrupt IHDR header: {str(e)}"}

        mtime = p.stat().st_mtime
        age = time.time() - mtime
        if age > max_age_sec:
            return {"status": "FAIL", "reason": f"Stale screenshot detected ({age:.1f}s old)"}

        if b"PLACEHOLDER" in data or b"SYNTHETIC" in data:
            return {"status": "FAIL", "reason": "Placeholder or synthetic screenshot rejected"}

        provenance = getattr(self.runtime_provider, "device_id", None) or "PhysicalADBDevice"
        return {
            "status": "PASS",
            "size_bytes": len(data),
            "width": width,
            "height": height,
            "valid_png": True,
            "provenance": provenance,
            "capture_timestamp": mtime
        }
