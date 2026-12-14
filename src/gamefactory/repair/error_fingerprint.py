"""
Error Fingerprinting - Creates stable fingerprints for errors
"""

import hashlib
import re
from typing import Any, Dict


class ErrorFingerprinter:
    def __init__(self):
        pass

    def normalize_error(self, error_message: str) -> str:
        """Normalize error message to create stable fingerprint"""
        normalized = error_message

        normalized = re.sub(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d+\+\d{4}', '', normalized)

        normalized = re.sub(r'/home/user/[^ ]*', '', normalized)
        normalized = re.sub(r'/tmp/[^ ]*', '', normalized)


        normalized = re.sub(r'uid://[a-zA-Z0-9]+', 'uid://<hash>', normalized)

        normalized = normalized.lower()

        normalized = re.sub(r'\s+', ' ', normalized).strip()

        return normalized[:1000]

    def classify_error(self, error_message: str) -> str:
        """Classify error into classes"""
        error_lower = error_message.lower()

        if "parse error" in error_lower or "syntax" in error_lower or "unexpected" in error_lower:
            return "SYNTAX"
        elif "scene" in error_lower or "tscn" in error_lower or "invalid parameter" in error_lower:
            return "SCENE"
        elif "resource" in error_lower or "failed loading resource" in error_lower or "not found" in error_lower:
            return "RESOURCE"
        elif "type" in error_lower and ("expected" in error_lower or "invalid" in error_lower):
            return "TYPE"
        elif "method" in error_lower or "has_method" in error_lower or "not found" in error_lower:
            return "API"
        elif "logic" in error_lower or "null" in error_lower or "nil" in error_lower:
            return "LOGIC"
        elif "build" in error_lower or "gradle" in error_lower or "export" in error_lower:
            return "BUILD"
        elif "android" in error_lower or "sdk" in error_lower or "keystore" in error_lower or "apksigner" in error_lower:
            return "ANDROID"
        elif "runtime" in error_lower or "crash" in error_lower or "exception" in error_lower:
            return "RUNTIME"
        elif "asset" in error_lower or "import" in error_lower:
            return "ASSET"
        elif "environment" in error_lower or "java" in error_lower or "memory" in error_lower or "disk" in error_lower:
            return "ENVIRONMENT"
        else:
            return "UNKNOWN"

    def fingerprint(self, error_message: str, file_path: str = "", line: int = 0) -> str:
        """Create stable fingerprint"""
        normalized = self.normalize_error(error_message)
        error_class = self.classify_error(error_message)

        fingerprint_str = f"{normalized}|{file_path}|{line}|{error_class}"

        return hashlib.sha256(fingerprint_str.encode()).hexdigest()[:16]

    def fingerprint_with_context(self, error_message: str, file_path: str = "", line: int = 0, ir_section: Dict[str, Any] = None) -> Dict[str, Any]:
        """Create fingerprint with context"""
        normalized = self.normalize_error(error_message)
        error_class = self.classify_error(error_message)
        fp = self.fingerprint(error_message, file_path, line)

        return {
            "fingerprint": fp,
            "error_class": error_class,
            "normalized_message": normalized[:500],
            "file": file_path,
            "line": line,
            "ir_section": ir_section,
            "raw_message": error_message[:1000]
        }
