import re
from pathlib import Path
from typing import List

from langchain_core.tools import BaseTool, tool

from gamefactory.core.config import PROJECT_PATH
from gamefactory.build.godot import godot_validate_project

SAFE_PATH = re.compile(r"^[a-zA-Z0-9._/-]+$")
EDITABLE = {".gd", ".tscn", ".tres", ".gdshader", ".cfg", ".json", ".md", ".txt", ".godot"}
PROTECTED = ("project.godot", "export_presets.cfg")
MAX_FILE_BYTES = 128_000
LIST_LIMIT = 200
ERROR_MARKERS = ("SCRIPT ERROR", "Parse Error", "ERROR:", "Failed to load")


class PathError(ValueError):
    pass


def resolve(project: Path, relative: str, allow_root: bool = False) -> Path:
    if relative in ("", ".") and allow_root:
        return project
    if not SAFE_PATH.match(relative) or relative.startswith("/") or ".." in Path(relative).parts:
        raise PathError(f"invalid path {relative!r}: use a relative path with letters, digits, . _ - /")
    if any(part.startswith(".") for part in Path(relative).parts):
        raise PathError("hidden directories (.godot, .game) cannot be touched")
    target = (project / relative).resolve()
    if project.resolve() not in target.parents and target != project.resolve():
        raise PathError(f"{relative!r} is outside the project")
    return target


def extract_errors(output: str, limit: int = 12) -> List[str]:
    lines = [line.strip() for line in output.splitlines()]
    return [line for line in lines if any(marker in line for marker in ERROR_MARKERS)][:limit]


def make_project_tools(project: Path = PROJECT_PATH) -> List[BaseTool]:
    """File and validation tools scoped to one Godot project, shaped after the sandbox agent's toolset."""

    @tool
    def list_files(path: str = ".") -> str:
        """List files in the Godot project. Call it at the start to see what exists. `path` is relative to the project root."""
        try:
            root = resolve(project, path, allow_root=True)
        except PathError as e:
            return str(e)
        files = sorted(p for p in root.rglob("*") if p.is_file() and not any(part.startswith(".") for part in p.relative_to(project).parts))
        if not files:
            return "No files."
        shown = [f"{p.relative_to(project).as_posix()} ({p.stat().st_size} bytes)" for p in files[:LIST_LIMIT]]
        return "\n".join(shown + ([f"... {len(files) - LIST_LIMIT} more"] if len(files) > LIST_LIMIT else []))

    @tool
    def read_file(path: str) -> str:
        """Read a text file from the project (scripts, scenes, resources). Read before editing."""
        try:
            target = resolve(project, path)
        except PathError as e:
            return str(e)
        if not target.is_file():
            return f"No file at {path}."
        if target.stat().st_size > MAX_FILE_BYTES:
            return f"{path} is over {MAX_FILE_BYTES} bytes; split it into smaller scripts."
        return target.read_text()

    @tool
    def write_file(path: str, content: str) -> str:
        """Create or fully replace a project file (.gd, .tscn, .tres, .gdshader). Pass the complete contents."""
        try:
            target = resolve(project, path)
        except PathError as e:
            return str(e)
        if target.suffix not in EDITABLE or path in PROTECTED:
            return f"{path} cannot be written (allowed: {', '.join(sorted(EDITABLE))}; project.godot and export_presets.cfg are managed)."
        if len(content.encode()) > MAX_FILE_BYTES:
            return f"Content is over {MAX_FILE_BYTES} bytes; split it into smaller scripts."
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
        return f"Wrote {path} ({content.count(chr(10)) + 1} lines)."

    @tool
    def replace_text(path: str, find: str, replace: str, replace_all: bool = False) -> str:
        """Replace an exact snippet in a project file. `find` must match exactly once unless replace_all is true."""
        try:
            target = resolve(project, path)
        except PathError as e:
            return str(e)
        if not target.is_file() or path in PROTECTED:
            return f"No editable file at {path}."
        if not find:
            return "find cannot be empty."
        content = target.read_text()
        count = content.count(find)
        if count == 0:
            return f"That text isn't in {path}. Read the file and copy the snippet exactly, including indentation."
        if count > 1 and not replace_all:
            return f"That text appears {count} times in {path}. Include surrounding lines or set replace_all."
        target.write_text(content.replace(find, replace) if replace_all else content.replace(find, replace, 1))
        return f"Replaced {count if replace_all else 1} occurrence(s) in {path}."

    @tool
    def delete_file(path: str) -> str:
        """Delete a script or scene the game no longer uses."""
        try:
            target = resolve(project, path)
        except PathError as e:
            return str(e)
        if not target.is_file() or path in PROTECTED or target.suffix not in EDITABLE:
            return f"{path} cannot be deleted."
        target.unlink()
        return f"Deleted {path}."

    @tool
    def validate_project() -> str:
        """Load the project headlessly in Godot and report script/scene errors. Run after every batch of edits."""
        report = godot_validate_project(str(project))
        if report["valid"]:
            return "OK: project loads without script errors."
        errors = extract_errors(report.get("output", "") + "\n".join(report["errors"])) or report["errors"]
        return "ERRORS:\n" + "\n".join(errors[:12])

    return [list_files, read_file, write_file, replace_text, delete_file, validate_project]
