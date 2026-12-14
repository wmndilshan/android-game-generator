import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

Finding = Dict[str, Any]

DARK_PRESETS = ("night", "neon")
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}

# Targets for a readable, attractive mobile frame. Dark presets are allowed to be darker.
TARGETS = {"mean_luma": (0.28, 0.62), "contrast": 0.42, "flat_ratio": 0.88, "edge_density": 0.07, "saturation": (0.16, 0.62), "colorfulness": (22.0, 85.0), "clipped_high": 0.06}


def findings_from_metrics(summary: Dict[str, float], preset: str, round_number: int) -> List[Finding]:
    """Turn measured numbers into concrete, fixable findings with config hints the agent or the deterministic fixer can act on."""
    low_light = TARGETS["mean_luma"][0] - (0.14 if preset in DARK_PRESETS else 0.0)
    found: List[Finding] = []

    def add(key: str, category: str, severity: str, title: str, hint: str, **evidence: float) -> None:
        found.append({"id": key, "category": category, "severity": severity, "title": title, "fix_hint": hint, "evidence": evidence, "status": "open", "round": round_number})

    luma, high_clip = summary.get("mean_luma", 0.5), summary.get("clipped_high", 0.0)
    if luma > TARGETS["mean_luma"][1] or high_clip > TARGETS["clipped_high"]:
        add("exposure_high", "lighting", "high", "The frame is overexposed", "Lower look.exposure, look.ambient and look.sun, or darken palette.ground / palette.sky_horizon.", mean_luma=luma, clipped_high=high_clip)
    elif luma < low_light:
        add("exposure_low", "lighting", "high", "The frame is too dark to read", "Raise look.exposure and look.ambient, or switch look.preset to daylight.", mean_luma=luma)
    if summary.get("contrast", 1.0) < TARGETS["contrast"]:
        add("contrast_low", "lighting", "medium", "Low contrast makes shapes blend together", "Raise look.contrast, strengthen look.sun, darken the ground, add fog depth, saturate accents.", contrast=summary["contrast"])
    if summary.get("flat_ratio", 0.0) > TARGETS["flat_ratio"]:
        add("flat_areas", "materials", "medium", "Large flat colour areas look unfinished", "Prefer better ground textures, look.contrast/saturation, gradients or toon materials. Only modestly raise props.count within the look tier cap — avoid scattering dozens more props.", flat_ratio=summary["flat_ratio"])
    if summary.get("edge_density", 1.0) < TARGETS["edge_density"]:
        add("detail_low", "assets", "medium", "Not enough visual detail", "Add a distant backdrop, foliage or a few hero props; strengthen look.sun. Keep props.count within the look tier budget for mobile FPS.", edge_density=summary["edge_density"])
    saturation = summary.get("saturation", 0.3)
    if saturation < TARGETS["saturation"][0] and preset != "overcast":
        add("saturation_low", "materials", "low", "Colours look washed out", "Raise look.saturation and use more saturated palette accents.", saturation=saturation)
    elif saturation > TARGETS["saturation"][1]:
        add("saturation_high", "materials", "low", "Colours are garish", "Lower look.saturation and mute palette colours.", saturation=saturation)
    colorfulness = summary.get("colorfulness", 40.0)
    if colorfulness < TARGETS["colorfulness"][0] and preset not in ("overcast", "night"):
        add("palette_dull", "composition", "low", "The palette lacks colour variety", "Add accent colours to props, characters and effects; vary hues across the scene.", colorfulness=colorfulness)
    order = sorted(found, key=lambda f: SEVERITY_ORDER[f["severity"]])
    return order


def quality_score(summary: Dict[str, float], preset: str) -> float:
    """Single number (higher is better) used to decide whether a round improved the frame."""
    if not summary:
        return 0.0
    low = TARGETS["mean_luma"][0] - (0.14 if preset in DARK_PRESETS else 0.0)
    middle = (low + TARGETS["mean_luma"][1]) / 2.0
    score = 1.0 - min(abs(summary["mean_luma"] - middle) / 0.4, 1.0) * 0.30
    score += min(summary["contrast"] / TARGETS["contrast"], 1.0) * 0.25
    score += (1.0 - min(summary["flat_ratio"], 1.0)) * 0.20
    score += min(summary["edge_density"] / TARGETS["edge_density"], 1.0) * 0.15
    score -= min(summary["clipped_high"] * 2.0, 0.3)
    saturation_low, saturation_high = TARGETS["saturation"]
    if saturation_low <= summary["saturation"] <= saturation_high:
        score += 0.10
    return round(score, 4)


def merge_ledger(ledger: List[Finding], new: List[Finding], summary_ok_ids: set) -> List[Finding]:
    """Update the ledger: still-triggering findings stay open, resolved ones become fixed, new ones are added."""
    triggering = {f["id"] for f in new}
    merged: List[Finding] = []
    seen = set()
    for old in ledger:
        if old["status"] == "wontfix":
            merged.append(old)
        elif old["id"] in triggering:
            current = next(f for f in new if f["id"] == old["id"])
            merged.append({**old, "evidence": current["evidence"], "status": "open" if old["status"] != "reverted" else "reverted"})
        elif old["status"] in ("open", "reverted"):
            merged.append({**old, "status": "fixed"})
        else:
            merged.append(old)
        seen.add(old["id"])
    merged += [f for f in new if f["id"] not in seen]
    return merged


def open_findings(ledger: List[Finding]) -> List[Finding]:
    return sorted((f for f in ledger if f["status"] == "open"), key=lambda f: SEVERITY_ORDER.get(f["severity"], 3))


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def apply_config_fixes(config_path: Path, findings: List[Finding]) -> List[str]:
    """Deterministic remedies applied to game_config.json; returns a description of each change."""
    config = json.loads(config_path.read_text())
    look: Dict[str, Any] = config.setdefault("look", {})
    props: Dict[str, Any] = config.setdefault("props", {})
    palette: Dict[str, str] = config.setdefault("palette", {})
    changes: List[str] = []

    def nudge(key: str, default: float, factor: float = 1.0, add: float = 0.0, bounds: Tuple[float, float] = (0.0, 4.0)) -> None:
        before = float(look.get(key, default))
        after = round(_clamp(before * factor + add, *bounds), 3)
        if after != before:
            look[key] = after
            changes.append(f"look.{key} {before} -> {after}")

    for finding in findings:
        key = finding["id"]
        if key == "exposure_high":
            nudge("exposure", 0.95, 0.85, bounds=(0.45, 1.6))
            nudge("ambient", 0.5, 0.85, bounds=(0.15, 1.2))
            nudge("sun", 1.0, 0.92, bounds=(0.3, 2.0))
        elif key == "exposure_low":
            nudge("exposure", 0.95, 1.2, bounds=(0.45, 1.6))
            nudge("ambient", 0.5, 1.2, bounds=(0.15, 1.2))
        elif key == "contrast_low":
            nudge("contrast", 1.05, add=0.08, bounds=(0.8, 1.4))
            nudge("sun", 1.0, 1.08, bounds=(0.3, 2.0))
        elif key == "saturation_low":
            nudge("saturation", 1.05, add=0.1, bounds=(0.6, 1.5))
        elif key == "saturation_high":
            nudge("saturation", 1.05, add=-0.1, bounds=(0.6, 1.5))
        elif key in ("flat_areas", "detail_low"):
            # Prefer lighting/material nudges over unbounded prop spam (hurts mobile FPS).
            tier = str(look.get("tier", "standard"))
            prop_cap = {"low": 70, "standard": 100, "high": 120}.get(tier, 100)
            before = int(props.get("count", 40))
            if before < prop_cap:
                after = min(before + 12, prop_cap)
                props["count"] = after
                changes.append(f"props.count {before} -> {after}")
            if key == "flat_areas":
                nudge("contrast", 1.05, add=0.04, bounds=(0.8, 1.4))
                nudge("saturation", 1.05, add=0.05, bounds=(0.6, 1.5))
            else:
                nudge("sun", 1.0, 1.05, bounds=(0.3, 2.0))
                nudge("fog", 0.35, add=-0.04, bounds=(0.0, 1.0))
        elif key == "palette_dull":
            accent = palette.get("collectible", "#ffcf3a")
            changes.append(f"kept accent {accent}; palette variety needs a code change")
    if changes:
        config_path.write_text(json.dumps(config, indent=2))
    return changes


def describe(finding: Finding) -> str:
    evidence = ", ".join(f"{k}={v}" for k, v in finding["evidence"].items())
    return f"[{finding['severity']}/{finding['category']}] {finding['title']} ({evidence}). Fix: {finding['fix_hint']}"


def history_entry(round_number: int, summary: Dict[str, float], score: float, shots: List[str], accepted: Optional[bool] = None) -> Dict[str, Any]:
    return {"round": round_number, "summary": summary, "score": score, "shots": shots, "accepted": accepted}
