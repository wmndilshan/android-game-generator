import io

import httpx
import pytest
from PIL import Image

from gamefactory.pipeline.playtest import MIN_FRAME_CHANGE, _perf_issues, frame_change, is_blank
from gamefactory.android.actions import Action, execute
from gamefactory.assets.models import AssetRecord
from gamefactory.assets.providers.polyhaven import PolyHavenProvider
from gamefactory.content.assemble import install_asset
from gamefactory.build.apk import package_id


def png(color) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (64, 128), color).save(buffer, format="PNG")
    return buffer.getvalue()


class FakeDevice:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *args: self.calls.append((name, args))


def test_actions_map_to_device_calls():
    device = FakeDevice()
    execute(device, Action("tap", {"coordinate": (10, 20)}))
    execute(device, Action("swipe", {"start": (1, 2), "end": (3, 4), "duration_ms": 200}))
    assert device.calls == [("tap", (10, 20)), ("swipe", (1, 2, 3, 4, 200))]
    with pytest.raises(ValueError):
        execute(device, Action("explode"))


def test_blank_and_change_detection():
    assert is_blank(png((0, 0, 0)))
    noisy = Image.effect_noise((64, 128), 80).convert("RGB")
    buffer = io.BytesIO()
    noisy.save(buffer, format="PNG")
    assert not is_blank(buffer.getvalue())
    assert frame_change(png((0, 0, 0)), png((255, 255, 255))) > 0.9
    assert frame_change(png((9, 9, 9)), png((9, 9, 9))) == 0
    assert MIN_FRAME_CHANGE >= 0.008


def test_playtest_perf_gates_flag_jank_and_thin_frame_counts():
    assert _perf_issues({"janky_percent": 75.0, "frames_rendered": 4}) == [
        "janky frames 75% (limit 55%)",
        "only 4 frames rendered during playtest",
    ]
    assert _perf_issues({"janky_percent": 12.0, "frames_rendered": 200}) == []


def test_package_ids_are_valid_android_ids():
    assert package_id("Zombie Forest!") == "com.gamefactory.zombieforest"
    assert package_id("3D Race") == "com.gamefactory.g3drace"


def polyhaven_transport() -> httpx.MockTransport:
    catalog = {"wooden_crate_01": {"name": "Wooden Crate 01", "tags": ["wood", "box"], "categories": ["containers"], "authors": {"Jane": "All"}, "dimensions": [800, 400, 300], "polycount": 100}}
    files = {"gltf": {"1k": {"gltf": {"url": "https://dl.test/crate.gltf", "md5": None, "include": {"crate.bin": {"url": "https://dl.test/crate.bin"}}}}}}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/assets":
            return httpx.Response(200, json=catalog)
        if request.url.path.startswith("/files/"):
            return httpx.Response(200, json=files)
        return httpx.Response(200, content=b"data:" + request.url.path.encode())

    return httpx.MockTransport(handler)


def test_polyhaven_search_download_and_install(tmp_path):
    provider = PolyHavenProvider(cache_dir=tmp_path / "cache", client=httpx.Client(transport=polyhaven_transport()))
    results = provider.search("wooden box", "model", 5)
    assert [r.id for r in results] == ["wooden_crate_01"]
    assert results[0].license == "CC0" and results[0].dimensions_m == [0.8, 0.4, 0.3]

    record = provider.download(results[0], tmp_path / "downloads")
    assert sorted(record.files) == ["crate.bin", "wooden_crate_01.gltf"]

    project = tmp_path / "project"
    installed = install_asset(record, project)
    assert installed["scene"] == "res://scenes/props/wooden_crate_01.tscn"
    assert 'path="res://assets/models/wooden_crate_01/wooden_crate_01.gltf"' in (project / "scenes/props/wooden_crate_01.tscn").read_text()


def test_unlicensed_assets_are_rejected():
    from gamefactory.assets.library import download_asset

    asset = AssetRecord(id="x", provider="polyhaven", name="X", kind="model", license="All Rights Reserved", source_url="")
    with pytest.raises(PermissionError):
        download_asset(asset)
