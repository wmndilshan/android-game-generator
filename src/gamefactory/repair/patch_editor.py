"""
Patch-First Editing - Edit small sections instead of rewriting entire files
"""

import re
from pathlib import Path
from typing import Any, Dict

from gamefactory.core.config import WORKSPACE


class PatchEditor:
    def __init__(self):
        pass

    def patch_file(self, file_path: str, old_text: str, new_text: str) -> Dict[str, Any]:
        """Patch file with small change"""
        p = Path(file_path)
        if not p.is_absolute():
            p = WORKSPACE / p

        if not p.exists():
            return {"success": False, "error": f"File not found: {file_path}"}

        content = p.read_text()

        if old_text in content:
            new_content = content.replace(old_text, new_text, 1)
        else:
            pattern = re.escape(old_text.strip())
            pattern = re.sub(r'\\\s+', r'\\s+', pattern)
            match = re.search(pattern, content, re.MULTILINE)
            if match:
                new_content = content[:match.start()] + new_text + content[match.end():]
            else:
                return {
                    "success": False,
                    "error": "Old text not found",
                    "file": str(p),
                    "old_text_preview": old_text[:200]
                }

        p.write_text(new_content)

        return {
            "success": True,
            "file": str(p),
            "old_size": len(content),
            "new_size": len(new_content),
            "change_size": len(new_text) - len(old_text),
            "optimization": f"Patched {len(old_text)} chars instead of rewriting {len(content)} chars, saved {len(content) - len(old_text)} tokens"
        }

    def apply_unified_diff(self, file_path: str, diff: str) -> Dict[str, Any]:
        """Apply unified diff"""
        p = Path(file_path)
        if not p.is_absolute():
            p = WORKSPACE / p

        diff.splitlines()
        p.read_text().splitlines() if p.exists() else []

        return {
            "success": False,
            "error": "Unified diff not fully implemented, use patch_file instead"
        }
