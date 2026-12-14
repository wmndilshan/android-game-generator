"""Prepare humanoid GLB bodies for the world viewer.

Copies Ready-Player-Me / Wolf3D-style modular humans (Body + Outfit_Top/Bottom/Footwear)
into the Godot project so FaceFactory can instantiate real people instead of box stacks.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Dict

from gamefactory.core.config import ROOT

# User-provided reference models (modular Outfit_Top / Bottom / Footwear).
_REF_MODELS = ROOT / "references" / "3d-human-model" / "assets" / "model"


def prepare_human_assets(project_path: Path) -> Dict[str, Any]:
    """Copy male/female human GLBs into res://assets/humans/ and return a manifest."""
    out = Path(project_path) / "assets" / "humans"
    out.mkdir(parents=True, exist_ok=True)
    sources = {
        "male": _REF_MODELS / "Thanh.glb",
        "female": _REF_MODELS / "ThamColor.glb",
        "female_alt": _REF_MODELS / "Tham.glb",
    }
    # Prefer Tham.glb if ThamColor missing.
    if not sources["female"].is_file() and sources["female_alt"].is_file():
        sources["female"] = sources["female_alt"]
    copied: Dict[str, str] = {}
    for key, src in sources.items():
        if key == "female_alt":
            continue
        if not src.is_file():
            continue
        dest = out / f"{key}.glb"
        shutil.copy2(src, dest)
        copied[key] = f"res://assets/humans/{key}.glb"
    return {
        "male": copied.get("male", ""),
        "female": copied.get("female", ""),
        "fallback": copied.get("male") or copied.get("female") or "",
        "count": len(copied),
    }
