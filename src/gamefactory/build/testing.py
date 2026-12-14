from pathlib import Path

from gamefactory.core.config import BUILD_DIR, PROJECT_PATH
from gamefactory.build.godot import find_godot, run_godot

SCRIPT_ERROR_MARKERS = ("SCRIPT ERROR", "Parse Error", "ASSERT FAILED")


def collect_runtime_errors(log_path: str = str(BUILD_DIR / "logs" / "runtime.log")) -> dict:
    path = Path(log_path)
    if not path.exists():
        return {"errors": [], "count": 0, "status": "NOT_RUN", "reason": "Log file not found"}
    content = path.read_text()[:10000]
    errors = [line for line in content.splitlines() if "error" in line.lower()]
    return {
        "errors": errors,
        "count": len(errors),
        "log": content[:5000],
        "status": "FAIL" if errors else "PASS",
    }


def collect_build_errors(log_path: str = str(BUILD_DIR / "logs" / "build.log")) -> dict:
    return collect_runtime_errors(log_path)


def run_game_test(test_name: str, project_path: str = str(PROJECT_PATH), timeout: int = 60) -> dict:
    name = test_name if test_name.endswith(".gd") else f"{test_name}.gd"
    script = Path(project_path) / "tests" / name
    if not script.exists():
        return {"test": name, "status": "NOT_RUN", "reason": "Test script not found"}
    if not find_godot():
        return {"test": name, "status": "BLOCKED", "reason": "Godot binary not installed"}

    try:
        result = run_godot(
            ["--headless", "--path", project_path, "--script", f"res://tests/{name}"],
            timeout=timeout,
        )
    except Exception as e:
        return {"test": name, "status": "FAIL", "reason": str(e)}

    output = result.stdout + result.stderr
    failed = result.returncode != 0 or any(marker in output for marker in SCRIPT_ERROR_MARKERS)
    return {"test": name, "status": "FAIL" if failed else "PASS", "output": output[:3000]}


def run_all_tests(project_path: str = str(PROJECT_PATH)) -> dict:
    tests_dir = Path(project_path) / "tests"
    scripts = sorted(tests_dir.glob("*.gd")) if tests_dir.exists() else []
    if not scripts:
        return {"status": "NOT_RUN", "reason": "No test scripts found", "passed": 0, "failed": 0, "tests": []}

    results = [run_game_test(script.name, project_path) for script in scripts]
    counts = {status: sum(r["status"] == status for r in results) for status in ("PASS", "FAIL", "NOT_RUN", "BLOCKED")}

    if counts["FAIL"]:
        status = "FAIL"
    elif counts["BLOCKED"]:
        status = "BLOCKED"
    else:
        status = "PASS"

    return {
        "status": status,
        "passed": counts["PASS"],
        "failed": counts["FAIL"],
        "blocked": counts["BLOCKED"],
        "not_run": counts["NOT_RUN"],
        "tests": results,
    }
