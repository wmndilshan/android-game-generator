import json

import pytest
from PIL import Image

from gamefactory.quality.findings import apply_config_fixes, findings_from_metrics, merge_ledger, open_findings, quality_score
from gamefactory.quality.imagemetrics import measure, summarise


def make_image(path, colour=None, noise=False, size=(320, 180)):
    if noise:
        image = Image.effect_noise(size, 90).convert("RGB")
    else:
        image = Image.new("RGB", size, colour)
    image.save(path)
    return path


def test_blown_out_frame_is_flagged(tmp_path):
    summary = summarise({"a": measure(make_image(tmp_path / "a.png", (250, 252, 248)))})
    ids = [f["id"] for f in findings_from_metrics(summary, "daylight", 1)]
    assert "exposure_high" in ids and "flat_areas" in ids and "contrast_low" in ids


def test_dark_frame_is_flagged_unless_the_preset_is_night(tmp_path):
    summary = summarise({"a": measure(make_image(tmp_path / "a.png", (18, 20, 26)))})
    assert "exposure_low" in [f["id"] for f in findings_from_metrics(summary, "daylight", 1)]
    assert "exposure_low" not in [f["id"] for f in findings_from_metrics({**summary, "mean_luma": 0.2}, "night", 1)]


def test_detailed_frame_beats_flat_frame_in_score(tmp_path):
    flat = summarise({"a": measure(make_image(tmp_path / "flat.png", (240, 240, 240)))})
    detailed = summarise({"a": measure(make_image(tmp_path / "noise.png", noise=True))})
    assert quality_score(detailed, "daylight") > quality_score(flat, "daylight")


def test_ledger_tracks_open_fixed_and_reverted():
    summary = {"mean_luma": 0.9, "clipped_high": 0.2, "contrast": 0.2, "flat_ratio": 0.5, "edge_density": 0.1, "saturation": 0.3, "colorfulness": 40.0}
    first = merge_ledger([], findings_from_metrics(summary, "daylight", 1), set())
    assert {f["id"] for f in open_findings(first)} == {"exposure_high", "contrast_low"}
    better = {**summary, "mean_luma": 0.5, "clipped_high": 0.0}
    second = merge_ledger(first, findings_from_metrics(better, "daylight", 2), set())
    statuses = {f["id"]: f["status"] for f in second}
    assert statuses["exposure_high"] == "fixed" and statuses["contrast_low"] == "open"
    second[1]["status"] = "wontfix"
    third = merge_ledger(second, findings_from_metrics(better, "daylight", 3), set())
    assert [f["status"] for f in third if f["id"] == second[1]["id"]] == ["wontfix"]


def test_config_fixes_are_bounded_and_deterministic(tmp_path):
    path = tmp_path / "game_config.json"
    path.write_text(json.dumps({"look": {"exposure": 0.5, "ambient": 0.16, "tier": "standard"}, "props": {"count": 40}}))
    findings = [{"id": "exposure_high"}, {"id": "flat_areas"}, {"id": "contrast_low"}]
    changes = apply_config_fixes(path, findings)
    config = json.loads(path.read_text())
    assert config["look"]["exposure"] == 0.45 and config["look"]["ambient"] == 0.15
    assert config["props"]["count"] == 52 and config["look"]["contrast"] > 1.05
    assert any("look.exposure" in change for change in changes)
    # Already-capped prop counts must not keep growing past the look-tier budget.
    path.write_text(json.dumps({"look": {"tier": "standard", "contrast": 1.4, "saturation": 1.5, "sun": 2.0, "fog": 0.0}, "props": {"count": 100}}))
    assert apply_config_fixes(path, [{"id": "flat_areas"}, {"id": "detail_low"}]) == []


@pytest.mark.parametrize("name", ["gameplay", "hero", "wide"])
def test_measure_reports_every_metric(tmp_path, name):
    metrics = measure(make_image(tmp_path / f"{name}.png", noise=True))
    for key in ("mean_luma", "contrast", "clipped_high", "edge_density", "flat_ratio", "colorfulness", "saturation", "sky_vs_ground", "palette"):
        assert key in metrics
