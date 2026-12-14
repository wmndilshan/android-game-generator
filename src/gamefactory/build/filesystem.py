"""
FILESYSTEM Tool Registry
"""
import shutil
from pathlib import Path
from typing import List

from gamefactory.core.config import WORKSPACE

WORKSPACE_ROOT = WORKSPACE
ALLOWED_ROOTS = [WORKSPACE, Path(f"{WORKSPACE}/project"), Path(f"{WORKSPACE}/factory"), Path(f"{WORKSPACE}/.game"), Path(f"{WORKSPACE}/build"), Path(f"{WORKSPACE}/godot")]

def _is_allowed(path: Path) -> bool:
    try:
        resolved = path.resolve()
        for root in ALLOWED_ROOTS:
            try:
                resolved.relative_to(root.resolve())
                return True
            except ValueError:
                if resolved == root.resolve():
                    return True
        try:
            resolved.relative_to(WORKSPACE_ROOT.resolve())
            return True
        except ValueError:
            return False
    except Exception:
        return False

def _check_allowed(path_str: str):
    p = Path(path_str)
    if not p.is_absolute():
        p = WORKSPACE_ROOT / p
    if not _is_allowed(p):
        raise PermissionError(f"Access denied: {path_str} outside allowed workspace")
    return p

def read_file(path: str) -> str:
    p = _check_allowed(path)
    return p.read_text(encoding="utf-8", errors="ignore")

def write_file(path: str, content: str) -> str:
    p = _check_allowed(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return str(p)

def patch_file(path: str, patch: str) -> str:
    """Simple patch: expects old_text and new_text separated by marker"""
    p = _check_allowed(path)
    if not p.exists():
        raise FileNotFoundError(f"{path} not found")
    if "---OLD---" in patch and "---NEW---" in patch:
        parts = patch.split("---OLD---")[1].split("---NEW---")
        old = parts[0]
        new = parts[1] if len(parts) > 1 else ""
        text = p.read_text()
        if old not in text:
            raise ValueError("old_text not found")
        text = text.replace(old, new, 1)
        p.write_text(text)
    else:
        p.write_text(patch)
    return str(p)

def delete_file(path: str) -> bool:
    p = _check_allowed(path)
    if p.is_dir():
        shutil.rmtree(p)
    elif p.exists():
        p.unlink()
    return True

def list_files(path: str) -> List[str]:
    p = _check_allowed(path)
    if not p.exists():
        return []
    return [str(child) for child in p.iterdir()]

def search_files(query: str, path: str = f"{WORKSPACE}/project") -> List[str]:
    p = _check_allowed(path)
    results = []
    for child in p.rglob("*"):
        if query in child.name or (child.is_file() and query in child.read_text(encoding="utf-8", errors="ignore")[:5000]):
            results.append(str(child))
            if len(results) > 100:
                break
    return results
