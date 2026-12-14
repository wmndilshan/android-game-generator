"""Failure Detector - Classifies gameplay test failures into standard QA categories."""

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from gamefactory.core.config import PROJECT_PATH
from gamefactory.quality.gameplay.failure_fingerprint import FailureFingerprinter
from gamefactory.quality.gameplay.gameplay_assertions import AssertionResult


@dataclass
class FailureRecord:
    failure_type: str
    test_id: str
    severity: str
    fingerprint: str
    evidence_paths: List[str]
    probable_component: str
    reproducibility: str
    description: str
    failed_assertion: str
    expected: str
    observed: str
    raw_details: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class GameplayFailureDetector:
    """
    Analyzes failed test observations and assertion results to determine failure classification.
    """

    COMPONENT_MAP = {
        "player_moves_forward": "scripts/player/Player.gd",
        "player_moves_left": "scripts/player/Player.gd",
        "player_moves_right": "scripts/player/Player.gd",
        "player_jump": "scripts/player/Player.gd",
        "platform_landing": "scripts/player/Player.gd",
        "checkpoint_reached": "scripts/systems/Checkpoint.gd",
        "player_damage": "scripts/player/Player.gd",
        "win_condition": "scripts/core/GameManager.gd",
        "player_attacks": "scripts/systems/Weapon.gd",
        "enemy_damage": "scripts/enemies/Zombie.gd",
        "coin_collection": "scripts/systems/Coin.gd",
        "boss_damage": "scripts/enemies/Boss.gd",
        "launch_game": "project.godot",
        "gameplay_stability": "scripts/core/Telemetry.gd",
        "rapid_input_stability": "scripts/ui/VirtualJoystick.gd"
    }

    def __init__(self, project_dir: Optional[Path] = None):
        self.project_dir = project_dir or PROJECT_PATH

    def _discover_probable_component(self, test_id: str, failure_type: str) -> str:
        """
        Dynamically finds the probable script component based on test_id and workspace structure.
        Eliminates hardcoded single-game dependencies.
        """
        scripts_dir = self.project_dir / "scripts"
        if not scripts_dir.exists():
            return self.COMPONENT_MAP.get(test_id, "scripts/core/GameManager.gd")

        if any(k in test_id for k in ["enemy_damage", "boss_damage", "enemy"]):
            is_boss = "boss" in test_id
            enemy_dir = scripts_dir / "enemies"
            if enemy_dir.exists():
                candidates = list(enemy_dir.glob("*.gd"))
                if is_boss:
                    bosses = [c for c in candidates if "boss" in c.name.lower()]
                    if bosses:
                        return str(bosses[0].relative_to(self.project_dir))
                else:
                    regular = [c for c in candidates if "boss" not in c.name.lower()]
                    if regular:
                        return str(regular[0].relative_to(self.project_dir))
                if candidates:
                    return str(candidates[0].relative_to(self.project_dir))

        if any(k in test_id for k in ["attack", "shoot", "weapon"]):
            weapon_dir = scripts_dir / "weapons"
            if weapon_dir.exists():
                weapons = list(weapon_dir.glob("*.gd"))
                if weapons:
                    return str(weapons[0].relative_to(self.project_dir))
            sys_weapon = scripts_dir / "systems" / "Weapon.gd"
            if sys_weapon.exists():
                return "scripts/systems/Weapon.gd"
            player_file = scripts_dir / "player" / "Player.gd"
            if player_file.exists():
                return "scripts/player/Player.gd"

        if any(k in test_id for k in ["coin", "collect", "item", "gem", "cell"]):
            for folder in ["items", "collectibles", "systems"]:
                c_dir = scripts_dir / folder
                if c_dir.exists():
                    items = [f for f in c_dir.glob("*.gd") if any(w in f.name.lower() for w in ["coin", "gem", "item", "cell", "collectible"])]
                    if items:
                        return str(items[0].relative_to(self.project_dir))

        if any(k in test_id for k in ["steer", "accelerate", "brake", "vehicle", "car"]):
            v_dir = scripts_dir / "vehicles"
            if v_dir.exists():
                v_scripts = list(v_dir.glob("*.gd"))
                if v_scripts:
                    return str(v_scripts[0].relative_to(self.project_dir))
            for f in (scripts_dir / "player").glob("*.gd"):
                if any(w in f.name.lower() for w in ["car", "vehicle"]):
                    return str(f.relative_to(self.project_dir))

        if any(k in test_id for k in ["obstacle", "hazard", "pit", "spike"]):
            for folder in ["obstacles", "hazards", "systems"]:
                o_dir = scripts_dir / folder
                if o_dir.exists():
                    obs = [f for f in o_dir.glob("*.gd") if any(w in f.name.lower() for w in ["obstacle", "hazard", "log", "spike", "pit"])]
                    if obs:
                        return str(obs[0].relative_to(self.project_dir))

        if any(k in test_id for k in ["checkpoint", "lap", "track"]):
            for folder in ["tracks", "levels", "systems"]:
                t_dir = scripts_dir / folder
                if t_dir.exists():
                    cps = [f for f in t_dir.glob("*.gd") if any(w in f.name.lower() for w in ["checkpoint", "lap", "track"])]
                    if cps:
                        return str(cps[0].relative_to(self.project_dir))

        if any(k in test_id for k in ["player", "move", "jump", "platform", "landing", "death"]):
            p_dir = scripts_dir / "player"
            if p_dir.exists():
                players = list(p_dir.glob("*.gd"))
                if players:
                    return str(players[0].relative_to(self.project_dir))

        if any(k in test_id for k in ["win", "restart", "score"]):
            gm = scripts_dir / "core" / "GameManager.gd"
            if gm.exists():
                return "scripts/core/GameManager.gd"
            for lvl in (scripts_dir / "levels").glob("*.gd"):
                return str(lvl.relative_to(self.project_dir))

        return self.COMPONENT_MAP.get(test_id, "scripts/core/GameManager.gd")

    def detect(
        self,
        test_id: str,
        failed_assertion: AssertionResult,
        obs_before: Dict[str, Any],
        obs_after: Dict[str, Any],
        evidence_paths: List[str] = None
    ) -> FailureRecord:
        logcat = obs_after.get("logcat", {}).get("logs", "").lower()
        reason_lower = (failed_assertion.reason or "").lower()
        telemetry = obs_after.get("telemetry_events", [])
        evidence_paths = evidence_paths or []

        if failed_assertion.name in ["build", "assert_build"] or "build failure" in reason_lower or "export error" in logcat:
            failure_type = "BUILD_FAILURE"
            severity = "CRITICAL"
            expected = "valid_apk_build"
            observed = "godot_export_build_error"
            reproducibility = "HIGH"

        elif failed_assertion.name in ["install", "assert_installed"] or "install failure" in reason_lower or "failed to install" in logcat:
            failure_type = "INSTALL_FAILURE"
            severity = "CRITICAL"
            expected = "successful_package_installation"
            observed = "adb_install_rejected"
            reproducibility = "HIGH"

        elif any(sig in logcat for sig in ["fatal exception", "e androidruntime", "sigsegv", "signal 11", "has died"]):
            failure_type = "CRASH"
            severity = "CRITICAL"
            expected = "no_crash"
            observed = "process_terminated_with_exception"
            reproducibility = "HIGH"

        elif "anr in " in logcat or "not responding" in logcat or "timeout" in reason_lower or "timed out" in reason_lower:
            failure_type = "TIMEOUT"
            severity = "CRITICAL"
            expected = "responsive_ui"
            observed = "action_or_lifecycle_timed_out"
            reproducibility = "HIGH"

        elif test_id == "launch_game" and not failed_assertion.passed:
            failure_type = "LAUNCH_FAILURE"
            severity = "CRITICAL"
            expected = "game_started"
            observed = "launch_timed_out_or_uninitialized"
            reproducibility = "HIGH"

        elif failed_assertion.name == "assert_telemetry_received":
            failure_type = "TELEMETRY_FAILURE"
            severity = "MEDIUM"
            expected = "telemetry_events_emitted"
            observed = "no_structured_telemetry"
            reproducibility = "HIGH"

        elif any(k in test_id for k in ["move", "steer", "accelerate", "brake"]) and not failed_assertion.passed:
            failure_type = "INPUT_FAILURE"
            severity = "HIGH"
            expected = "position_or_heading_changed"
            observed = "vehicle_or_character_no_input_response"
            reproducibility = "HIGH"

        elif "ui" in test_id or failed_assertion.name in ["assert_ui_state", "ui_state"] or "hud" in test_id:
            failure_type = "UI_STATE_FAILURE"
            severity = "MEDIUM"
            expected = "ui_state_active"
            observed = "ui_state_unresponsive_or_invalid"
            reproducibility = "HIGH"

        elif any(k in test_id for k in ["enemy_damage", "boss_damage", "attack", "player_damage", "shoot"]):
            failure_type = "GAME_STATE_FAILURE"
            severity = "HIGH"
            expected = "hp_decreased_on_hit"
            observed = "no_damage_registered"
            reproducibility = "HIGH"

        elif any(k in test_id for k in ["coin", "collect", "checkpoint", "win", "lap", "score", "obstacle", "death", "restart"]):
            failure_type = "GAME_STATE_FAILURE"
            severity = "MEDIUM"
            expected = "state_transition_achieved"
            observed = "state_transition_failed"
            reproducibility = "HIGH"

        else:
            failure_type = "ASSERTION_FAILURE"
            severity = "MEDIUM"
            expected = failed_assertion.name
            observed = failed_assertion.reason or "assertion_failed"
            reproducibility = "MEDIUM"

        probable_comp = self._discover_probable_component(test_id, failure_type)
        fingerprint = FailureFingerprinter.generate(
            failure_type=failure_type,
            test_id=test_id,
            expected=expected,
            observed=observed,
            probable_component=probable_comp
        )

        return FailureRecord(
            failure_type=failure_type,
            test_id=test_id,
            severity=severity,
            fingerprint=fingerprint,
            evidence_paths=evidence_paths,
            probable_component=probable_comp,
            reproducibility=reproducibility,
            description=failed_assertion.reason or f"{test_id} failed {failed_assertion.name}",
            failed_assertion=failed_assertion.name,
            expected=expected,
            observed=observed,
            raw_details={
                "assertion_evidence": failed_assertion.evidence,
                "delta": failed_assertion.delta,
                "telemetry_count": len(telemetry)
            }
        )
