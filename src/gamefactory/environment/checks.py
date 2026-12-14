"""
Environment Check - Failure-fast preflight checks
"""

import subprocess
from pathlib import Path
from typing import Any, Dict

from gamefactory.core.config import WORKSPACE
from gamefactory.core.toolchain import export_template_dirs, find_adb, find_godot, find_java, sdk_roots


class EnvironmentChecker:
    def __init__(self):
        self.checks = []
        self.workspace = WORKSPACE

    def check_godot(self) -> Dict[str, Any]:
        """Check Godot version"""
        found = find_godot()
        godot_bin = Path(found) if found else None

        if not godot_bin:
            return {
                "name": "godot",
                "status": "WARN",
                "message": "Godot binary not found, will attempt install",
                "blocking": False
            }

        try:
            result = subprocess.run([str(godot_bin), "--version"], capture_output=True, text=True, timeout=10)
            version = result.stdout.strip() + result.stderr.strip()
            return {
                "name": "godot",
                "status": "PASS",
                "message": f"Godot version: {version}",
                "version": version,
                "path": str(godot_bin),
                "blocking": False
            }
        except Exception as e:
            return {
                "name": "godot",
                "status": "WARN",
                "message": f"Error getting Godot version: {e}",
                "blocking": False
            }

    def check_java(self) -> Dict[str, Any]:
        """Check Java"""
        java_bin = find_java()

        if not java_bin:
            return {
                "name": "java",
                "status": "FAIL",
                "message": "Java not found",
                "blocking": False,
                "note": "Required for Android export"
            }

        try:
            result = subprocess.run([java_bin, "-version"], capture_output=True, text=True, timeout=10)
            version = result.stderr + result.stdout
            is_java_17_plus = "17" in version or "18" in version or "19" in version or "20" in version or "21" in version
            return {
                "name": "java",
                "status": "PASS" if is_java_17_plus else "WARN",
                "message": f"Java version: {version[:200]}",
                "path": java_bin,
                "is_java_17_plus": is_java_17_plus,
                "blocking": False,
                "note": "Java 17+ required for Android SDK"
            }
        except Exception as e:
            return {
                "name": "java",
                "status": "FAIL",
                "message": f"Error checking Java: {e}",
                "blocking": False
            }

    def check_android_sdk(self) -> Dict[str, Any]:
        """Check Android SDK"""
        sdk_paths = sdk_roots()

        sdk_path = None
        for p in sdk_paths:
            if p and p.exists() and (p / "platform-tools").exists():
                sdk_path = p
                break

        if not sdk_path:
            return {
                "name": "android_sdk",
                "status": "FAIL",
                "message": "Android SDK not found",
                "blocking": False,
                "note": "Required for Android APK export"
            }

        has_platform_tools = (sdk_path / "platform-tools" / "adb").exists()
        has_build_tools = any((sdk_path / "build-tools").iterdir()) if (sdk_path / "build-tools").exists() else False
        has_platforms = any((sdk_path / "platforms").iterdir()) if (sdk_path / "platforms").exists() else False

        status = "PASS" if (has_platform_tools and has_build_tools and has_platforms) else "WARN"

        return {
            "name": "android_sdk",
            "status": status,
            "message": f"Android SDK at {sdk_path}, platform-tools: {has_platform_tools}, build-tools: {has_build_tools}, platforms: {has_platforms}",
            "path": str(sdk_path),
            "has_platform_tools": has_platform_tools,
            "has_build_tools": has_build_tools,
            "has_platforms": has_platforms,
            "blocking": False
        }

    def check_export_templates(self) -> Dict[str, Any]:
        """Check Godot export templates"""
        template_paths = export_template_dirs()

        for p in template_paths:
            if p.exists() and any(p.iterdir()):
                return {
                    "name": "export_templates",
                    "status": "PASS",
                    "message": f"Export templates at {p}, count: {len(list(p.iterdir()))}",
                    "path": str(p),
                    "blocking": False
                }

        return {
            "name": "export_templates",
            "status": "WARN",
            "message": "Export templates not found - need to install via install_godot.py (note: .local excluded from snapshots, reinstall each session). Non-gradle APK still possible without templates? Actually templates needed.",
            "blocking": False,
            "note": "Required for exports, but not blocking for scaffolding"
        }

    def check_disk(self) -> Dict[str, Any]:
        """Check disk space"""
        import shutil
        total, used, free = shutil.disk_usage(str(self.workspace))
        free_gb = free // (1024**3)

        status = "PASS" if free_gb > 2 else "WARN" if free_gb > 0.5 else "FAIL"

        return {
            "name": "disk",
            "status": status,
            "message": f"Disk free: {free_gb}GB, total: {total//(1024**3)}GB, used: {used//(1024**3)}GB",
            "free_gb": free_gb,
            "blocking": False
        }

    def check_memory(self) -> Dict[str, Any]:
        """Check memory"""
        try:
            with open("/proc/meminfo") as f:
                content = f.read()
                import re
                total_match = re.search(r'MemTotal:\s+(\d+)', content)
                avail_match = re.search(r'MemAvailable:\s+(\d+)', content)

                if total_match:
                    total_kb = int(total_match.group(1))
                    total_gb = total_kb / (1024*1024)

                    avail_kb = int(avail_match.group(1)) if avail_match else total_kb
                    avail_gb = avail_kb / (1024*1024)

                    status = "PASS" if avail_gb > 3 else "WARN" if avail_gb > 1 else "FAIL"

                    return {
                        "name": "memory",
                        "status": status,
                        "message": f"Memory total: {total_gb:.1f}GB, available: {avail_gb:.1f}GB",
                        "total_gb": total_gb,
                        "available_gb": avail_gb,
                        "blocking": False,
                        "note": "Gradle AAB build needs 4GB+, APK non-gradle needs <1GB"
                    }
        except:
            pass

        return {
            "name": "memory",
            "status": "UNKNOWN",
            "message": "Could not check memory",
            "blocking": False
        }

    def check_adb(self) -> Dict[str, Any]:
        """Check ADB"""
        adb_path = find_adb()

        if not adb_path:
            return {
                "name": "adb",
                "status": "WARN",
                "message": "ADB not found",
                "blocking": False,
                "note": "Required for Android device testing"
            }

        return {
            "name": "adb",
            "status": "PASS",
            "message": f"ADB at {adb_path}",
            "path": adb_path,
            "blocking": False
        }

    def check_physical_device(self) -> Dict[str, Any]:
        """Check for real physical Android device via ADB"""
        try:
            from gamefactory.android.runtime import PhysicalADBDeviceProvider
            provider = PhysicalADBDeviceProvider()
            detection = provider.detect()
            if detection.get("status") == "AVAILABLE":
                dev = detection.get("selected_device", {})
                return {
                    "name": "physical_android_device",
                    "status": "PASS",
                    "message": f"Physical Android device ready: {dev.get('model')} ({dev.get('serial')}), Android {dev.get('android_version')}, ABI {dev.get('abi')}",
                    "device": dev,
                    "is_emulator": False,
                    "blocking": False
                }
            else:
                return {
                    "name": "physical_android_device",
                    "status": "WARN",
                    "message": f"Physical device not available: {detection.get('reason')}",
                    "blocking": False,
                    "note": "Required for physical Android runtime validation"
                }
        except Exception as e:
            return {
                "name": "physical_android_device",
                "status": "WARN",
                "message": f"Could not check physical device: {e}",
                "blocking": False
            }

    def run_all_checks(self) -> Dict[str, Any]:
        """Run all environment checks"""
        checks = [
            self.check_godot(),
            self.check_java(),
            self.check_android_sdk(),
            self.check_export_templates(),
            self.check_disk(),
            self.check_memory(),
            self.check_adb(),
            self.check_physical_device()
        ]

        blocking_failures = [c for c in checks if c["status"] == "FAIL" and c.get("blocking")]
        warnings = [c for c in checks if c["status"] in ["WARN", "FAIL"] and not c.get("blocking")]

        android_sdk_ok = any(c["name"] == "android_sdk" and c["status"] == "PASS" for c in checks)
        memory_ok = any(c["name"] == "memory" and c.get("available_gb", 0) > 3 for c in checks)
        physical_device_ok = any(c["name"] == "physical_android_device" and c["status"] == "PASS" for c in checks)

        android_capabilities = {
            "apk_non_gradle": android_sdk_ok,
            "apk_gradle": android_sdk_ok and memory_ok,
            "aab": android_sdk_ok and memory_ok,
            "aab_blocked_reason": None if (android_sdk_ok and memory_ok) else f"SDK OK: {android_sdk_ok}, Memory OK: {memory_ok}",
            "physical_device": physical_device_ok,
            "physical_runtime": physical_device_ok
        }

        return {
            "checks": checks,
            "blocking_failures": blocking_failures,
            "warnings": warnings,
            "can_proceed": len(blocking_failures) == 0,
            "android_capabilities": android_capabilities,
            "timestamp": __import__("time").time()
        }
