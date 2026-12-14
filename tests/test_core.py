import pytest

from gamefactory.core.config import PROJECT_PATH, WORKSPACE
from gamefactory.ir.schema import get_default_ir
from gamefactory.ir.validator import validate_game_ir
from gamefactory.repair.error_fingerprint import ErrorFingerprinter
from gamefactory.repair.repair_memory import RepairMemory
from gamefactory.templates.registry import TEMPLATES, get_template_info, select_template
from gamefactory.tools import filesystem
from gamefactory.build.build import create_android_export_presets
from gamefactory.build.permissions import check_permission, get_permission
from gamefactory.build.testing import run_all_tests


def test_workspace_is_isolated():
    assert PROJECT_PATH.parent == WORKSPACE
    assert (PROJECT_PATH / "project.godot").exists()


def test_default_ir_is_valid():
    valid, messages, _ = validate_game_ir(get_default_ir())
    assert valid, messages


def test_ir_without_title_is_rejected():
    ir = get_default_ir()
    ir["game"].pop("title", None)
    valid, _, _ = validate_game_ir(ir)
    assert not valid


def test_template_selection_matches_ir():
    ir = {"game": {"dimension": "3D", "camera": "third_person", "genre": "survival"}, "mechanics": ["movement", "shooting"]}
    assert select_template(ir) in TEMPLATES
    assert get_template_info(select_template(ir))["dimension"] == "3D"


def test_error_fingerprint_is_stable():
    fingerprinter = ErrorFingerprinter()
    first = fingerprinter.fingerprint("Error in Zombie.gd line 10", "Zombie.gd", 10)
    assert first == fingerprinter.fingerprint("Error in Zombie.gd line 10", "Zombie.gd", 10)
    assert fingerprinter.classify_error("SYNTAX error parse failed") == "SYNTAX"


def test_repair_memory_roundtrip(tmp_path):
    memory = RepairMemory(memory_path=str(tmp_path / "memory.json"))
    memory.record("fp123", "SYNTAX", "test.gd", "diagnosis", "patch", "result", True)
    found = memory.search("fp123")
    assert found and found["success"]


def test_filesystem_rejects_paths_outside_workspace():
    with pytest.raises(PermissionError):
        filesystem.read_file("/etc/passwd")


def test_tool_permissions_declare_scope():
    assert get_permission("read_file")["read"] is True
    assert check_permission("read_file")["can_execute"]
    assert get_permission("not_a_tool")["unknown"]


def test_export_presets_contain_android_targets(tmp_path):
    path = create_android_export_presets(str(tmp_path))
    content = open(path).read()
    assert 'name="Android"' in content and 'name="Android AAB"' in content


def test_project_without_test_scripts_is_not_run():
    result = run_all_tests(str(PROJECT_PATH))
    assert result["status"] == "NOT_RUN"


def test_device_profile_rewrites_rendering_section(tmp_path):
    from gamefactory.content.profile import apply_profile, choose_profile

    (tmp_path / "project.godot").write_text('config_version=5\n\n[application]\n\nconfig/features=PackedStringArray("4.4", "Mobile")\n\n[rendering]\n\nrenderer/rendering_method="mobile"\nenvironment/defaults/default_clear_color=Color(0, 0, 0, 1)\n\n[input]\n\nx=1\n')
    assert choose_profile(None, None)["renderer"] == "mobile"
    low = choose_profile(1800, True)
    assert low["name"] == "low-end" and choose_profile(8000, False)["renderer"] == "gl_compatibility"
    assert apply_profile(tmp_path, low) is True
    text = (tmp_path / "project.godot").read_text()
    assert 'renderer/rendering_method="gl_compatibility"' in text and "msaa_3d=0" in text
    assert '"GL Compatibility"' in text and "default_clear_color" in text and "[input]" in text
    assert apply_profile(tmp_path, low) is False
