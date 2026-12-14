"""
Repair Memory - Records error fingerprints and successful fixes
"""

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from gamefactory.core.config import WORKSPACE


class RepairMemory:
    def __init__(self, memory_path: Optional[str] = None):
        if memory_path is None:
            memory_path = str(WORKSPACE / ".agent" / "repair_memory" / "repair_memory.json")
        self.memory_path = Path(memory_path)
        self.memory_path.parent.mkdir(parents=True, exist_ok=True)
        self.memory: List[Dict[str, Any]] = self._load()

    def _load(self) -> List[Dict[str, Any]]:
        if self.memory_path.exists():
            try:
                return json.loads(self.memory_path.read_text())
            except:
                return []
        return []

    def _save(self):
        self.memory_path.write_text(json.dumps(self.memory, indent=2))

    def record(self, fingerprint: str, error_class: str, file_path: str, diagnosis: str, patch: str, result: str, success: bool):
        """Record repair attempt"""
        entry = {
            "fingerprint": fingerprint,
            "error_class": error_class,
            "file": file_path,
            "diagnosis": diagnosis,
            "patch": patch[:2000],
            "result": result[:1000],
            "success": success,
            "timestamp": time.time(),
            "verified": success
        }

        existing = next((m for m in self.memory if m["fingerprint"] == fingerprint), None)
        if existing:
            existing["attempts"] = existing.get("attempts", 1) + 1
            existing["last_attempt"] = entry
            if success:
                existing["success"] = True
                existing["verified"] = True
                existing["patch"] = patch[:2000]
        else:
            entry["attempts"] = 1
            self.memory.append(entry)

        self._save()
        return entry

    def search(self, fingerprint: str) -> Optional[Dict[str, Any]]:
        """Search for verified solution for fingerprint"""
        for entry in self.memory:
            if entry["fingerprint"] == fingerprint and entry.get("success") and entry.get("verified"):
                return entry
        return None

    def search_by_class(self, error_class: str, file_path: str = "") -> List[Dict[str, Any]]:
        """Search for similar errors by class and file"""
        results = []
        for entry in self.memory:
            if entry["error_class"] == error_class:
                if not file_path or file_path in entry["file"] or entry["file"] in file_path:
                    if entry.get("success"):
                        results.append(entry)

        results.sort(key=lambda x: x.get("timestamp", 0), reverse=True)
        return results[:5]

    def get_stats(self) -> Dict[str, Any]:
        total = len(self.memory)
        successful = len([m for m in self.memory if m.get("success")])
        failed = total - successful

        by_class = {}
        for entry in self.memory:
            ec = entry.get("error_class", "UNKNOWN")
            by_class[ec] = by_class.get(ec, 0) + 1

        return {
            "total_entries": total,
            "successful": successful,
            "failed": failed,
            "success_rate": round(successful / total * 100, 1) if total > 0 else 0,
            "by_class": by_class,
            "memory_path": str(self.memory_path)
        }

    def clear(self):
        self.memory = []
        self._save()
