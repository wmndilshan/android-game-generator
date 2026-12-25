import io
import wave
import zipfile

import httpx
import pytest
from PIL import Image

from gamefactory.pipeline.tools.generate import SFX, make_generate_tools, synth_texture
from gamefactory.pipeline.tools.research import collect_references, fetch_page_raw, html_to_text, research_queries, web_search_raw
from gamefactory.assets.library import fetch_allowed_url, search_assets
from gamefactory.assets.models import AssetRecord
from gamefactory.assets.providers.ambientcg import AmbientCGProvider
from gamefactory.assets.providers.kenney import KenneyProvider
from gamefactory.content.assemble import install_asset


def zip_bytes(files: dict) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def test_tavily_search_sends_bearer_key(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(200, json={"results": [{"title": "T", "url": "https://x.test", "content": "c" * 900}]})

    results = web_search_raw("zombie game art", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert seen["auth"] == "Bearer tvly-test"
    assert results[0]["title"] == "T" and len(results[0]["content"]) == 600


def test_search_requires_key(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    with pytest.raises(RuntimeError):
        web_search_raw("x")


def test_research_queries_are_specific():
    queries = research_queries("Lantern Steps", "platformer", "forest", "a short quest then the flag")
    assert queries[0].startswith("platformer")
    assert "forest" in queries[1]
    assert len(queries) == 3


def test_collect_references_searches_and_fetches(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/search"):
            return httpx.Response(200, json={"results": [{"title": "Touch platformers", "url": "https://ref.test/plat", "content": "coyote jump"}]})
        if request.url.path.endswith("/extract"):
            return httpx.Response(200, json={"results": [{"raw_content": "A touch platformer needs a readable jump button."}]})
        return httpx.Response(404)

    hits, dossier = collect_references("Lantern", "platformer", "forest", "quest", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert hits[0]["url"] == "https://ref.test/plat"
    assert "readable jump button" in dossier
    assert "Search:" in dossier


def test_research_brief_keeps_crawled_urls(monkeypatch):
    from gamefactory.pipeline.stages._impl import DesignBrief, research

    monkeypatch.setattr("gamefactory.pipeline.stages._impl._use_llm", lambda _state: True)
    monkeypatch.setattr("gamefactory.pipeline.stages._impl.search_available", lambda: True)
    monkeypatch.setattr(
        "gamefactory.pipeline.stages._impl.collect_references",
        lambda *args, **kwargs: ([{"title": "Touch platformers", "url": "https://ref.test/plat", "content": "coyote jump"}], "dossier text"),
    )

    def agent(*args, **kwargs):
        assert "dossier text" in args[2]
        brief = DesignBrief(
            art_direction="Warm forest dusk",
            palette=["#112233", "#445566", "#778899", "#aabbcc"],
            feel_targets=["snappy jump"],
            mechanics_notes=["two-step quest"],
            asset_ideas=["lantern"],
            references=[],
        )
        return "ok", brief

    monkeypatch.setattr("gamefactory.pipeline.stages._impl._stream_agent", agent)
    result = research({"ir": {"game": {"title": "Lantern", "genre": ["platformer"], "dimension": "3D", "camera": "side"}, "world": {"environment": "forest"}}, "prompt": "quest", "options": {}})
    assert result["brief"]["references"][0]["url"] == "https://ref.test/plat"
    assert result["brief"]["references"][0]["title"] == "Touch platformers"


def test_fetch_page_falls_back_to_html_text(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, text="<style>x{}</style><h1>Hello &amp; welcome</h1><script>bad()</script>")))
    assert fetch_page_raw("https://x.test", client=client) == "Hello & welcome"
    with pytest.raises(ValueError):
        fetch_page_raw("file:///etc/passwd")
    assert html_to_text("<p>a</p>\n\n<p>b</p>") == "a b"


def test_ambientcg_search_and_download(tmp_path):
    search = {"foundAssets": [{"assetId": "Grass005", "displayName": "Grass 005", "tags": ["grass"], "downloadFolders": {"default": {"downloadFiletypeCategories": {"zip": {"downloads": [{"attribute": "1K-JPG", "downloadLink": "https://ambientcg.test/Grass005.zip"}]}}}}}]}
    archive = zip_bytes({"Grass005_1K-JPG_Color.jpg": b"c", "Grass005_1K-JPG_NormalGL.jpg": b"n", "Grass005_1K-JPG_Roughness.jpg": b"r", "Grass005_1K-JPG.usda": b"x"})

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=search) if "api" in request.url.path else httpx.Response(200, content=archive)

    provider = AmbientCGProvider(client=httpx.Client(transport=httpx.MockTransport(handler)))
    asset = provider.search("grass", "texture", 3)[0]
    assert asset.license == "CC0" and asset.kind == "texture"
    done = provider.download(asset, tmp_path)
    assert done.files == ["Grass005_diffuse.jpg", "Grass005_nor_gl.jpg", "Grass005_rough.jpg"]
    project = tmp_path / "project"
    assert install_asset(done, project)["material"] == "res://materials/Grass005.tres"
    material = (project / "materials/Grass005.tres").read_text()
    assert "albedo_texture" in material and "normal_enabled = true" in material and "roughness_texture" in material


def test_kenney_catalog_search_and_pack_install(tmp_path):
    listing = "<a href='https://kenney.nl/assets/nature-kit'>x</a><a href='https://kenney.nl/assets/graveyard-kit'>y</a>"
    page = "<a href='https://kenney.nl/media/pages/assets/nature-kit/abc/kenney_nature-kit.zip'>dl</a>"
    archive = zip_bytes({"Models/GLB format/tree_pine.glb": b"g1", "Models/GLB format/rock_big.glb": b"g2", "Preview.png": b"p"})

    def handler(request: httpx.Request) -> httpx.Response:
        if "category:3D/page" in str(request.url):
            return httpx.Response(404)
        if "category:3D" in str(request.url):
            return httpx.Response(200, text=listing)
        if request.url.path.endswith(".zip"):
            return httpx.Response(200, content=archive)
        return httpx.Response(200, text=page)

    provider = KenneyProvider(cache_dir=tmp_path / "cache", client=httpx.Client(transport=httpx.MockTransport(handler)))
    results = provider.search("nature trees", "pack", 5)
    assert [r.id for r in results] == ["nature-kit"]
    done = provider.download(results[0], tmp_path / "dl")
    assert done.files == ["rock_big.glb", "tree_pine.glb"]
    project = tmp_path / "project"
    installed = install_asset(done, project)
    assert installed["scene_count"] == "2"
    assert 'path="res://assets/models/nature-kit/tree_pine.glb"' in (project / "scenes/props/nature-kit/tree_pine.tscn").read_text()


def test_search_interleaves_providers():
    class Fake:
        def __init__(self, name, ids):
            self.name, self.ids = name, ids

        def search(self, query, kind, limit):
            return [AssetRecord(id=i, provider=self.name, name=i, kind="texture", license="CC0", source_url="") for i in self.ids]

    results = search_assets("x", "texture", 4, providers=[Fake("a", ["a1", "a2"]), Fake("b", ["b1", "b2"])])
    assert [r.id for r in results] == ["a1", "b1", "a2", "b2"]


def test_url_downloads_are_allow_listed(tmp_path):
    with pytest.raises(PermissionError):
        fetch_allowed_url("https://evil.example/model.glb", tmp_path)
    with pytest.raises(PermissionError):
        fetch_allowed_url("http://kenney.nl/a.glb", tmp_path)
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=zip_bytes({"a/model.glb": b"x", "readme.txt": b"y"}))))
    saved = fetch_allowed_url("https://kenney.nl/media/pack.zip", tmp_path, client=client)
    assert [p.name for p in saved] == ["model.glb"]


def test_generated_sfx_and_textures(tmp_path):
    tools = {t.name: t for t in make_generate_tools(tmp_path)}
    for kind in SFX:
        path = tools["generate_sfx"].invoke({"kind": kind})
        assert path == f"res://audio/sfx/{kind}.wav"
    with wave.open(str(tmp_path / "audio/sfx/coin.wav")) as handle:
        assert handle.getframerate() == 22050 and handle.getnframes() > 1000
    assert "Unknown kind" in tools["generate_sfx"].invoke({"kind": "laser-cannon"})
    assert tools["generate_texture"].invoke({"kind": "bricks", "name": "wall"}) == "res://assets/generated/wall.png"
    assert synth_texture("rock", (100, 100, 100)).size == (256, 256)


def test_scale_normalisation_and_texture_downscale(tmp_path):
    from gamefactory.content.assemble import downscale_images, normalised_scale

    assert normalised_scale([30.0, 4.0, 4.0]) == 0.3 and normalised_scale([0.1, 0.1, 0.1]) == 8.0 and normalised_scale([1.5, 1.0, 1.0]) == 1.0 and normalised_scale([]) == 1.0
    Image.new("RGB", (2048, 1024), (10, 120, 30)).save(tmp_path / "big.jpg")
    Image.new("RGB", (256, 256), (10, 120, 30)).save(tmp_path / "small.png")
    (tmp_path / "broken.png").write_bytes(b"not an image")
    assert downscale_images(tmp_path, 512) == ["big.jpg"]
    assert max(Image.open(tmp_path / "big.jpg").size) == 512
