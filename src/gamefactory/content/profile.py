import json
import re
from pathlib import Path
from typing import Dict, Optional

LOW_MEMORY_MB = 3000
HIGH_MEMORY_MB = 6000

TIER_SETTINGS: Dict[str, Dict[str, str]] = {
    "low": {
        "textures/vram_compression/import_etc2_astc": "true",
        "anti_aliasing/quality/msaa_3d": "0",
        "anti_aliasing/quality/screen_space_aa": "0",
        "lights_and_shadows/directional_shadow/size": "1024",
        "lights_and_shadows/positional_shadow/atlas_size": "1024",
        "textures/default_filters/anisotropic_filtering_level": "1",
    },
    "standard": {
        "textures/vram_compression/import_etc2_astc": "true",
        "anti_aliasing/quality/msaa_3d": "0",
        "anti_aliasing/quality/screen_space_aa": "1",
        "lights_and_shadows/directional_shadow/size": "2048",
        "lights_and_shadows/positional_shadow/atlas_size": "2048",
        "textures/default_filters/anisotropic_filtering_level": "2",
    },
    "high": {
        "textures/vram_compression/import_etc2_astc": "true",
        "anti_aliasing/quality/msaa_3d": "2",
        "anti_aliasing/quality/screen_space_aa": "0",
        "lights_and_shadows/directional_shadow/size": "4096",
        "lights_and_shadows/positional_shadow/atlas_size": "4096",
        "lights_and_shadows/directional_shadow/soft_shadow_filter_quality": "3",
        "textures/default_filters/anisotropic_filtering_level": "3",
    },
}

TRIANGLE_BUDGET = {"low": 6_000, "standard": 25_000, "high": 120_000}
TEXTURE_SIDE = {"low": 512, "standard": 1024, "high": 2048}


def choose_tier(ram_mb: Optional[int], vulkan: Optional[bool]) -> str:
    """low for little RAM or no Vulkan, high for 6 GB+ Vulkan phones, standard otherwise (and for unknown devices)."""
    if (ram_mb is not None and ram_mb < LOW_MEMORY_MB) or vulkan is False:
        return "low"
    if ram_mb is not None and ram_mb >= HIGH_MEMORY_MB and vulkan:
        return "high"
    return "standard"


def profile_for(tier: str) -> Dict[str, object]:
    renderer = "gl_compatibility" if tier == "low" else "mobile"
    return {"name": {"low": "low-end", "standard": "standard", "high": "high-end"}[tier], "tier": tier, "renderer": renderer, "limits": tier == "low", "settings": TIER_SETTINGS[tier]}


def choose_profile(ram_mb: Optional[int], vulkan: Optional[bool]) -> Dict[str, object]:
    return profile_for(choose_tier(ram_mb, vulkan))


def apply_profile(project_path: Path, profile: Dict[str, object]) -> bool:
    """Rewrite [rendering] in project.godot and look.tier in game_config.json for the profile; True when anything changed."""
    path = Path(project_path) / "project.godot"
    text = path.read_text()
    renderer = str(profile["renderer"])
    wanted: Dict[str, str] = {"renderer/rendering_method": f'"{renderer}"', "renderer/rendering_method.mobile": f'"{renderer}"'}
    wanted.update(dict(profile.get("settings") or TIER_SETTINGS["low" if profile["limits"] else "standard"]))  # type: ignore[arg-type]

    section = re.search(r"(?ms)^\[rendering\]\n(.*?)(?=^\[|\Z)", text)
    body = section.group(1) if section else ""
    lines = [line for line in body.splitlines() if line.strip()]
    for key, value in wanted.items():
        replacement = f"{key}={value}"
        for index, line in enumerate(lines):
            if line.startswith(f"{key}="):
                lines[index] = replacement
                break
        else:
            lines.append(replacement)
    block = "[rendering]\n\n" + "\n".join(lines) + "\n\n"
    updated = text[: section.start()] + block + text[section.end():] if section else text.rstrip() + "\n\n" + block
    updated = re.sub(r'(config/features=PackedStringArray\("4\.4", )"[^"]+"', r'\1"%s"' % ("GL Compatibility" if renderer == "gl_compatibility" else "Mobile"), updated)
    changed = updated != text
    if changed:
        path.write_text(updated)

    config_path = Path(project_path) / "game_config.json"
    tier = str(profile.get("tier", "low" if profile["limits"] else "standard"))
    if config_path.exists():
        config = json.loads(config_path.read_text())
        if config.setdefault("look", {}).get("tier") != tier:
            config["look"]["tier"] = tier
            config_path.write_text(json.dumps(config, indent=2))
            changed = True
    return changed
