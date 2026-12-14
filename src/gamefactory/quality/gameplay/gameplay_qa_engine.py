"""Gameplay QA Engine - Master Autonomous Self-Healing Android Gameplay QA Loop."""

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from gamefactory.android.runtime import AndroidRuntimeProvider, PhysicalADBDeviceProvider
from gamefactory.core.config import PROJECT_PATH, WORKSPACE
from gamefactory.quality.gameplay.failure_detector import FailureRecord, GameplayFailureDetector
from gamefactory.quality.gameplay.failure_evidence import EvidenceBundleManager
from gamefactory.quality.gameplay.gameplay_assertions import GameplayAssertionEngine
from gamefactory.quality.gameplay.gameplay_executor import GameplayExecutor, PhysicalDeviceEnforcementError
from gamefactory.quality.gameplay.gameplay_observer import GameplayObserver
from gamefactory.quality.gameplay.gameplay_test_generator import GameplayTestCase, GameplayTestGenerator
from gamefactory.quality.gameplay.qa_report import QAReportGenerator
from gamefactory.quality.gameplay.regression_runner import RegressionRunner
from gamefactory.quality.gameplay.repair_executor import GameplayRepairExecutor
from gamefactory.quality.gameplay.repair_planner import GameplayRepairPlanner
from gamefactory.repair.repair_memory import RepairMemory


class AutonomousGameplayQAEngine:
    def __init__(
        self,
        run_id: Optional[str] = None,
        runtime_provider: Optional[AndroidRuntimeProvider] = None,
        max_repair_attempts: int = 3,
        enable_repair: bool = True,
        enable_llm: bool = True,
        project_dir: Optional[Path] = None
    ):
        self.run_id = run_id or f"qa_run_{int(time.time())}"
        self.max_repair_attempts = max_repair_attempts
        self.enable_repair = enable_repair
        self.enable_llm = enable_llm
        self.project_dir = project_dir or PROJECT_PATH

        self.evidence_dir = WORKSPACE / "build" / "qa_evidence" / self.run_id
        self.reports_dir = WORKSPACE / "build" / "reports"
        self.evidence_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)

        self.runtime_provider = runtime_provider or PhysicalADBDeviceProvider()
        self.assertion_engine = GameplayAssertionEngine()
        self.failure_detector = GameplayFailureDetector(project_dir=self.project_dir)
        self.evidence_manager = EvidenceBundleManager(self.evidence_dir)
        self.repair_memory = RepairMemory()
        self.repair_planner = GameplayRepairPlanner(self.repair_memory, enable_llm=self.enable_llm, project_dir=self.project_dir)
        self.repair_executor = GameplayRepairExecutor(self.runtime_provider)
        self.repair_executor.project_path = self.project_dir
        self.report_generator = QAReportGenerator(self.reports_dir)

    def run_qa(
        self,
        game_ir: Dict[str, Any],
        apk_path: str,
        package_id: str = "com.example.game",
        target_test_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Executes the autonomous QA loop on the physical Android device.
        """
        start_time = time.time()
        timing = {"start": start_time}

        try:
            executor = GameplayExecutor(self.runtime_provider)
        except PhysicalDeviceEnforcementError as e:
            return {
                "run_id": self.run_id,
                "overall_status": "BLOCKED",
                "reason": f"BLOCKED_BY_ENVIRONMENT - {str(e)}",
                "device": self.runtime_provider.detect() if hasattr(self.runtime_provider, "detect") else {},
                "tests": []
            }

        device_detection = self.runtime_provider.detect()
        selected_device = device_detection.get("selected_device", {})

        observer = GameplayObserver(self.runtime_provider, self.evidence_dir)

        test_gen = GameplayTestGenerator()
        all_tests = test_gen.generate_from_game_ir(game_ir)

        if target_test_id:
            tests_to_run = [t for t in all_tests if t.test_id == target_test_id]
            if not tests_to_run:
                tests_to_run = all_tests
        else:
            tests_to_run = all_tests

        regression_runner = RegressionRunner(all_tests)

        p_apk = Path(apk_path)
        apk_hash = hashlib.sha256(p_apk.read_bytes()).hexdigest() if p_apk.exists() else "N/A"
        apk_info = {
            "path": str(p_apk),
            "size_bytes": p_apk.stat().st_size if p_apk.exists() else 0,
            "exists": p_apk.exists(),
            "sha256": apk_hash,
            "build_id": f"build_{self.run_id}"
        }

        t_install_start = time.time()
        install_res = self.runtime_provider.install(str(p_apk), package_id=package_id)
        timing["install_sec"] = time.time() - t_install_start

        if install_res.get("status") != "PASS":
            return {
                "run_id": self.run_id,
                "overall_status": "FAIL",
                "reason": f"Physical device APK installation failed: {install_res}",
                "device": selected_device,
                "tests": []
            }

        self.runtime_provider.launch(package_id)
        time.sleep(4)

        executed_test_results: List[Dict[str, Any]] = []
        repair_attempts_log: List[Dict[str, Any]] = []
        regression_summary = {}

        for test in tests_to_run:
            test_res = self._run_single_test(test, executor, observer, apk_info, selected_device)
            executed_test_results.append(test_res)

            if test_res.get("status") == "FAIL" and self.enable_repair:
                repair_outcome = self._attempt_self_healing(
                    test=test,
                    test_result=test_res,
                    executor=executor,
                    observer=observer,
                    regression_runner=regression_runner,
                    apk_info=apk_info,
                    selected_device=selected_device,
                    package_id=package_id
                )
                repair_attempts_log.extend(repair_outcome["attempts"])
                if repair_outcome["verified"]:
                    test_res["status"] = "PASS"
                    test_res["assertion_evidence"] = f"Self-healed via {repair_outcome['strategy']}"
                    regression_summary = repair_outcome.get("regression_summary", {})

        total_runtime = time.time() - start_time
        timing["total_sec"] = total_runtime
        timing["average_test_sec"] = (total_runtime / len(tests_to_run)) if tests_to_run else 0

        all_passed = all(t.get("status") == "PASS" for t in executed_test_results)
        any_failed = any(t.get("status") == "FAIL" for t in executed_test_results)
        overall_status = "PASS" if all_passed and len(executed_test_results) > 0 else "FAIL" if any_failed else "NOT_RUN"

        run_data = {
            "run_id": self.run_id,
            "timestamp": time.time(),
            "overall_status": overall_status,
            "device": selected_device,
            "apk": apk_info,
            "tests": executed_test_results,
            "repair_attempts": repair_attempts_log,
            "regression_results": regression_summary,
            "timing": timing,
            "llm_calls": 0
        }

        reports = self.report_generator.generate(run_data)
        run_data["reports"] = reports
        return run_data

    def _run_single_test(
        self,
        test: GameplayTestCase,
        executor: GameplayExecutor,
        observer: GameplayObserver,
        apk_info: Dict[str, Any],
        device_info: Dict[str, Any]
    ) -> Dict[str, Any]:
        t0 = time.time()

        obs_before = observer.observe(test.test_id, phase="before")

        action_results = []
        for act in test.actions:
            res = executor.execute_action(act.get("action", "wait"), act.get("params", {}))
            action_results.append(res)
            time.sleep(0.5)

        obs_after = observer.observe(test.test_id, phase="after")

        primary_assertion_name = test.assertions[0] if test.assertions else "assert_no_crash"
        assertion_res = self.assertion_engine.evaluate(primary_assertion_name, obs_before, obs_after)

        if assertion_res.passed and len(test.assertions) > 1:
            for sec_name in test.assertions[1:]:
                sec_res = self.assertion_engine.evaluate(sec_name, obs_before, obs_after)
                if not sec_res.passed:
                    assertion_res = sec_res
                    break

        timing = {"duration_sec": time.time() - t0}
        failure_record = None
        if not assertion_res.passed:
            failure_record = self.failure_detector.detect(
                test_id=test.test_id,
                failed_assertion=assertion_res,
                obs_before=obs_before,
                obs_after=obs_after
            )

        evidence_files = self.evidence_manager.create_bundle(
            test_id=test.test_id,
            device_info=device_info,
            apk_info=apk_info,
            actions=test.actions,
            obs_before=obs_before,
            obs_after=obs_after,
            assertion_result=assertion_res.to_dict(),
            timing=timing,
            failure_record=failure_record.to_dict() if failure_record else None
        )

        return {
            "test_id": test.test_id,
            "category": test.category,
            "status": "PASS" if assertion_res.passed else "FAIL",
            "expected": test.expected_state,
            "assertion_name": assertion_res.name,
            "assertion_evidence": assertion_res.evidence,
            "reason": assertion_res.reason,
            "failure_record": failure_record.to_dict() if failure_record else None,
            "evidence_files": evidence_files,
            "duration_sec": timing["duration_sec"]
        }

    def _attempt_self_healing(
        self,
        test: GameplayTestCase,
        test_result: Dict[str, Any],
        executor: GameplayExecutor,
        observer: GameplayObserver,
        regression_runner: RegressionRunner,
        apk_info: Dict[str, Any],
        selected_device: Dict[str, Any],
        package_id: str
    ) -> Dict[str, Any]:
        """
        Executes bounded repair loop (max 3 attempts):
        diagnosis -> minimal patch -> syntax check -> rebuild APK -> reinstall -> rerun test -> regression
        """
        failure_data = test_result.get("failure_record", {})
        failure = FailureRecord(**failure_data)

        attempts = []
        verified = False
        strategy_used = "NONE"
        regression_summary = {}

        for attempt_idx in range(1, self.max_repair_attempts + 1):
            plan = self.repair_planner.create_repair_plan(failure, attempt_index=attempt_idx)
            if not plan:
                attempts.append({
                    "attempt": attempt_idx,
                    "status": "FAIL",
                    "reason": "No viable repair plan generated",
                    "verified": False
                })
                break

            exec_res = self.repair_executor.execute_plan(plan, rebuild=True, reinstall=True, package_id=package_id)
            if exec_res.get("status") != "PASS":
                attempts.append({
                    "attempt": attempt_idx,
                    "plan_id": plan.plan_id,
                    "strategy": plan.strategy,
                    "status": "FAIL",
                    "reason": exec_res.get("reason"),
                    "verified": False
                })
                continue

            time.sleep(3)
            self.runtime_provider.launch(package_id)
            time.sleep(3)
            rerun_res = self._run_single_test(test, executor, observer, apk_info, selected_device)

            if rerun_res.get("status") == "PASS":
                reg_suite = regression_runner.select_regression_suite(test.test_id)
                reg_results = [rerun_res]
                for reg_test in reg_suite:
                    if reg_test.test_id != test.test_id:
                        r_res = self._run_single_test(reg_test, executor, observer, apk_info, selected_device)
                        reg_results.append(r_res)

                regression_summary = regression_runner.evaluate_regression_results(reg_results, test.test_id)

                if regression_summary.get("status") == "PASS":
                    verified = True
                    strategy_used = plan.strategy

                    self.repair_memory.record(
                        fingerprint=plan.fingerprint,
                        error_class=plan.failure_type,
                        file_path=plan.patches[0].file_path if plan.patches else "",
                        diagnosis=plan.diagnosis,
                        patch=json.dumps([p.to_dict() for p in plan.patches]),
                        result="Verified PASS after physical re-execution and regression testing",
                        success=True
                    )

                    attempts.append({
                        "attempt": attempt_idx,
                        "plan_id": plan.plan_id,
                        "strategy": plan.strategy,
                        "files_modified": [p.file_path for p in plan.patches],
                        "status": "PASS",
                        "verified": True
                    })
                    break
                else:
                    attempts.append({
                        "attempt": attempt_idx,
                        "plan_id": plan.plan_id,
                        "strategy": plan.strategy,
                        "status": "FAIL",
                        "reason": f"Regression failure: {regression_summary.get('regression_failures')}",
                        "verified": False
                    })
            else:
                attempts.append({
                    "attempt": attempt_idx,
                    "plan_id": plan.plan_id,
                    "strategy": plan.strategy,
                    "status": "FAIL",
                    "reason": "Rerun of failed test still failed",
                    "verified": False
                })

        return {
            "verified": verified,
            "strategy": strategy_used,
            "attempts": attempts,
            "regression_summary": regression_summary
        }
