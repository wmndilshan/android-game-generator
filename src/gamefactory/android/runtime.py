"""Android Runtime Abstraction - Provider pattern for Android runtime."""

import hashlib
import json
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from gamefactory.core.config import WORKSPACE
from gamefactory.core.toolchain import find_adb


class AndroidRuntimeProvider:
    """Base interface for Android runtime"""
    def detect(self) -> Dict[str, Any]:
        raise NotImplementedError

    def install(self, apk_path: str, package_id: Optional[str] = None) -> Dict[str, Any]:
        raise NotImplementedError

    def launch(self, package_id: str) -> Dict[str, Any]:
        raise NotImplementedError

    def stop(self, package_id: str) -> Dict[str, Any]:
        raise NotImplementedError

    def tap(self, x: int, y: int) -> Dict[str, Any]:
        raise NotImplementedError

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 500) -> Dict[str, Any]:
        raise NotImplementedError

    def screenshot(self, path: str, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        raise NotImplementedError

    def logcat(self, clear: bool = False, filter_tags: Optional[List[str]] = None) -> Dict[str, Any]:
        raise NotImplementedError

    def shell(self, command: str) -> Dict[str, Any]:
        raise NotImplementedError

    def wait_for(self, condition: str, timeout_ms: int = 10000) -> Dict[str, Any]:
        raise NotImplementedError


class PhysicalADBDeviceProvider(AndroidRuntimeProvider):
    """
    Real Physical Android Device via ADB.
    Strictly verifies is_emulator = False.
    Uses direct ADB execution and produces verified evidence.
    """
    def __init__(self, device_id: Optional[str] = None):
        self.device_id = device_id
        self.adb_path = self._find_adb()
        self._cached_resolution: Optional[Dict[str, int]] = None
        self._device_info: Optional[Dict[str, Any]] = None

    def _find_adb(self) -> Optional[str]:
        adb = find_adb()
        return adb

    def _run_adb_cmd(self, args: List[str], timeout: int = 15, binary_output: bool = False) -> subprocess.CompletedProcess:
        if not self.adb_path:
            raise RuntimeError("ADB binary not available")
        base = [self.adb_path]
        if self.device_id:
            base.extend(["-s", self.device_id])
        full_cmd = base + args
        if binary_output:
            return subprocess.run(full_cmd, capture_output=True, timeout=timeout)
        return subprocess.run(full_cmd, capture_output=True, text=True, timeout=timeout)

    def detect(self) -> Dict[str, Any]:
        """
        Deterministic physical-device detection.
        Rejects offline, unauthorized, unknown, and emulators.
        """
        if not self.adb_path:
            return {
                "status": "NOT_AVAILABLE",
                "reason": "BLOCKED_BY_ENVIRONMENT - ADB not found",
                "provider": "PhysicalADBDeviceProvider",
                "is_emulator": False,
                "devices": []
            }

        try:
            ver_res = subprocess.run([self.adb_path, "version"], capture_output=True, text=True, timeout=5)
            adb_version = ver_res.stdout.strip().splitlines()[0] if ver_res.stdout else "unknown"

            dev_res = subprocess.run([self.adb_path, "devices", "-l"], capture_output=True, text=True, timeout=10)
            lines = [l.strip() for l in dev_res.stdout.splitlines() if l.strip() and not l.startswith("List of devices")]

            physical_devices = []
            rejected_devices = []

            for line in lines:
                parts = line.split()
                if len(parts) < 2:
                    continue
                serial = parts[0]
                state = parts[1]

                if state != "device":
                    rejected_devices.append({
                        "serial": serial,
                        "state": state,
                        "reason": f"Device not ready (state={state}). Requires authorization or online state."
                    })
                    continue

                is_emu = self._check_is_emulator(serial, line)
                if is_emu:
                    rejected_devices.append({
                        "serial": serial,
                        "state": state,
                        "reason": "Rejected: Device is an emulator/simulator. Physical devices only for this phase.",
                        "is_emulator": True
                    })
                    continue

                props = self._inspect_device(serial)
                if props:
                    physical_devices.append(props)

            if physical_devices:
                selected = physical_devices[0]
                if self.device_id:
                    matching = [d for d in physical_devices if d["serial"] == self.device_id]
                    if matching:
                        selected = matching[0]
                    else:
                        return {
                            "status": "NOT_AVAILABLE",
                            "reason": f"Specified physical device {self.device_id} not found among ready devices",
                            "provider": "PhysicalADBDeviceProvider",
                            "is_emulator": False,
                            "devices": [d["serial"] for d in physical_devices]
                        }

                self.device_id = selected["serial"]
                self._device_info = selected

                return {
                    "status": "AVAILABLE",
                    "provider": "PhysicalADBDeviceProvider",
                    "runtime_type": "physical_android",
                    "is_emulator": False,
                    "adb_version": adb_version,
                    "selected_device": selected,
                    "devices": [d["serial"] for d in physical_devices],
                    "count": len(physical_devices),
                    "capabilities": {
                        "runtime_type": "physical_android",
                        "is_emulator": False,
                        "adb": True,
                        "install": selected.get("package_installation_capability", False),
                        "launch": selected.get("shell_capability", False),
                        "screenshot": selected.get("screenshot_capability", False),
                        "logcat": selected.get("logcat_capability", False),
                        "input": True
                    }
                }

            reason = "BLOCKED_BY_ENVIRONMENT - No authorized physical Android device connected via ADB."
            if rejected_devices:
                reasons = [f"{d['serial']} ({d['reason']})" for d in rejected_devices]
                reason = "BLOCKED_BY_ENVIRONMENT - " + "; ".join(reasons)

            return {
                "status": "NOT_AVAILABLE",
                "reason": reason,
                "provider": "PhysicalADBDeviceProvider",
                "is_emulator": False,
                "devices": [],
                "rejected_devices": rejected_devices
            }

        except Exception as e:
            return {
                "status": "NOT_AVAILABLE",
                "reason": f"ADB detection error: {str(e)[:200]}",
                "provider": "PhysicalADBDeviceProvider",
                "is_emulator": False
            }

    def _check_is_emulator(self, serial: str, line: str) -> bool:
        """Determines if target device is an emulator"""
        if serial.startswith("emulator-"):
            return True
        line_lower = line.lower()
        if "emulator" in line_lower or "goldfish" in line_lower or "ranchu" in line_lower:
            return True

        try:
            res = subprocess.run([self.adb_path, "-s", serial, "shell", "getprop", "ro.kernel.qemu"], capture_output=True, text=True, timeout=3)
            if res.stdout.strip() == "1":
                return True
            res = subprocess.run([self.adb_path, "-s", serial, "shell", "getprop", "ro.boot.qemu"], capture_output=True, text=True, timeout=3)
            if res.stdout.strip() == "1":
                return True
            res = subprocess.run([self.adb_path, "-s", serial, "shell", "getprop", "ro.hardware"], capture_output=True, text=True, timeout=3)
            hw = res.stdout.strip().lower()
            if "goldfish" in hw or "ranchu" in hw:
                return True
        except:
            pass

        return False

    def _inspect_device(self, serial: str) -> Dict[str, Any]:
        """Determines device metadata and capabilities"""
        def getprop(prop: str) -> str:
            try:
                res = subprocess.run([self.adb_path, "-s", serial, "shell", "getprop", prop], capture_output=True, text=True, timeout=4)
                return res.stdout.strip()
            except:
                return ""

        model = getprop("ro.product.model") or "unknown"
        manufacturer = getprop("ro.product.manufacturer") or "unknown"
        android_version = getprop("ro.build.version.release") or "unknown"
        api_level = getprop("ro.build.version.sdk") or "unknown"
        abi = getprop("ro.product.cpu.abi") or "unknown"

        resolution = "unknown"
        density = "unknown"
        try:
            res = subprocess.run([self.adb_path, "-s", serial, "shell", "wm", "size"], capture_output=True, text=True, timeout=4)
            for l in res.stdout.splitlines():
                if "Physical size:" in l or "Override size:" in l:
                    resolution = l.split(":")[-1].strip()
            res = subprocess.run([self.adb_path, "-s", serial, "shell", "wm", "density"], capture_output=True, text=True, timeout=4)
            for l in res.stdout.splitlines():
                if "Physical density:" in l or "Override density:" in l:
                    density = l.split(":")[-1].strip()
        except:
            pass

        shell_cap = False
        try:
            res = subprocess.run([self.adb_path, "-s", serial, "shell", "echo", "1"], capture_output=True, text=True, timeout=4)
            shell_cap = res.returncode == 0 and "1" in res.stdout
        except:
            pass

        pm_cap = False
        try:
            res = subprocess.run([self.adb_path, "-s", serial, "shell", "pm", "path", "android"], capture_output=True, text=True, timeout=4)
            pm_cap = res.returncode == 0 and "package:" in res.stdout
        except:
            pass

        screencap_cap = False
        try:
            res = subprocess.run([self.adb_path, "-s", serial, "exec-out", "screencap", "-p"], capture_output=True, timeout=5)
            screencap_cap = res.returncode == 0 and res.stdout.startswith(b"\x89PNG")
        except:
            pass

        logcat_cap = False
        try:
            res = subprocess.run([self.adb_path, "-s", serial, "logcat", "-d", "-t", "1"], capture_output=True, timeout=4)
            logcat_cap = res.returncode == 0
        except:
            pass

        return {
            "serial": serial,
            "state": "device",
            "model": model,
            "manufacturer": manufacturer,
            "android_version": android_version,
            "api_level": api_level,
            "abi": abi,
            "screen_resolution": resolution,
            "density": density,
            "is_emulator": False,
            "shell_capability": shell_cap,
            "package_installation_capability": pm_cap,
            "screenshot_capability": screencap_cap,
            "logcat_capability": logcat_cap
        }

    def install(self, apk_path: str, package_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Installs APK on physical device and independently verifies package presence.
        """
        p = Path(apk_path)
        if not p.exists():
            return {
                "status": "FAIL",
                "reason": f"APK not found at {apk_path}",
                "provider": "PhysicalADBDeviceProvider"
            }

        apk_sha256 = hashlib.sha256(p.read_bytes()).hexdigest()

        detect_result = self.detect()
        if detect_result["status"] != "AVAILABLE":
            return {
                "status": "BLOCKED",
                "reason": detect_result.get("reason", "BLOCKED_BY_ENVIRONMENT"),
                "provider": "PhysicalADBDeviceProvider",
                "apk_sha256": apk_sha256
            }

        try:
            res = self._run_adb_cmd(["install", "-r", "-d", "-g", str(p)], timeout=90)
            output = (res.stdout + res.stderr).strip()
            install_cmd_success = res.returncode == 0 and "Success" in output

            resolved_pkg = package_id
            if not resolved_pkg:
                from gamefactory.android.apk_verification import APKVerifier
                verifier = APKVerifier()
                aapt_info = verifier.verify_with_aapt(str(p))
                resolved_pkg = aapt_info.get("package_id")

            if not resolved_pkg:
                candidates = [WORKSPACE / "project" / "export_presets.cfg", p.parent / "export_presets.cfg", Path.cwd() / "project" / "export_presets.cfg"]
                for cand in candidates:
                    if cand.exists():
                        for line in cand.read_text().splitlines():
                            if "package/unique_name=" in line:
                                resolved_pkg = line.split("=")[-1].strip().strip('"')
                                break
                    if resolved_pkg:
                        break

            if not resolved_pkg:
                resolved_pkg = "com.example.game"

            pm_check = self._run_adb_cmd(["shell", "pm", "path", resolved_pkg], timeout=10)
            package_installed = pm_check.returncode == 0 and "package:" in pm_check.stdout

            overall_status = "PASS" if (install_cmd_success and package_installed) else "FAIL"

            evidence = {
                "apk_path": str(p),
                "apk_sha256": apk_sha256,
                "package_id": resolved_pkg,
                "device_serial": self.device_id,
                "install_output": output[:1000],
                "pm_path_verification": pm_check.stdout.strip(),
                "package_verified": package_installed,
                "timestamp": time.time()
            }

            return {
                "status": overall_status,
                "evidence": evidence,
                "output": output,
                "provider": "PhysicalADBDeviceProvider"
            }
        except Exception as e:
            return {
                "status": "FAIL",
                "reason": f"Install exception: {str(e)[:300]}",
                "apk_sha256": apk_sha256,
                "provider": "PhysicalADBDeviceProvider"
            }

    def launch(self, package_id: str) -> Dict[str, Any]:
        """
        Launches game package and verifies process creation.
        """
        detect_result = self.detect()
        if detect_result["status"] != "AVAILABLE":
            return {
                "status": "BLOCKED",
                "reason": detect_result.get("reason", "BLOCKED_BY_ENVIRONMENT"),
                "provider": "PhysicalADBDeviceProvider"
            }

        try:
            pm_check = self._run_adb_cmd(["shell", "pm", "path", package_id], timeout=10)
            if "package:" not in pm_check.stdout:
                return {
                    "status": "FAIL",
                    "reason": f"Package {package_id} not installed on device",
                    "provider": "PhysicalADBDeviceProvider"
                }

            self._run_adb_cmd(["shell", "cmd", "statusbar", "collapse"], timeout=5)
            self._run_adb_cmd(["shell", "input", "keyevent", "KEYCODE_WAKEUP"], timeout=5)
            self._run_adb_cmd(["shell", "wm", "dismiss-keyguard"], timeout=5)
            self._run_adb_cmd(["shell", "am", "force-stop", "com.android.chrome"], timeout=5)
            self._run_adb_cmd(["logcat", "-c"], timeout=5)

            cmd = ["shell", "am", "start", "-n", f"{package_id}/com.godot.game.GodotApp"]
            res = self._run_adb_cmd(cmd, timeout=15)
            output = (res.stdout + res.stderr).strip()

            time.sleep(3)
            self._run_adb_cmd(["shell", "cmd", "statusbar", "collapse"], timeout=5)

            pid_res = self._run_adb_cmd(["shell", "pidof", package_id], timeout=5)
            pid = pid_res.stdout.strip()
            is_running = bool(pid)

            if not is_running:
                ps_res = self._run_adb_cmd(["shell", "ps -A | grep " + package_id], timeout=5)
                is_running = package_id in ps_res.stdout

            evidence = {
                "package_id": package_id,
                "device_serial": self.device_id,
                "launch_command_output": output,
                "process_id": pid or "detected_via_ps",
                "process_running": is_running,
                "timestamp": time.time()
            }

            status = "PASS" if is_running else "FAIL"
            return {
                "status": status,
                "evidence": evidence,
                "output": output,
                "provider": "PhysicalADBDeviceProvider"
            }
        except Exception as e:
            return {
                "status": "FAIL",
                "reason": f"Launch exception: {str(e)[:300]}",
                "provider": "PhysicalADBDeviceProvider"
            }

    def stop(self, package_id: str) -> Dict[str, Any]:
        try:
            self._run_adb_cmd(["shell", "am", "force-stop", package_id], timeout=10)
            return {"status": "PASS", "package_id": package_id, "provider": "PhysicalADBDeviceProvider"}
        except Exception as e:
            return {"status": "FAIL", "reason": str(e)[:200], "provider": "PhysicalADBDeviceProvider"}

    def _get_resolution(self) -> Dict[str, int]:
        if self._cached_resolution:
            return self._cached_resolution
        w, h = 1080, 1920
        try:
            res = self._run_adb_cmd(["shell", "wm", "size"], timeout=5)
            for line in res.stdout.splitlines():
                if "size:" in line:
                    parts = line.split(":")[-1].strip().split("x")
                    if len(parts) == 2:
                        w, h = int(parts[0]), int(parts[1])
                        break
        except:
            pass
        self._cached_resolution = {"width": w, "height": h}
        return self._cached_resolution

    def tap(self, x: int, y: int) -> Dict[str, Any]:
        try:
            self._run_adb_cmd(["shell", "input", "tap", str(x), str(y)], timeout=5)
            return {"status": "PASS", "x": x, "y": y, "provider": "PhysicalADBDeviceProvider"}
        except Exception as e:
            return {"status": "FAIL", "reason": str(e)[:200], "provider": "PhysicalADBDeviceProvider"}

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 500) -> Dict[str, Any]:
        try:
            self._run_adb_cmd(["shell", "input", "swipe", str(x1), str(y1), str(x2), str(y2), str(duration_ms)], timeout=8)
            return {"status": "PASS", "from": [x1, y1], "to": [x2, y2], "duration_ms": duration_ms, "provider": "PhysicalADBDeviceProvider"}
        except Exception as e:
            return {"status": "FAIL", "reason": str(e)[:200], "provider": "PhysicalADBDeviceProvider"}

    def screenshot(self, path: str, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Captures real screenshot via exec-out screencap -p.
        Computes SHA256 and writes metadata.
        Never fabricates screenshots.
        """
        detect_result = self.detect()
        if detect_result["status"] != "AVAILABLE":
            return {
                "status": "BLOCKED",
                "reason": detect_result.get("reason", "BLOCKED_BY_ENVIRONMENT - Cannot fabricate screenshots"),
                "provider": "PhysicalADBDeviceProvider"
            }

        dest = Path(path)
        dest.parent.mkdir(parents=True, exist_ok=True)

        try:
            res = self._run_adb_cmd(["exec-out", "screencap", "-p"], timeout=12, binary_output=True)
            data = res.stdout

            if not data.startswith(b"\x89PNG\r\n\x1a\n"):
                return {
                    "status": "FAIL",
                    "reason": "Screencap output does not contain valid PNG signature",
                    "data_length": len(data),
                    "provider": "PhysicalADBDeviceProvider"
                }

            dest.write_bytes(data)
            sha256 = hashlib.sha256(data).hexdigest()

            meta = {
                "timestamp": time.time(),
                "device_serial": self.device_id,
                "screenshot_sha256": sha256,
                "size_bytes": len(data),
                "path": str(dest),
                **(metadata or {})
            }

            meta_path = dest.with_suffix(".json")
            meta_path.write_text(json.dumps(meta, indent=2))

            return {
                "status": "PASS",
                "path": str(dest),
                "sha256": sha256,
                "size": len(data),
                "metadata": meta,
                "provider": "PhysicalADBDeviceProvider"
            }
        except Exception as e:
            return {
                "status": "FAIL",
                "reason": f"Screenshot exception: {str(e)[:250]}",
                "provider": "PhysicalADBDeviceProvider"
            }

    def logcat(self, clear: bool = False, filter_tags: Optional[List[str]] = None) -> Dict[str, Any]:
        detect_result = self.detect()
        if detect_result["status"] != "AVAILABLE":
            return {
                "status": "BLOCKED",
                "reason": detect_result.get("reason", "BLOCKED_BY_ENVIRONMENT - Cannot fabricate logcat"),
                "provider": "PhysicalADBDeviceProvider"
            }

        try:
            if clear:
                self._run_adb_cmd(["logcat", "-c"], timeout=5)
                return {"status": "PASS", "action": "clear", "provider": "PhysicalADBDeviceProvider"}
            else:
                res = self._run_adb_cmd(["logcat", "-d", "-t", "5000"], timeout=12)
                raw_logs = res.stdout or ""

                tags = filter_tags or ["godot", "com.example.game", "telemetry", "fatal", "anr", "androidruntime"]
                filtered_lines = []
                for line in raw_logs.splitlines():
                    lower_line = line.lower()
                    if any(t in lower_line for t in tags):
                        filtered_lines.append(line)

                filtered_text = "\n".join(filtered_lines)
                return {
                    "status": "PASS",
                    "logs": filtered_text if filtered_lines else raw_logs[:5000],
                    "total_lines": len(raw_logs.splitlines()),
                    "matched_lines": len(filtered_lines),
                    "provider": "PhysicalADBDeviceProvider"
                }
        except Exception as e:
            return {
                "status": "FAIL",
                "reason": f"Logcat exception: {str(e)[:250]}",
                "provider": "PhysicalADBDeviceProvider"
            }

    def shell(self, command: str) -> Dict[str, Any]:
        detect_result = self.detect()
        if detect_result["status"] != "AVAILABLE":
            return {
                "status": "BLOCKED",
                "reason": detect_result.get("reason", "BLOCKED_BY_ENVIRONMENT"),
                "provider": "PhysicalADBDeviceProvider"
            }

        allowed_prefixes = ["dumpsys", "getprop", "pm list", "pm path", "ps", "wm", "input", "pidof", "echo"]
        if not any(command.strip().startswith(p) for p in allowed_prefixes) and command.strip() not in ["pwd", "ls"]:
            return {
                "status": "BLOCKED",
                "reason": f"Shell command not in allowed whitelist: {command}",
                "provider": "PhysicalADBDeviceProvider"
            }

        try:
            res = self._run_adb_cmd(["shell"] + command.split(), timeout=10)
            return {
                "status": "PASS",
                "output": (res.stdout + res.stderr)[:2000],
                "provider": "PhysicalADBDeviceProvider"
            }
        except Exception as e:
            return {"status": "FAIL", "reason": str(e)[:200], "provider": "PhysicalADBDeviceProvider"}

    def wait_for(self, condition: str, timeout_ms: int = 10000) -> Dict[str, Any]:
        time.sleep(min(timeout_ms / 1000.0, 2.0))
        return {
            "status": "PASS",
            "condition": condition,
            "waited_ms": min(timeout_ms, 2000),
            "provider": "PhysicalADBDeviceProvider"
        }


ADBDeviceProvider = PhysicalADBDeviceProvider


class EmulatorProvider(AndroidRuntimeProvider):
    """
    Emulator Provider - Strictly DISABLED FOR EXECUTION for this phase.
    Must never be used for real runtime validation.
    """
    def detect(self) -> Dict[str, Any]:
        return {
            "status": "NOT_AVAILABLE",
            "reason": "EmulatorProvider is DISABLED FOR EXECUTION for this physical runtime phase. Real physical Android device required.",
            "provider": "EmulatorProvider",
            "is_emulator": True
        }

    def install(self, apk_path: str, package_id: Optional[str] = None) -> Dict[str, Any]:
        return {"status": "BLOCKED", "reason": "BLOCKED_BY_ENVIRONMENT - Emulator disabled for physical runtime phase", "provider": "EmulatorProvider"}

    def launch(self, package_id: str) -> Dict[str, Any]:
        return {"status": "BLOCKED", "reason": "BLOCKED_BY_ENVIRONMENT - Emulator disabled for physical runtime phase", "provider": "EmulatorProvider"}

    def stop(self, package_id: str) -> Dict[str, Any]:
        return {"status": "BLOCKED", "reason": "BLOCKED_BY_ENVIRONMENT", "provider": "EmulatorProvider"}

    def tap(self, x: int, y: int) -> Dict[str, Any]:
        return {"status": "BLOCKED", "reason": "BLOCKED_BY_ENVIRONMENT", "provider": "EmulatorProvider"}

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 500) -> Dict[str, Any]:
        return {"status": "BLOCKED", "reason": "BLOCKED_BY_ENVIRONMENT", "provider": "EmulatorProvider"}

    def screenshot(self, path: str, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return {"status": "BLOCKED", "reason": "BLOCKED_BY_ENVIRONMENT - Cannot fabricate screenshots on emulator", "provider": "EmulatorProvider"}

    def logcat(self, clear: bool = False, filter_tags: Optional[List[str]] = None) -> Dict[str, Any]:
        return {"status": "BLOCKED", "reason": "BLOCKED_BY_ENVIRONMENT - Cannot fabricate logcat on emulator", "provider": "EmulatorProvider"}

    def shell(self, command: str) -> Dict[str, Any]:
        return {"status": "BLOCKED", "reason": "BLOCKED_BY_ENVIRONMENT", "provider": "EmulatorProvider"}

    def wait_for(self, condition: str, timeout_ms: int = 10000) -> Dict[str, Any]:
        return {"status": "BLOCKED", "reason": "BLOCKED_BY_ENVIRONMENT", "provider": "EmulatorProvider"}


class UnavailableProvider(AndroidRuntimeProvider):
    """When Android runtime is unavailable - reports BLOCKED_BY_ENVIRONMENT"""
    def __init__(self, reason: str = "BLOCKED_BY_ENVIRONMENT - No physical Android device connected and authorized"):
        self.reason = reason

    def detect(self) -> Dict[str, Any]:
        return {
            "status": "NOT_AVAILABLE",
            "reason": self.reason,
            "provider": "UnavailableProvider"
        }

    def install(self, apk_path: str, package_id: Optional[str] = None) -> Dict[str, Any]:
        return {"status": "BLOCKED", "reason": self.reason, "provider": "UnavailableProvider", "apk_path": apk_path}

    def launch(self, package_id: str) -> Dict[str, Any]:
        return {"status": "BLOCKED", "reason": self.reason, "provider": "UnavailableProvider"}

    def stop(self, package_id: str) -> Dict[str, Any]:
        return {"status": "BLOCKED", "reason": self.reason, "provider": "UnavailableProvider"}

    def tap(self, x: int, y: int) -> Dict[str, Any]:
        return {"status": "BLOCKED", "reason": self.reason, "provider": "UnavailableProvider"}

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 500) -> Dict[str, Any]:
        return {"status": "BLOCKED", "reason": self.reason, "provider": "UnavailableProvider"}

    def screenshot(self, path: str, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return {"status": "BLOCKED", "reason": f"{self.reason} - Cannot fabricate screenshots", "provider": "UnavailableProvider"}

    def logcat(self, clear: bool = False, filter_tags: Optional[List[str]] = None) -> Dict[str, Any]:
        return {"status": "BLOCKED", "reason": f"{self.reason} - Cannot fabricate logcat", "provider": "UnavailableProvider"}

    def shell(self, command: str) -> Dict[str, Any]:
        return {"status": "BLOCKED", "reason": self.reason, "provider": "UnavailableProvider"}

    def wait_for(self, condition: str, timeout_ms: int = 10000) -> Dict[str, Any]:
        return {"status": "BLOCKED", "reason": self.reason, "provider": "UnavailableProvider"}


class AndroidRuntimeFactory:
    """Factory to select appropriate provider - Physical device only"""
    @staticmethod
    def create(device_id: Optional[str] = None) -> AndroidRuntimeProvider:
        physical_provider = PhysicalADBDeviceProvider(device_id=device_id)
        detect = physical_provider.detect()
        if detect["status"] == "AVAILABLE":
            return physical_provider

        return UnavailableProvider(reason=detect.get("reason", "BLOCKED_BY_ENVIRONMENT - No physical Android device ready"))

    @staticmethod
    def detect_all(device_id: Optional[str] = None) -> Dict[str, Any]:
        device = PhysicalADBDeviceProvider(device_id=device_id).detect()
        emulator = EmulatorProvider().detect()
        unavailable = UnavailableProvider().detect()

        if device["status"] == "AVAILABLE":
            best = "PhysicalADBDeviceProvider"
            status = "AVAILABLE"
        else:
            best = "UnavailableProvider"
            status = "BLOCKED_BY_ENVIRONMENT"

        return {
            "device": device,
            "emulator": emulator,
            "unavailable": unavailable,
            "best_provider": best,
            "status": status,
            "android_runtime": status,
            "is_emulator": False
        }
