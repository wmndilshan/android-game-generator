"""APK Verification - Deterministic APK verification without fabricating results."""

import json
import subprocess
import time
import zipfile
from pathlib import Path
from typing import Any, Dict

from gamefactory.core.config import WORKSPACE
from gamefactory.core.toolchain import find_aapt


class APKVerifier:
    def __init__(self):
        pass

    def verify_exists(self, apk_path: str) -> Dict[str, Any]:
        p = Path(apk_path)
        if not p.exists():
            return {"check": "exists", "status": "FAIL", "path": apk_path, "reason": "APK file not found"}
        return {"check": "exists", "status": "PASS", "path": str(p), "size": p.stat().st_size}

    def verify_size(self, apk_path: str) -> Dict[str, Any]:
        p = Path(apk_path)
        if not p.exists():
            return {"check": "size", "status": "FAIL", "reason": "File not found"}
        size = p.stat().st_size
        if size < 1024 * 1024:
            return {"check": "size", "status": "FAIL", "size": size, "reason": f"APK too small: {size} bytes"}
        if size > 500 * 1024 * 1024:
            return {"check": "size", "status": "FAIL", "size": size, "reason": f"APK too large: {size} bytes"}
        return {"check": "size", "status": "PASS", "size": size, "size_mb": round(size / (1024 * 1024), 1)}

    def verify_zip(self, apk_path: str) -> Dict[str, Any]:
        p = Path(apk_path)
        if not p.exists():
            return {"check": "zip_validity", "status": "FAIL", "reason": "File not found"}
        try:
            with zipfile.ZipFile(str(p), 'r') as z:
                bad_file = z.testzip()
                if bad_file:
                    return {"check": "zip_validity", "status": "FAIL", "reason": f"Bad file in ZIP: {bad_file}"}
                files = z.namelist()
                return {"check": "zip_validity", "status": "PASS", "file_count": len(files), "has_manifest": "AndroidManifest.xml" in files}
        except zipfile.BadZipFile as e:
            return {"check": "zip_validity", "status": "FAIL", "reason": f"Bad ZIP file: {e}"}
        except Exception as e:
            return {"check": "zip_validity", "status": "FAIL", "reason": str(e)[:200]}

    def verify_manifest(self, apk_path: str) -> Dict[str, Any]:
        p = Path(apk_path)
        if not p.exists():
            return {"check": "manifest", "status": "FAIL", "reason": "File not found"}
        try:
            with zipfile.ZipFile(str(p), 'r') as z:
                if "AndroidManifest.xml" not in z.namelist():
                    return {"check": "manifest", "status": "FAIL", "reason": "AndroidManifest.xml not found in APK"}
                info = z.getinfo("AndroidManifest.xml")
                return {"check": "manifest", "status": "PASS", "size": info.file_size, "note": "Binary XML, exists"}
        except Exception as e:
            return {"check": "manifest", "status": "FAIL", "reason": str(e)[:200]}

    def verify_signature(self, apk_path: str) -> Dict[str, Any]:
        p = Path(apk_path)
        if not p.exists():
            return {"check": "signature", "status": "FAIL", "reason": "File not found"}
        try:
            with zipfile.ZipFile(str(p), 'r') as z:
                has_meta_inf = any(name.startswith("META-INF/") for name in z.namelist())
                if has_meta_inf:
                    meta_files = [n for n in z.namelist() if n.startswith("META-INF/")]
                    return {"check": "signature", "status": "PASS", "has_meta_inf": True, "meta_files": meta_files[:10]}
                else:
                    return {"check": "signature", "status": "FAIL", "reason": "META-INF not found, APK not signed", "has_meta_inf": False}
        except Exception as e:
            return {"check": "signature", "status": "FAIL", "reason": str(e)[:200]}

    def verify_native_libraries(self, apk_path: str) -> Dict[str, Any]:
        p = Path(apk_path)
        if not p.exists():
            return {"check": "native_libraries", "status": "FAIL", "reason": "File not found"}
        try:
            with zipfile.ZipFile(str(p), 'r') as z:
                lib_files = [n for n in z.namelist() if n.startswith("lib/")]
                abis = set()
                for f in lib_files:
                    parts = f.split("/")
                    if len(parts) >= 2:
                        abis.add(parts[1])
                return {
                    "check": "native_libraries",
                    "status": "PASS" if lib_files else "NOT_RUN",
                    "abis": sorted(list(abis)),
                    "lib_count": len(lib_files)
                }
        except Exception as e:
            return {"check": "native_libraries", "status": "FAIL", "reason": str(e)[:200]}

    def verify_with_aapt(self, apk_path: str) -> Dict[str, Any]:
        p = Path(apk_path)
        if not p.exists():
            return {"check": "aapt", "status": "FAIL", "reason": "File not found"}

        aapt_bins = find_aapt()

        if not aapt_bins:
            return {"check": "aapt", "status": "NOT_RUN", "reason": "aapt/aapt2 not found, build-tools not installed"}

        output = ""
        for aapt in aapt_bins:
            try:
                result = subprocess.run([aapt, "dump", "badging", str(p)], capture_output=True, text=True, timeout=10)
                out = result.stdout + result.stderr
                if "package: name=" in out:
                    output = out
                    break
            except:
                continue

        if not output:
            return {"check": "aapt", "status": "FAIL", "reason": "Could not dump badging from APK"}

        try:
            package_id = None
            version_code = None
            version_name = None
            sdk_min = None
            sdk_target = None

            for line in output.splitlines():
                if line.startswith("package:"):
                    import re
                    m = re.search(r"name='([^']+)'", line)
                    if m:
                        package_id = m.group(1)
                    m = re.search(r"versionCode='([^']+)'", line)
                    if m:
                        version_code = m.group(1)
                    m = re.search(r"versionName='([^']+)'", line)
                    if m:
                        version_name = m.group(1)
                if "sdkVersion:" in line:
                    import re
                    m = re.search(r"sdkVersion:'([^']+)'", line)
                    if m:
                        sdk_min = m.group(1)
                if "targetSdkVersion:" in line:
                    import re
                    m = re.search(r"targetSdkVersion:'([^']+)'", line)
                    if m:
                        sdk_target = m.group(1)

            return {
                "check": "aapt",
                "status": "PASS",
                "package_id": package_id,
                "version_code": version_code,
                "version_name": version_name,
                "min_sdk": sdk_min,
                "target_sdk": sdk_target,
                "output_preview": output[:1000]
            }
        except Exception as e:
            return {"check": "aapt", "status": "FAIL", "reason": str(e)[:200]}

    def verify_all(self, apk_path: str) -> Dict[str, Any]:
        checks = [
            self.verify_exists(apk_path),
            self.verify_size(apk_path),
            self.verify_zip(apk_path),
            self.verify_manifest(apk_path),
            self.verify_signature(apk_path),
            self.verify_native_libraries(apk_path),
            self.verify_with_aapt(apk_path)
        ]

        passed = len([c for c in checks if c["status"] == "PASS"])
        failed = len([c for c in checks if c["status"] == "FAIL"])
        not_run = len([c for c in checks if c["status"] == "NOT_RUN"])

        overall = "PASS" if failed == 0 and passed > 0 else "FAIL" if failed > 0 else "NOT_RUN"

        result = {
            "apk_path": apk_path,
            "overall_status": overall,
            "passed": passed,
            "failed": failed,
            "not_run": not_run,
            "total": len(checks),
            "checks": checks,
            "timestamp": time.time()
        }

        return result

    def save_report(self, apk_path: str, output_path: str = None) -> str:
        if not output_path:
            output_path = str(WORKSPACE / "build" / "reports" / "apk_verification.json")
        result = self.verify_all(apk_path)
        p = Path(output_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(result, indent=2))
        return str(p)
