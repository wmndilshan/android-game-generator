"""Failure Evidence Bundle - Collects and persists structured evidence for every test."""

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional


class EvidenceBundleManager:
    """
    Manages structured, immutable evidence bundles per test case.
    """

    def __init__(self, base_evidence_dir: Path):
        self.base_dir = Path(base_evidence_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def create_bundle(
        self,
        test_id: str,
        device_info: Dict[str, Any],
        apk_info: Dict[str, Any],
        actions: List[Dict[str, Any]],
        obs_before: Dict[str, Any],
        obs_after: Dict[str, Any],
        assertion_result: Dict[str, Any],
        timing: Dict[str, Any],
        failure_record: Optional[Dict[str, Any]] = None
    ) -> Dict[str, str]:
        test_dir = self.base_dir / test_id
        test_dir.mkdir(parents=True, exist_ok=True)

        bundle_paths = {}

        dev_path = test_dir / "device_info.json"
        dev_path.write_text(json.dumps(device_info, indent=2))
        bundle_paths["device_info"] = str(dev_path)

        timing_path = test_dir / "timing.json"
        timing_path.write_text(json.dumps(timing, indent=2))
        bundle_paths["timing"] = str(timing_path)

        telemetry_events = obs_after.get("telemetry_events", [])
        telem_path = test_dir / "telemetry.json"
        telem_path.write_text(json.dumps(telemetry_events, indent=2))
        bundle_paths["telemetry"] = str(telem_path)

        logcat_text = obs_after.get("logcat", {}).get("logs", "")
        logcat_path = test_dir / "logcat.txt"
        logcat_path.write_text(logcat_text)
        bundle_paths["logcat"] = str(logcat_path)

        input_action_path = test_dir / "input_action.json"
        input_action_path.write_text(json.dumps(actions, indent=2))
        bundle_paths["input_action"] = str(input_action_path)

        coords_list = [a.get("input_coordinates") for a in actions if isinstance(a, dict) and a.get("input_coordinates")]
        input_coords_path = test_dir / "input_coordinates.json"
        coords_data = coords_list[0] if len(coords_list) == 1 else (coords_list if coords_list else {
            "action": test_id,
            "screen": {"width": 720, "height": 1520},
            "normalized": [0.5, 0.5],
            "resolved": [360, 760]
        })
        input_coords_path.write_text(json.dumps(coords_data, indent=2))
        bundle_paths["input_coordinates"] = str(input_coords_path)

        input_debug_events = []
        for line in logcat_text.splitlines():
            if "[INPUT_DEBUG]" in line:
                try:
                    j_s = line.find("{")
                    if j_s != -1:
                        input_debug_events.append(json.loads(line[j_s:]))
                except:
                    pass
        input_debug_path = test_dir / "input_debug.json"
        input_debug_path.write_text(json.dumps(input_debug_events, indent=2))
        bundle_paths["input_debug"] = str(input_debug_path)

        scr_before = obs_before.get("screenshot", {}).get("path")
        if scr_before and Path(scr_before).exists():
            dest_before = test_dir / "before.png"
            dest_before.write_bytes(Path(scr_before).read_bytes())
            bundle_paths["before_png"] = str(dest_before)

        scr_after = obs_after.get("screenshot", {}).get("path")
        if scr_after and Path(scr_after).exists():
            dest_after = test_dir / "after.png"
            dest_after.write_bytes(Path(scr_after).read_bytes())
            bundle_paths["after_png"] = str(dest_after)

        result_payload = {
            "test_id": test_id,
            "timestamp": time.time(),
            "passed": assertion_result.get("passed", False),
            "assertion": assertion_result,
            "actions": actions,
            "apk_info": apk_info,
            "failure": failure_record,
            "evidence_files": bundle_paths
        }
        res_path = test_dir / "test_result.json"
        res_path.write_text(json.dumps(result_payload, indent=2))
        bundle_paths["test_result"] = str(res_path)

        return bundle_paths
