"""
Tool Permissions - Every tool declares read/write, scope, network, destructive, etc.
"""

from gamefactory.core.config import WORKSPACE

TOOL_PERMISSIONS = {
    "read_file": {
        "name": "read_file",
        "read": True,
        "write": False,
        "filesystem_scope": str(WORKSPACE),
        "network": False,
        "destructive": False,
        "deterministic": True,
        "expensive": False,
        "requires_approval": False
    },
    "write_file": {
        "name": "write_file",
        "read": False,
        "write": True,
        "filesystem_scope": str(WORKSPACE),
        "network": False,
        "destructive": False,
        "deterministic": True,
        "expensive": False,
        "requires_approval": False
    },
    "patch_file": {
        "name": "patch_file",
        "read": True,
        "write": True,
        "filesystem_scope": str(WORKSPACE),
        "network": False,
        "destructive": False,
        "deterministic": True,
        "expensive": False,
        "requires_approval": False
    },
    "delete_file": {
        "name": "delete_file",
        "read": False,
        "write": True,
        "filesystem_scope": str(WORKSPACE),
        "network": False,
        "destructive": True,
        "deterministic": True,
        "expensive": False,
        "requires_approval": True
    },
    "list_files": {
        "name": "list_files",
        "read": True,
        "write": False,
        "filesystem_scope": str(WORKSPACE),
        "network": False,
        "destructive": False,
        "deterministic": True,
        "expensive": False,
        "requires_approval": False
    },
    "search_files": {
        "name": "search_files",
        "read": True,
        "write": False,
        "filesystem_scope": str(WORKSPACE),
        "network": False,
        "destructive": False,
        "deterministic": True,
        "expensive": True,
        "requires_approval": False
    },
    "godot_get_version": {
        "name": "godot_get_version",
        "read": False,
        "write": False,
        "filesystem_scope": None,
        "network": False,
        "destructive": False,
        "deterministic": True,
        "expensive": False,
        "requires_approval": False
    },
    "godot_validate_project": {
        "name": "godot_validate_project",
        "read": True,
        "write": False,
        "filesystem_scope": f"{WORKSPACE}/project",
        "network": False,
        "destructive": False,
        "deterministic": True,
        "expensive": True,
        "requires_approval": False
    },
    "godot_build_debug": {
        "name": "godot_build_debug",
        "read": True,
        "write": False,
        "filesystem_scope": f"{WORKSPACE}/project",
        "network": False,
        "destructive": False,
        "deterministic": True,
        "expensive": True,
        "requires_approval": False
    },
    "godot_export_android_debug": {
        "name": "godot_export_android_debug",
        "read": True,
        "write": True,
        "filesystem_scope": str(WORKSPACE),
        "network": False,
        "destructive": False,
        "deterministic": False,
        "expensive": True,
        "requires_approval": False
    },
    "search_assets": {
        "name": "search_assets",
        "read": False,
        "write": False,
        "filesystem_scope": None,
        "network": False,
        "destructive": False,
        "deterministic": True,
        "expensive": False,
        "requires_approval": False
    },
    "download_asset": {
        "name": "download_asset",
        "read": False,
        "write": True,
        "filesystem_scope": f"{WORKSPACE}/project/assets",
        "network": True,
        "destructive": False,
        "deterministic": True,
        "expensive": True,
        "requires_approval": False
    },
    "verify_asset_license": {
        "name": "verify_asset_license",
        "read": False,
        "write": False,
        "filesystem_scope": None,
        "network": False,
        "destructive": False,
        "deterministic": True,
        "expensive": False,
        "requires_approval": False
    },
    "adb_devices": {
        "name": "adb_devices",
        "read": False,
        "write": False,
        "filesystem_scope": None,
        "network": False,
        "destructive": False,
        "deterministic": False,
        "expensive": False,
        "requires_approval": False
    },
    "adb_install": {
        "name": "adb_install",
        "read": False,
        "write": False,
        "filesystem_scope": None,
        "network": False,
        "destructive": False,
        "deterministic": False,
        "expensive": True,
        "requires_approval": False
    }
}

def get_permission(tool_name: str) -> dict:
    return TOOL_PERMISSIONS.get(tool_name, {
        "name": tool_name,
        "read": False,
        "write": False,
        "filesystem_scope": None,
        "network": False,
        "destructive": False,
        "deterministic": False,
        "expensive": False,
        "requires_approval": False,
        "unknown": True
    })

def check_permission(tool_name: str, action: str = "execute") -> dict:
    """Check if tool requires approval or is destructive"""
    perm = get_permission(tool_name)

    warnings = []
    if perm.get("destructive"):
        warnings.append(f"Tool {tool_name} is destructive")
    if perm.get("requires_approval"):
        warnings.append(f"Tool {tool_name} requires approval")
    if perm.get("network"):
        warnings.append(f"Tool {tool_name} requires network")
    if perm.get("expensive"):
        warnings.append(f"Tool {tool_name} is expensive")

    return {
        "tool": tool_name,
        "permission": perm,
        "warnings": warnings,
        "can_execute": not perm.get("requires_approval", False) or action == "approved",
        "needs_approval": perm.get("requires_approval", False)
    }
