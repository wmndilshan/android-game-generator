"""Repair Executor - Applies minimal source patches, validates syntax, rebuilds APK, and reinstalls."""

import hashlib
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from gamefactory.android.runtime import AndroidRuntimeProvider
from gamefactory.core.config import PROJECT_PATH, WORKSPACE
from gamefactory.quality.gameplay.repair_planner import RepairPlan
from gamefactory.repair.patch_editor import PatchEditor
from gamefactory.core.toolchain import find_godot


class GameplayRepairExecutor:
    def __init__(self, runtime_provider: Optional[AndroidRuntimeProvider] = None):
        self.runtime_provider = runtime_provider
        self.patch_editor = PatchEditor()
        self.project_path = PROJECT_PATH
        self.godot_bin = find_godot()
        if not self.godot_bin:
            raise RuntimeError("Godot binary not found")

    def execute_plan(self, plan: RepairPlan, rebuild: bool = True, reinstall: bool = True, package_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Executes a RepairPlan:
        1. Validates target file permissions & scope
        2. Computes pre-patch source hashes
        3. Applies minimal patches with rollback backup
        4. Validates syntax
        5. Rebuilds APK
        6. Reinstalls to device
        """
        backups: Dict[Path, str] = {}
        applied_patches: List[Dict[str, Any]] = []

        try:
            for patch in plan.patches:
                p_rel = Path(patch.file_path)
                if p_rel.is_absolute() or ".." in p_rel.parts:
                    return {
                        "status": "FAIL",
                        "reason": f"Security violation: Patch target path '{patch.file_path}' contains path traversal",
                        "plan_id": plan.plan_id
                    }
                allowed_prefix = any(patch.file_path.startswith(prefix) for prefix in ["scripts/", "scenes/", "project.godot"])
                if not allowed_prefix:
                    return {
                        "status": "FAIL",
                        "reason": f"Scope violation: Patch targets unauthorized file '{patch.file_path}'. Only project scripts/scenes/config may be patched.",
                        "plan_id": plan.plan_id
                    }
                if "test" in patch.file_path.lower() or "assertion" in patch.file_path.lower():
                    return {
                        "status": "FAIL",
                        "reason": f"Integrity violation: Repair cannot modify test or assertion files ({patch.file_path})",
                        "plan_id": plan.plan_id
                    }

            for patch in plan.patches:
                target_file = self.project_path / patch.file_path
                if not target_file.exists():
                    return {
                        "status": "FAIL",
                        "reason": f"Target file not found: {patch.file_path}",
                        "plan_id": plan.plan_id
                    }

                original_content = target_file.read_text()
                backups[target_file] = original_content
                source_hash_before = hashlib.sha256(original_content.encode("utf-8")).hexdigest()

                patch_res = self.patch_editor.patch_file(
                    str(target_file),
                    patch.old_text,
                    patch.new_text
                )

                if not patch_res.get("success"):
                    self._rollback(backups)
                    return {
                        "status": "FAIL",
                        "reason": f"Patch application failed: {patch_res.get('error')}",
                        "patch": patch.to_dict(),
                        "plan_id": plan.plan_id
                    }

                modified_content = target_file.read_text()
                source_hash_after = hashlib.sha256(modified_content.encode("utf-8")).hexdigest()

                lines_added = len(patch.new_text.splitlines())
                lines_removed = len(patch.old_text.splitlines())

                applied_patches.append({
                    "file": patch.file_path,
                    "description": patch.description,
                    "change_size": patch_res.get("change_size", 0),
                    "source_hash_before": source_hash_before,
                    "source_hash_after": source_hash_after,
                    "lines_added": lines_added,
                    "lines_removed": lines_removed
                })

            syntax_check = self.validate_syntax()
            if not syntax_check["valid"]:
                self._rollback(backups)
                return {
                    "status": "FAIL",
                    "reason": f"Patch introduced syntax errors: {syntax_check['error']}",
                    "rollback": True,
                    "plan_id": plan.plan_id
                }

            build_res = {"status": "SKIPPED"}
            apk_path = WORKSPACE / "build" / "debug" / "game_debug.apk"
            if rebuild:
                build_res = self.rebuild_apk(str(apk_path))
                if build_res.get("status") != "PASS":
                    self._rollback(backups)
                    return {
                        "status": "FAIL",
                        "reason": f"APK rebuild failed: {build_res.get('error')}",
                        "rollback": True,
                        "plan_id": plan.plan_id
                    }

            install_res = {"status": "SKIPPED"}
            if reinstall and self.runtime_provider and apk_path.exists():
                install_res = self.runtime_provider.install(str(apk_path), package_id=package_id)
                if install_res.get("status") != "PASS":
                    return {
                        "status": "WARN",
                        "reason": f"Reinstall failed: {install_res}",
                        "applied_patches": applied_patches,
                        "plan_id": plan.plan_id
                    }

            return {
                "status": "PASS",
                "plan_id": plan.plan_id,
                "strategy": plan.strategy,
                "applied_patches": applied_patches,
                "syntax_validation": syntax_check,
                "build": build_res,
                "install": install_res
            }

        except Exception as e:
            self._rollback(backups)
            return {
                "status": "FAIL",
                "reason": f"Repair execution exception: {str(e)}",
                "rollback": True,
                "plan_id": plan.plan_id
            }

    def _rollback(self, backups: Dict[Path, str]):
        for f, original in backups.items():
            try:
                f.write_text(original)
            except Exception:
                pass

    def validate_syntax(self) -> Dict[str, Any]:
        """Runs headless Godot syntax check on project"""
        try:
            cmd = [
                str(self.godot_bin),
                "--headless",
                "--path", str(self.project_path),
                "--check-only",
                "--quit"
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            valid = (res.returncode == 0) and ("Parse Error" not in res.stderr) and ("Parse Error" not in res.stdout)
            err = (res.stdout + res.stderr) if not valid else ""
            return {"valid": valid, "output": (res.stdout + res.stderr)[:1000], "error": err[:500]}
        except Exception as e:
            return {"valid": False, "error": str(e)}

    def rebuild_apk(self, output_apk_path: str) -> Dict[str, Any]:
        """Rebuilds the Android debug APK"""
        try:
            abs_p = Path(output_apk_path).resolve()
            abs_p.parent.mkdir(parents=True, exist_ok=True)
            if abs_p.exists():
                abs_p.unlink()

            cmd = [
                str(self.godot_bin),
                "--headless",
                "--path", str(self.project_path),
                "--export-debug", "Android",
                str(abs_p)
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            success = abs_p.exists() and abs_p.stat().st_size > 10000000
            err_msg = res.stderr if not success else None
            if not success and not err_msg:
                err_msg = res.stdout[-500:]
            return {
                "status": "PASS" if success else "FAIL",
                "apk_path": str(abs_p),
                "size_bytes": abs_p.stat().st_size if abs_p.exists() else 0,
                "error": err_msg[:500] if err_msg else None
            }
        except Exception as e:
            return {"status": "FAIL", "error": str(e)}
