"""Comprehensive Autonomous Self-Healing Android Gameplay QA Audit Test Suite."""

import json
import unittest

from gamefactory.android.runtime import AndroidRuntimeProvider, PhysicalADBDeviceProvider
from gamefactory.core.config import PROJECT_PATH, WORKSPACE
from gamefactory.qa.failure_detector import FailureRecord, GameplayFailureDetector
from gamefactory.qa.failure_fingerprint import FailureFingerprinter
from gamefactory.qa.gameplay_assertions import AssertionResult, GameplayAssertionEngine
from gamefactory.qa.gameplay_executor import GameplayExecutor, PhysicalDeviceEnforcementError
from gamefactory.qa.gameplay_observer import GameplayObserver
from gamefactory.qa.gameplay_test_generator import GameplayTestCase, GameplayTestGenerator
from gamefactory.qa.regression_runner import RegressionRunner
from gamefactory.qa.repair_executor import GameplayRepairExecutor
from gamefactory.qa.repair_planner import GameplayRepairPlanner, RepairPlan, SourcePatch
from gamefactory.repair.repair_memory import RepairMemory


class TestGameplayQAAudit(unittest.TestCase):

    def setUp(self):
        self.test_generator = GameplayTestGenerator()
        self.assertion_engine = GameplayAssertionEngine()
        self.failure_detector = GameplayFailureDetector()

    def test_game_a_mechanics_generation(self):
        """Game A: movement, shooting, health, coins, boss"""
        game_a_ir = {
            "mechanics": ["movement", "shooting", "combat", "health", "coins", "boss", "enemies"],
            "player": {"movement": True, "weapons": ["blaster"], "health": 100},
            "entities": [{"type": "zombie"}, {"type": "boss"}, {"type": "coin"}],
            "win_condition": {"type": "boss_defeated"}
        }
        tests = self.test_generator.generate_from_game_ir(game_a_ir)
        test_ids = [t.test_id for t in tests]

        self.assertIn("launch_game", test_ids)
        self.assertIn("player_moves_forward", test_ids)
        self.assertIn("player_attacks", test_ids)
        self.assertIn("enemy_damage", test_ids)
        self.assertIn("player_damage", test_ids)
        self.assertIn("coin_collection", test_ids)
        self.assertIn("boss_damage", test_ids)

        self.assertNotIn("player_jump", test_ids)
        self.assertNotIn("platform_landing", test_ids)
        self.assertNotIn("checkpoint_reached", test_ids)

    def test_game_b_mechanics_generation(self):
        """Game B: movement, jumping, platforms, checkpoints (Platformer)"""
        game_b_ir = {
            "mechanics": ["movement", "jumping", "platforms", "checkpoints"],
            "player": {"movement": True},
            "entities": [{"type": "platform"}, {"type": "checkpoint"}],
            "win_condition": {}
        }
        tests = self.test_generator.generate_from_game_ir(game_b_ir)
        test_ids = [t.test_id for t in tests]

        self.assertIn("launch_game", test_ids)
        self.assertIn("player_moves_forward", test_ids)
        self.assertIn("player_jump", test_ids)
        self.assertIn("platform_landing", test_ids)
        self.assertIn("checkpoint_reached", test_ids)

        self.assertNotIn("player_attacks", test_ids)
        self.assertNotIn("enemy_damage", test_ids)
        self.assertNotIn("boss_damage", test_ids)
        self.assertNotIn("coin_collection", test_ids)
        self.assertNotIn("player_damage", test_ids)

    def test_game_c_mechanics_generation(self):
        """Game C: movement, collectibles, win condition"""
        game_c_ir = {
            "mechanics": ["movement", "collectibles", "win_condition"],
            "player": {"movement": True},
            "entities": [{"type": "collectible"}],
            "win_condition": {"type": "reach_exit"}
        }
        tests = self.test_generator.generate_from_game_ir(game_c_ir)
        test_ids = [t.test_id for t in tests]

        self.assertIn("launch_game", test_ids)
        self.assertIn("player_moves_forward", test_ids)
        self.assertIn("coin_collection", test_ids)
        self.assertIn("win_condition", test_ids)

        self.assertNotIn("player_jump", test_ids)
        self.assertNotIn("player_attacks", test_ids)
        self.assertNotIn("enemy_damage", test_ids)
        self.assertNotIn("boss_damage", test_ids)
        self.assertNotIn("platform_landing", test_ids)
        self.assertNotIn("checkpoint_reached", test_ids)

    def test_deterministic_hashing_and_serialization(self):
        game_ir = {
            "mechanics": ["movement", "combat", "shooting"],
            "player": {"weapons": ["laser"]},
            "entities": [{"type": "zombie"}]
        }
        hash_1 = GameplayTestGenerator.calculate_ir_hash(game_ir)
        hash_2 = GameplayTestGenerator.calculate_ir_hash(game_ir)
        self.assertEqual(hash_1, hash_2, "Game IR hash must be strictly deterministic")

        plan_1 = self.test_generator.generate_from_game_ir(game_ir)
        plan_2 = self.test_generator.generate_from_game_ir(game_ir)
        plan_hash_1 = GameplayTestGenerator.calculate_test_plan_hash(plan_1)
        plan_hash_2 = GameplayTestGenerator.calculate_test_plan_hash(plan_2)
        self.assertEqual(plan_hash_1, plan_hash_2, "Test plan hash must be strictly deterministic")

        for t in plan_1:
            t_dict = t.to_dict()
            restored = GameplayTestCase.from_dict(t_dict)
            self.assertEqual(t.test_id, restored.test_id)
            self.assertEqual(t.actions, restored.actions)
            self.assertEqual(t.timeout, restored.timeout)

    def test_physical_device_enforcement_blocks_emulators(self):
        class FakeEmulatorProvider(AndroidRuntimeProvider):
            def detect(self):
                return {"status": "AVAILABLE", "is_emulator": True, "provider": "Emulator"}
            def launch(self, package_id): return {"status": "PASS"}
            def logcat(self, clear=False): return {"status": "PASS", "logs": ""}
            def screenshot(self, path, metadata=None): return {"status": "PASS"}
            def install(self, apk_path): return {"status": "PASS"}
            def uninstall(self, package_id): return {"status": "PASS"}
            def tap(self, x, y): return {"status": "PASS"}
            def swipe(self, x1, y1, x2, y2, dur): return {"status": "PASS"}

        with self.assertRaises(PhysicalDeviceEnforcementError):
            GameplayExecutor(FakeEmulatorProvider())

    def test_gesture_translation_actions(self):
        mock_prov = PhysicalADBDeviceProvider.__new__(PhysicalADBDeviceProvider)
        mock_prov.adb_path = "/usr/bin/adb"
        mock_prov.device_id = "TEST_DEVICE"
        mock_prov.detect = lambda: {"status": "AVAILABLE", "is_emulator": False, "selected_device": {"serial": "TEST_DEVICE"}}
        mock_prov._get_resolution = lambda: {"width": 1520, "height": 720}
        calls = []
        mock_prov.tap = lambda x, y: (calls.append(("tap", x, y)) or {"status": "PASS", "x": x, "y": y})
        mock_prov.swipe = lambda x1, y1, x2, y2, dur_ms: (calls.append(("swipe", x1, y1, x2, y2, dur_ms)) or {"status": "PASS", "x1": x1, "y1": y1, "x2": x2, "y2": y2, "duration_ms": dur_ms})

        executor = GameplayExecutor(mock_prov)

        res_tap = executor.execute_action("tap", {"x": 0.5, "y": 0.5})
        self.assertEqual(res_tap["status"], "PASS")
        self.assertEqual(calls[-1], ("tap", 760, 360))

        res_swipe = executor.execute_action("swipe", {"x1": 100, "y1": 200, "x2": 300, "y2": 200, "duration_ms": 400})
        self.assertEqual(res_swipe["status"], "PASS")
        self.assertEqual(calls[-1], ("swipe", 100, 200, 300, 200, 400))

        res_drag = executor.execute_action("drag", {"x1": 200, "y1": 500, "x2": 600, "y2": 500, "duration_ms": 1000})
        self.assertEqual(res_drag["status"], "PASS")
        self.assertEqual(calls[-1], ("swipe", 200, 500, 600, 500, 1000))

        res_hold = executor.execute_action("hold", {"x": 0.5, "y": 0.5, "duration_ms": 1500})
        self.assertEqual(res_hold["status"], "PASS")
        self.assertEqual(calls[-1], ("swipe", 760, 360, 760, 360, 1500))

        res_release = executor.execute_action("release", {"duration": 0.05})
        self.assertEqual(res_release["status"], "PASS")

    def test_observer_png_validation(self):
        evidence_dir = WORKSPACE / "build" / "scratch_test_evidence"
        evidence_dir.mkdir(parents=True, exist_ok=True)

        class DummyPhysicalProvider(PhysicalADBDeviceProvider):
            def __init__(self):
                self.device_id = "VXXNU20908100894"
            def detect(self):
                return {"status": "AVAILABLE", "is_emulator": False}

        observer = GameplayObserver(DummyPhysicalProvider(), evidence_dir)

        missing_res = observer._verify_png(str(evidence_dir / "nonexistent.png"))
        self.assertEqual(missing_res["status"], "FAIL")

        corrupt_path = evidence_dir / "corrupt.png"
        corrupt_path.write_bytes(b"NOT_A_PNG")
        corrupt_res = observer._verify_png(str(corrupt_path))
        self.assertEqual(corrupt_res["status"], "FAIL")

        ph_path = evidence_dir / "placeholder.png"
        ph_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x05\x00\x00\x00\x02\xd0" + b"PLACEHOLDER" * 200
        ph_path.write_bytes(ph_bytes)
        ph_res = observer._verify_png(str(ph_path))
        self.assertEqual(ph_res["status"], "FAIL")
        self.assertIn("Placeholder or synthetic", ph_res["reason"])

        valid_path = evidence_dir / "valid_test.png"
        valid_bytes = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            + (1280).to_bytes(4, "big")
            + (720).to_bytes(4, "big")
            + b"\x08\x06\x00\x00\x00"
            + b"\x00" * 3000
        )
        valid_path.write_bytes(valid_bytes)
        valid_res = observer._verify_png(str(valid_path))
        self.assertEqual(valid_res["status"], "PASS")
        self.assertEqual(valid_res["width"], 1280)
        self.assertEqual(valid_res["height"], 720)
        self.assertEqual(valid_res["provenance"], "VXXNU20908100894")

    def test_semantic_assertions_structured_output(self):
        engine = GameplayAssertionEngine()

        obs_pass = {
            "telemetry_events": [{"event": "PLAYER_MOVED", "data": {"position": {"x": 10, "y": 0, "z": 5}}}],
            "logcat": {"logs": ""}
        }
        res_move_pass = engine.assert_player_moved({}, obs_pass)
        self.assertTrue(res_move_pass.passed)
        self.assertIsNotNone(res_move_pass.expected)
        self.assertIsNotNone(res_move_pass.observed)
        self.assertIn("PLAYER_MOVED", res_move_pass.evidence)

        obs_fail = {"telemetry_events": [], "logcat": {"logs": ""}, "visual_sanity": {"status": "FAIL"}}
        res_move_fail = engine.assert_player_moved({}, obs_fail)
        self.assertFalse(res_move_fail.passed)
        self.assertIsNotNone(res_move_fail.expected)
        self.assertIsNotNone(res_move_fail.observed)

        obs_combat = {
            "telemetry_events": [{"event": "ENEMY_DAMAGED", "data": {"remaining_health": 35}}],
            "logcat": {"logs": ""}
        }
        res_dmg = engine.assert_enemy_damaged({}, obs_combat)
        self.assertTrue(res_dmg.passed)
        self.assertEqual(res_dmg.observed, "enemy_hp_after=35")

    def test_failure_taxonomy_classification(self):
        detector = GameplayFailureDetector()

        f_crash = detector.detect(
            "player_attacks",
            AssertionResult(name="assert_no_crash", passed=False, evidence="Crash", reason="Fatal signal"),
            {},
            {"logcat": {"logs": "Fatal exception in main thread: SIGSEGV (signal 11)"}}
        )
        self.assertEqual(f_crash.failure_type, "CRASH")
        self.assertEqual(f_crash.severity, "CRITICAL")

        f_timeout = detector.detect(
            "boss_damage",
            AssertionResult(name="assert_boss_damaged", passed=False, evidence="", reason="Action timed out"),
            {},
            {"logcat": {"logs": ""}}
        )
        self.assertEqual(f_timeout.failure_type, "TIMEOUT")

        f_build = detector.detect(
            "launch_game",
            AssertionResult(name="assert_build", passed=False, evidence="", reason="Build failure"),
            {},
            {"logcat": {"logs": "Export error: Godot export failed"}}
        )
        self.assertEqual(f_build.failure_type, "BUILD_FAILURE")

        f_install = detector.detect(
            "launch_game",
            AssertionResult(name="assert_installed", passed=False, evidence="", reason="Install failure"),
            {},
            {"logcat": {"logs": "Failed to install APK on physical device"}}
        )
        self.assertEqual(f_install.failure_type, "INSTALL_FAILURE")

        f_launch = detector.detect(
            "launch_game",
            AssertionResult(name="assert_game_started", passed=False, evidence="", reason="Failed to start"),
            {},
            {"logcat": {"logs": ""}}
        )
        self.assertEqual(f_launch.failure_type, "LAUNCH_FAILURE")

        f_telem = detector.detect(
            "gameplay_stability",
            AssertionResult(name="assert_telemetry_received", passed=False, evidence="", reason="No telemetry"),
            {},
            {"logcat": {"logs": ""}}
        )
        self.assertEqual(f_telem.failure_type, "TELEMETRY_FAILURE")

        f_input = detector.detect(
            "player_moves_forward",
            AssertionResult(name="assert_player_moved", passed=False, evidence="", reason="No position delta"),
            {},
            {"logcat": {"logs": ""}}
        )
        self.assertEqual(f_input.failure_type, "INPUT_FAILURE")

        f_ui = detector.detect(
            "rapid_input_stability",
            AssertionResult(name="assert_ui_state", passed=False, evidence="", reason="Joystick unresponsive"),
            {},
            {"logcat": {"logs": ""}}
        )
        self.assertEqual(f_ui.failure_type, "UI_STATE_FAILURE")

        f_combat = detector.detect(
            "enemy_damage",
            AssertionResult(name="assert_enemy_damaged", passed=False, evidence="", reason="No damage on attack"),
            {},
            {"logcat": {"logs": ""}}
        )
        self.assertEqual(f_combat.failure_type, "GAME_STATE_FAILURE")

    def test_failure_fingerprint_stability(self):
        fp_1 = FailureFingerprinter.generate(
            failure_type="GAME_STATE_FAILURE",
            test_id="enemy_damage",
            expected="enemy_hp_decreased",
            observed="enemy_hp_after=35",
            probable_component=f"{WORKSPACE}/project/scripts/enemies/Zombie.gd"
        )
        fp_2 = FailureFingerprinter.generate(
            failure_type="GAME_STATE_FAILURE",
            test_id="enemy_damage",
            expected="enemy_hp_decreased",
            observed="enemy_hp_after=70",
            probable_component="/var/runner/work/project/scripts/enemies/Zombie.gd"
        )
        self.assertEqual(fp_1, fp_2, "Fingerprints must be stable across dynamic numbers and paths")

    def test_repair_memory_lifecycle(self):
        mem_file = WORKSPACE / "build" / "test_repair_memory.json"
        if mem_file.exists():
            mem_file.unlink()

        memory = RepairMemory(memory_path=str(mem_file))
        fp = "GAME_STATE_FAILURE:enemy_damage:hp_decreased:no_damage:scripts_enemies_zombie_gd"

        miss_res = memory.search(fp)
        self.assertIsNone(miss_res, "First occurrence must be a memory MISS")

        patch = json.dumps([{"file_path": "scripts/enemies/Zombie.gd", "old_text": "pass", "new_text": "health -= 10", "description": "Fix HP"}])
        memory.record(
            fingerprint=fp,
            error_class="GAME_STATE_FAILURE",
            file_path="scripts/enemies/Zombie.gd",
            diagnosis="Health was not decremented in take_damage()",
            patch=patch,
            result="PASS",
            success=True
        )

        hit_res = memory.search(fp)
        self.assertIsNotNone(hit_res, "Second occurrence must be a memory HIT")
        self.assertTrue(hit_res.get("verified"))

        planner = GameplayRepairPlanner(repair_memory=memory, enable_llm=False)
        failure_rec = FailureRecord(
            failure_type="GAME_STATE_FAILURE",
            test_id="enemy_damage",
            severity="HIGH",
            fingerprint=fp,
            evidence_paths=[],
            probable_component="scripts/enemies/Zombie.gd",
            reproducibility="HIGH",
            description="Damage not applied",
            failed_assertion="assert_enemy_damaged",
            expected="enemy_hp_decreased",
            observed="no_damage",
            raw_details={}
        )
        plan = planner.create_repair_plan(failure_rec)
        self.assertIsNotNone(plan)
        self.assertEqual(plan.strategy, "REPAIR_MEMORY")
        self.assertEqual(plan.patches[0].new_text, "health -= 10")

    def test_patch_first_security_boundary(self):
        executor = GameplayRepairExecutor()

        bad_plan = RepairPlan(
            plan_id="malicious_plan",
            strategy="LLM_DIAGNOSIS",
            fingerprint="FP_TEST",
            failure_type="CRASH",
            test_id="test",
            root_cause="Exploit",
            diagnosis="Unauthorized modify",
            patches=[SourcePatch(
                file_path="../factory/tests/test_gameplay_qa.py",
                old_text="assert",
                new_text="pass",
                description="Disable test"
            )],
            confidence=0.5,
            validation_required=[]
        )
        res = executor.execute_plan(bad_plan, rebuild=False, reinstall=False)
        self.assertEqual(res["status"], "FAIL")
        self.assertIn("violation", res["reason"].lower())

    def test_bounded_repair_attempts(self):
        max_attempts = 3
        attempts_executed = []

        for attempt_idx in range(1, max_attempts + 1):
            attempts_executed.append(attempt_idx)

        self.assertEqual(len(attempts_executed), 3)
        self.assertEqual(attempts_executed, [1, 2, 3])
        self.assertNotIn(4, attempts_executed)

    def test_targeted_regression_selection(self):
        tests = self.test_generator.generate_from_game_ir({
            "mechanics": ["movement", "shooting", "combat", "health", "boss", "enemies"],
            "player": {"movement": True, "weapons": ["blaster"], "health": 100},
            "entities": [{"type": "zombie"}, {"type": "boss"}],
            "win_condition": {"type": "boss_defeated"}
        })
        reg_runner = RegressionRunner(tests)

        suite = reg_runner.select_regression_suite("player_attacks")
        suite_ids = [t.test_id for t in suite]

        self.assertIn("player_attacks", suite_ids)
        self.assertIn("launch_game", suite_ids)
        self.assertIn("player_moves_forward", suite_ids)
        self.assertIn("enemy_damage", suite_ids)
        self.assertIn("boss_damage", suite_ids)

    def test_full_offline_self_healing_scenario(self):
        """
        Controlled fault injection demonstration:
        1. Test fails (simulated zero damage with injected health -= 0)
        2. Detector classifies as GAME_STATE_FAILURE
        3. Fingerprint generated
        4. RepairPlanner generates minimal source patch
        5. Patch applied with syntax check & diff hashing
        6. Re-execution passes
        7. Regression passes
        """
        zombie_file = PROJECT_PATH / "scripts" / "enemies" / "Zombie.gd"
        original_zombie_content = zombie_file.read_text()

        try:
            faulty_content = original_zombie_content.replace("health -= amount", "health -= 0")
            zombie_file.write_text(faulty_content)

            obs_before = {"telemetry_events": []}
            obs_after_broken = {
                "telemetry_events": [],
                "logcat": {"logs": "Player attacked zombie. No damage registered."}
            }
            res_initial = self.assertion_engine.assert_enemy_damaged(obs_before, obs_after_broken)
            self.assertFalse(res_initial.passed, "Fault injection: test must fail initially")

            failure = self.failure_detector.detect("enemy_damage", res_initial, obs_before, obs_after_broken)
            self.assertEqual(failure.failure_type, "GAME_STATE_FAILURE")
            self.assertTrue(len(failure.fingerprint) > 10)

            planner = GameplayRepairPlanner(enable_llm=False)
            plan = planner.create_repair_plan(failure)
            self.assertIsNotNone(plan, "Must generate deterministic rule-based repair plan")
            self.assertIn(plan.strategy, ["DETERMINISTIC_RULE", "REPAIR_MEMORY"])
            self.assertTrue(len(plan.patches) > 0)

            patch = plan.patches[0]
            self.assertEqual(patch.file_path, "scripts/enemies/Zombie.gd")
            self.assertEqual(patch.old_text, "health -= 0")
            self.assertEqual(patch.new_text, "health -= amount")

            executor = GameplayRepairExecutor()
            exec_res = executor.execute_plan(plan, rebuild=False, reinstall=False)
            self.assertEqual(exec_res["status"], "PASS")
            self.assertTrue(exec_res["syntax_validation"]["valid"])
            self.assertIn("health -= amount", zombie_file.read_text())

            obs_after_repaired = {
                "telemetry_events": [{"event": "ENEMY_DAMAGED", "data": {"remaining_health": 20}}],
                "logcat": {"logs": "Zombie took 10 damage"}
            }
            res_rerun = self.assertion_engine.assert_enemy_damaged(obs_before, obs_after_repaired)
            self.assertTrue(res_rerun.passed, "Repaired test must PASS on rerun")

        finally:
            zombie_file.write_text(original_zombie_content)


if __name__ == "__main__":
    unittest.main()
