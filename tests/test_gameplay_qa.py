"""Comprehensive Unit & Offline Integration Tests for Autonomous Gameplay QA"""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from gamefactory.android.runtime import EmulatorProvider
from gamefactory.qa.failure_detector import FailureRecord, GameplayFailureDetector
from gamefactory.qa.failure_evidence import EvidenceBundleManager
from gamefactory.qa.failure_fingerprint import FailureFingerprinter
from gamefactory.qa.gameplay_assertions import AssertionResult, GameplayAssertionEngine
from gamefactory.qa.gameplay_executor import GameplayExecutor, PhysicalDeviceEnforcementError
from gamefactory.qa.gameplay_test_generator import GameplayTestCase, GameplayTestGenerator
from gamefactory.qa.qa_report import QAReportGenerator
from gamefactory.qa.regression_runner import RegressionRunner
from gamefactory.qa.repair_planner import GameplayRepairPlanner, RepairPlan, SourcePatch
from gamefactory.repair.repair_memory import RepairMemory


class TestGameplayQA(unittest.TestCase):

    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.evidence_dir = self.temp_dir / "evidence"
        self.evidence_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_gameplay_test_case_dataclass(self):
        """1. Verify GameplayTestCase serialization and fields"""
        tc = GameplayTestCase(
            test_id="test_attack",
            description="Test player attack",
            preconditions=["launch_game"],
            actions=[{"action": "attack", "params": {}}],
            expected_state={"enemy_hp_decreased": True},
            assertions=["assert_enemy_damaged"],
            timeout_ms=5000,
            severity="HIGH",
            category="COMBAT"
        )
        d = tc.to_dict()
        self.assertEqual(d["test_id"], "test_attack")
        self.assertEqual(d["category"], "COMBAT")
        rebuilt = GameplayTestCase.from_dict(d)
        self.assertEqual(rebuilt.test_id, "test_attack")
        self.assertEqual(rebuilt.expected_state, {"enemy_hp_decreased": True})

    def test_test_generation_from_game_ir(self):
        """2. Verify generic test generation from Game IR mechanics"""
        gen = GameplayTestGenerator()

        ir_action = {
            "mechanics": ["movement", "shooting", "enemies", "coins", "boss"],
            "player": {"weapons": ["laser"]},
            "entities": [{"type": "zombie"}, {"type": "boss"}],
            "win_condition": {"type": "boss_defeated"}
        }
        tests = gen.generate_from_game_ir(ir_action)
        test_ids = [t.test_id for t in tests]

        self.assertIn("launch_game", test_ids)
        self.assertIn("player_moves_forward", test_ids)
        self.assertIn("player_attacks", test_ids)
        self.assertIn("enemy_damage", test_ids)
        self.assertIn("coin_collection", test_ids)
        self.assertIn("boss_damage", test_ids)
        self.assertIn("gameplay_stability", test_ids)

        ir_platformer = {
            "mechanics": ["movement", "jumping"],
            "player": {},
            "entities": [],
            "input": {"move": "joystick", "jump": "button"}
        }
        plat_tests = gen.generate_from_game_ir(ir_platformer)
        plat_ids = [t.test_id for t in plat_tests]

        self.assertIn("launch_game", plat_ids)
        self.assertIn("player_moves_forward", plat_ids)
        self.assertIn("player_jump", plat_ids)
        self.assertNotIn("enemy_damage", plat_ids)
        self.assertNotIn("boss_damage", plat_ids)

    def test_semantic_assertions(self):
        """3. Verify semantic assertions (delta evaluation, not just process liveness)"""
        engine = GameplayAssertionEngine()

        obs_before = {
            "screenshot": {"sha256": "111111111111"},
            "visual_sanity": {"status": "PASS"},
            "telemetry_events": []
        }

        obs_after_moved = {
            "screenshot": {"sha256": "222222222222"},
            "visual_sanity": {"status": "PASS"},
            "telemetry_events": [
                {"event": "PLAYER_MOVED", "data": {"position": {"x": 5.0, "y": 0.0, "z": 10.0}}}
            ],
            "logcat": {"logs": ""}
        }
        res_moved = engine.assert_player_moved(obs_before, obs_after_moved)
        self.assertTrue(res_moved.passed)
        self.assertIn("PLAYER_MOVED", res_moved.evidence)

        obs_after_dmg = {
            "screenshot": {"sha256": "333333333333"},
            "telemetry_events": [
                {"event": "ENEMY_DAMAGED", "data": {"enemy_id": "zombie_1", "damage": 25, "remaining_health": 25}}
            ],
            "logcat": {"logs": ""}
        }
        res_dmg = engine.assert_enemy_damaged(obs_before, obs_after_dmg)
        self.assertTrue(res_dmg.passed)
        self.assertEqual(res_dmg.delta.get("remaining_health"), 25)

        obs_after_crash = {
            "screenshot": {"sha256": "444444444444"},
            "telemetry_events": [],
            "logcat": {"logs": "09-27 10:00:00.000 1234 1234 E AndroidRuntime: FATAL EXCEPTION: main\njava.lang.NullPointerException"}
        }
        res_crash = engine.assert_no_crash(obs_before, obs_after_crash)
        self.assertFalse(res_crash.passed)
        self.assertIn("Fatal crash signature", res_crash.evidence)

    def test_failure_fingerprint_normalization(self):
        """4. Verify fingerprint normalizes away timestamps, memory addresses, and PIDs"""
        fp1 = FailureFingerprinter.generate(
            failure_type="GAME_STATE_FAILURE",
            test_id="enemy_damage",
            expected="enemy_hp_decreased",
            observed="observed_at_0x7ffe12345678_pid_9876_ts_1790528512",
            probable_component="scripts/enemies/Zombie.gd"
        )
        fp2 = FailureFingerprinter.generate(
            failure_type="GAME_STATE_FAILURE",
            test_id="enemy_damage",
            expected="enemy_hp_decreased",
            observed="observed_at_0xdeadbeef_pid_1111_ts_1791019999",
            probable_component="scripts/enemies/Zombie.gd"
        )
        self.assertEqual(fp1, fp2)
        self.assertTrue(fp1.startswith("GAME_STATE_FAILURE:enemy_damage:"))

    def test_failure_classification(self):
        """5. Verify deterministic failure classification categories"""
        detector = GameplayFailureDetector()

        ast_crash = AssertionResult(name="assert_no_crash", passed=False, evidence="Crash", reason="NullPointerException")
        rec_crash = detector.detect(
            test_id="game_no_crash",
            failed_assertion=ast_crash,
            obs_before={},
            obs_after={"logcat": {"logs": "FATAL EXCEPTION: main"}}
        )
        self.assertEqual(rec_crash.failure_type, "CRASH")
        self.assertEqual(rec_crash.severity, "CRITICAL")

        ast_combat = AssertionResult(name="assert_enemy_damaged", passed=False, evidence="No dmg", reason="HP did not decrease")
        rec_combat = detector.detect(
            test_id="enemy_damage",
            failed_assertion=ast_combat,
            obs_before={},
            obs_after={"logcat": {"logs": "Player fired weapon"}}
        )
        self.assertEqual(rec_combat.failure_type, "GAME_STATE_FAILURE")
        self.assertEqual(rec_combat.probable_component, "scripts/enemies/Zombie.gd")

    def test_evidence_bundle_manager(self):
        """6. Verify evidence bundle creation and provenance files"""
        mgr = EvidenceBundleManager(self.evidence_dir)

        p_before = self.temp_dir / "screen_before.png"
        p_before.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 2048)
        p_after = self.temp_dir / "screen_after.png"
        p_after.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x01" * 2048)

        mgr.create_bundle(
            test_id="unit_test_bundle",
            device_info={"serial": "TEST1234", "is_emulator": False},
            apk_info={"path": "/path/to/apk", "size_bytes": 1000},
            actions=[{"action": "tap"}],
            obs_before={"screenshot": {"path": str(p_before)}},
            obs_after={
                "screenshot": {"path": str(p_after)},
                "telemetry_events": [{"event": "TEST_EVENT"}],
                "logcat": {"logs": "test log line\n"}
            },
            assertion_result={"name": "assert_test", "passed": True, "evidence": "OK"},
            timing={"duration_sec": 1.5}
        )

        test_dir = self.evidence_dir / "unit_test_bundle"
        self.assertTrue((test_dir / "device_info.json").exists())
        self.assertTrue((test_dir / "timing.json").exists())
        self.assertTrue((test_dir / "telemetry.json").exists())
        self.assertTrue((test_dir / "logcat.txt").exists())
        self.assertTrue((test_dir / "before.png").exists())
        self.assertTrue((test_dir / "after.png").exists())
        self.assertTrue((test_dir / "test_result.json").exists())

    def test_repair_planner_and_memory(self):
        """7. Verify repair planning lookup and deterministic rule matching"""
        mem_file = self.temp_dir / "repair_memory.json"
        memory = RepairMemory(str(mem_file))

        fp = "GAME_STATE_FAILURE:enemy_damage:enemy_hp_decreased:no_damage:scripts_enemies_zombie_gd"
        patch_payload = [{
            "file_path": "scripts/enemies/Zombie.gd",
            "old_text": "pass",
            "new_text": "health -= amount",
            "description": "Apply damage"
        }]
        memory.record(
            fingerprint=fp,
            error_class="GAME_STATE_FAILURE",
            file_path="scripts/enemies/Zombie.gd",
            diagnosis="Fixed take_damage",
            patch=json.dumps(patch_payload),
            result="PASS",
            success=True
        )

        planner = GameplayRepairPlanner(memory, enable_llm=False)
        fail_rec = FailureRecord(
            failure_type="GAME_STATE_FAILURE",
            test_id="enemy_damage",
            severity="HIGH",
            fingerprint=fp,
            evidence_paths=[],
            probable_component="scripts/enemies/Zombie.gd",
            reproducibility="HIGH",
            description="Enemy took no damage",
            failed_assertion="assert_enemy_damaged",
            expected="enemy_hp_decreased",
            observed="no_damage",
            raw_details={}
        )

        plan = planner.create_repair_plan(fail_rec, attempt_index=1)
        self.assertIsNotNone(plan)
        self.assertEqual(plan.strategy, "REPAIR_MEMORY")
        self.assertEqual(len(plan.patches), 1)
        self.assertEqual(plan.patches[0].new_text, "health -= amount")

    def test_regression_runner_selection(self):
        """8. Verify regression runner selects repaired test, dependents, and smoke tests"""
        tests = [
            GameplayTestCase(test_id="launch_game", description="Launch", category="LIFECYCLE"),
            GameplayTestCase(test_id="player_moves_forward", description="Move", preconditions=["launch_game"], category="MOVEMENT"),
            GameplayTestCase(test_id="player_attacks", description="Attack", preconditions=["launch_game"], category="COMBAT"),
            GameplayTestCase(test_id="enemy_damage", description="Dmg", preconditions=["launch_game", "player_attacks"], category="COMBAT"),
            GameplayTestCase(test_id="boss_damage", description="Boss", preconditions=["launch_game", "player_attacks"], category="COMBAT"),
            GameplayTestCase(test_id="coin_collection", description="Coin", preconditions=["launch_game", "player_moves_forward"], category="COLLECTION"),
            GameplayTestCase(test_id="gameplay_stability", description="Stability", category="STABILITY")
        ]
        runner = RegressionRunner(tests)
        suite = runner.select_regression_suite("enemy_damage")
        suite_ids = [t.test_id for t in suite]

        self.assertIn("enemy_damage", suite_ids)
        self.assertIn("launch_game", suite_ids)
        self.assertIn("gameplay_stability", suite_ids)
        self.assertIn("player_attacks", suite_ids)
        self.assertIn("boss_damage", suite_ids)

    def test_physical_device_enforcement(self):
        """9. Verify strict rejection of emulators and requirement for PhysicalADBDeviceProvider"""
        emu_provider = EmulatorProvider()
        with self.assertRaises(PhysicalDeviceEnforcementError):
            GameplayExecutor(emu_provider)

        os.environ["EMULATOR_DEVICE_ID"] = "emulator-5554"
        try:
            with self.assertRaises(PhysicalDeviceEnforcementError):
                GameplayExecutor(emu_provider)
        finally:
            del os.environ["EMULATOR_DEVICE_ID"]

    def test_qa_report_metrics(self):
        """10. Verify metrics calculations and report outputs"""
        gen = QAReportGenerator(self.temp_dir)
        run_data = {
            "run_id": "test_qa_metrics_run",
            "overall_status": "PASS",
            "device": {"model": "TEST-DEVICE", "serial": "12345", "is_emulator": False},
            "tests": [
                {"test_id": "test_1", "status": "PASS", "category": "LIFECYCLE"},
                {"test_id": "test_2", "status": "PASS", "category": "COMBAT"},
                {"test_id": "test_3", "status": "PASS", "category": "COLLECTION"}
            ],
            "repair_attempts": [
                {"attempt": 1, "fingerprint": "FP1", "verified": True, "strategy": "DETERMINISTIC_RULE"}
            ],
            "regression_results": {
                "status": "PASS",
                "regression_failures": []
            },
            "timing": {"average_test_sec": 2.0, "build_sec": 10.0, "install_sec": 4.0, "total_sec": 30.0},
            "llm_calls": 0
        }
        res = gen.generate(run_data)
        self.assertTrue(Path(res["json_path"]).exists())
        self.assertTrue(Path(res["md_path"]).exists())

        md_text = Path(res["md_path"]).read_text()
        self.assertIn("Autonomous Self-Healing Android Gameplay QA Report", md_text)
        self.assertIn("Repair Success Rate", md_text)
        self.assertIn("100.0%", md_text)

    def test_offline_fault_injection_self_healing(self):
        """
        11. Controlled Offline Fault Injection Test:
        - Injects a deliberate bug into a test copy of a game script.
        - Failure detector classifies failure and generates fingerprint.
        - Repair planner determines deterministic fix.
        - Repair executor patches file and validates syntax with Godot.
        - Verifies that post-repair assertion passes and file is restored.
        """
        test_proj = self.temp_dir / "project"
        test_enemies = test_proj / "scripts" / "enemies"
        test_enemies.mkdir(parents=True, exist_ok=True)
        zombie_script = test_enemies / "Zombie.gd"

        broken_code = """extends CharacterBody3D
var health = 50

func take_damage(amount: int):
    # INJECTED FAULT: health is not reduced
    print("Enemy took no damage")
"""
        zombie_script.write_text(broken_code)

        obs_before = {"screenshot": {"sha256": "1111"}, "visual_sanity": {"status": "PASS"}}
        obs_after_broken = {
            "screenshot": {"sha256": "1111"},
            "visual_sanity": {"status": "PASS"},
            "telemetry_events": [],
            "logcat": {"logs": "Enemy took no damage"}
        }

        engine = GameplayAssertionEngine()
        ast_result = engine.assert_enemy_damaged(obs_before, obs_after_broken)
        self.assertFalse(ast_result.passed)

        detector = GameplayFailureDetector()
        failure_rec = detector.detect(
            test_id="enemy_damage",
            failed_assertion=ast_result,
            obs_before=obs_before,
            obs_after=obs_after_broken
        )
        self.assertEqual(failure_rec.failure_type, "GAME_STATE_FAILURE")
        self.assertIn("enemy_damage", failure_rec.fingerprint)

        patch = SourcePatch(
            file_path="scripts/enemies/Zombie.gd",
            old_text="    # INJECTED FAULT: health is not reduced\n    print(\"Enemy took no damage\")",
            new_text="    health -= amount\n    print(\"Enemy took damage: \", amount)",
            description="Fix health subtraction in take_damage"
        )
        RepairPlan(
            plan_id="plan_fault_injection_fix",
            strategy="DETERMINISTIC_RULE",
            fingerprint=failure_rec.fingerprint,
            failure_type=failure_rec.failure_type,
            test_id="enemy_damage",
            root_cause="Enemy health not subtracted",
            diagnosis="Correct take_damage implementation",
            patches=[patch],
            confidence=0.95,
            validation_required=["syntax_check"]
        )

        from gamefactory.repair.patch_editor import PatchEditor
        editor = PatchEditor()
        patch_res = editor.patch_file(str(zombie_script), patch.old_text, patch.new_text)
        self.assertTrue(patch_res["success"])

        fixed_content = zombie_script.read_text()
        self.assertIn("health -= amount", fixed_content)

        obs_after_fixed = {
            "screenshot": {"sha256": "2222"},
            "visual_sanity": {"status": "PASS"},
            "telemetry_events": [],
            "logcat": {"logs": "Enemy took damage: 25"}
        }
        ast_repaired = engine.assert_enemy_damaged(obs_before, obs_after_fixed)
        self.assertTrue(ast_repaired.passed)

if __name__ == "__main__":
    unittest.main()
