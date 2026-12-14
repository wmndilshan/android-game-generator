"""Regression Runner - Selects and evaluates regression test suites after repairs."""

from typing import Any, Dict, List

from gamefactory.quality.gameplay.gameplay_test_generator import GameplayTestCase


class RegressionRunner:
    def __init__(self, all_tests: List[GameplayTestCase]):
        self.all_tests = {t.test_id: t for t in all_tests}

    def select_regression_suite(self, repaired_test_id: str) -> List[GameplayTestCase]:
        """
        Builds a focused regression suite:
        1. Repaired test
        2. Dependent tests (preconditions matching repaired test)
        3. Smoke lifecycle & stability tests
        4. Category siblings
        """
        suite_ids = set()

        if repaired_test_id in self.all_tests:
            suite_ids.add(repaired_test_id)

        for tid in ["launch_game", "player_moves_forward", "gameplay_stability"]:
            if tid in self.all_tests:
                suite_ids.add(tid)

        for tid, t in self.all_tests.items():
            if repaired_test_id in t.preconditions:
                suite_ids.add(tid)

        repaired_test = self.all_tests.get(repaired_test_id)
        if repaired_test:
            cat = repaired_test.category
            for tid, t in self.all_tests.items():
                if t.category == cat:
                    suite_ids.add(tid)

        ordered: List[GameplayTestCase] = []
        visited = set()

        def visit(tid: str):
            if tid in visited or tid not in self.all_tests:
                return
            t = self.all_tests[tid]
            for p in t.preconditions:
                if p in suite_ids:
                    visit(p)
            visited.add(tid)
            ordered.append(t)

        for tid in suite_ids:
            visit(tid)

        return ordered

    def evaluate_regression_results(self, results: List[Dict[str, Any]], repaired_test_id: str) -> Dict[str, Any]:
        passed = [r for r in results if r.get("status") == "PASS"]
        failed = [r for r in results if r.get("status") == "FAIL"]
        repaired_result = next((r for r in results if r.get("test_id") == repaired_test_id), None)
        repaired_passed = bool(repaired_result and repaired_result.get("status") == "PASS")

        regression_failures = [r for r in failed if r.get("test_id") != repaired_test_id]

        status = "PASS" if len(failed) == 0 and repaired_passed else "FAIL"
        return {
            "status": status,
            "repaired_test_id": repaired_test_id,
            "repaired_test_passed": repaired_passed,
            "total_regression_tests": len(results),
            "passed_count": len(passed),
            "failed_count": len(failed),
            "regression_failures": [r.get("test_id") for r in regression_failures],
            "details": results
        }
