import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional

import httpx

from gamefactory.assets.models import AssetRecord
from gamefactory.assets.providers.base import AssetProvider
from gamefactory.core.config import STATE_ROOT

API = "https://api.polyhaven.com"
CATALOG_TTL_SECONDS = 24 * 3600
MIN_SCORE = 3  # one name-token match, or three tag/category matches
KIND_TO_TYPE = {"hdri": "hdris", "texture": "textures", "model": "models"}
TEXTURE_MAPS = ("Diffuse", "nor_gl", "Rough", "AO")
HEADERS = {"User-Agent": "gamefactory/0.1 (+https://github.com/godotengine/godot)"}


def _tokens(text: str) -> set:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


class PolyHavenProvider(AssetProvider):
    """CC0 models, PBR textures and HDRIs from polyhaven.com."""

    name = "polyhaven"

    def __init__(self, cache_dir: Optional[Path] = None, client: Optional[httpx.Client] = None):
        self.cache_dir = cache_dir or STATE_ROOT / ".cache" / "polyhaven"
        self.client = client or httpx.Client(headers=HEADERS, timeout=60, follow_redirects=True, transport=httpx.HTTPTransport(retries=3))

    def _catalog(self, kind: str) -> Dict[str, dict]:
        cache = self.cache_dir / f"catalog_{kind}.json"
        if cache.exists() and time.time() - cache.stat().st_mtime < CATALOG_TTL_SECONDS:
            return json.loads(cache.read_text())
        response = self.client.get(f"{API}/assets", params={"t": KIND_TO_TYPE[kind]})
        response.raise_for_status()
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(response.text)
        return response.json()

    def search(self, query: str, kind: Optional[str] = None, limit: int = 8) -> List[AssetRecord]:
        wanted = _tokens(query)
        scored = []
        if kind and kind not in KIND_TO_TYPE:
            return []
        for asset_kind in [kind] if kind else ["model", "texture", "hdri"]:
            for asset_id, meta in self._catalog(asset_kind).items():
                name_tokens = _tokens(meta.get("name", "") + " " + asset_id)
                tag_tokens = _tokens(" ".join(meta.get("tags", []) + meta.get("categories", [])))
                score = 3 * len(wanted & name_tokens) + len(wanted & tag_tokens)
                if score >= MIN_SCORE:
                    scored.append((score, -meta.get("polycount", 0) if asset_kind == "model" else 0, asset_kind, asset_id, meta))
        scored.sort(key=lambda item: item[:2], reverse=True)
        return [self._record(asset_id, asset_kind, meta) for _, _, asset_kind, asset_id, meta in scored[:limit]]

    def _record(self, asset_id: str, kind: str, meta: dict) -> AssetRecord:
        return AssetRecord(
            id=asset_id,
            provider=self.name,
            name=meta.get("name", asset_id),
            kind=kind,
            license="CC0",
            source_url=f"https://polyhaven.com/a/{asset_id}",
            author=", ".join(meta.get("authors", {})),
            tags=meta.get("tags", [])[:10],
            dimensions_m=[round(d / 1000, 2) for d in meta.get("dimensions", [])[:3]] if kind == "model" else [],
            polycount=int(meta.get("polycount", 0) or 0),
        )

    def download(self, asset: AssetRecord, destination: Path, resolution: str = "1k") -> AssetRecord:
        asset.resolution = resolution
        files = self.client.get(f"{API}/files/{asset.id}")
        files.raise_for_status()
        plan = self._plan(asset, files.json(), resolution)
        root = destination / asset.id
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(lambda item: self._fetch(item[1], root / item[0]), plan.items()))
        asset.files = sorted(plan)
        asset.local_dir = str(root)
        return asset

    def _plan(self, asset: AssetRecord, listing: dict, resolution: str) -> Dict[str, dict]:
        if asset.kind == "model":
            gltf = listing["gltf"][resolution if resolution in listing["gltf"] else min(listing["gltf"])]["gltf"]
            return {f"{asset.id}.gltf": gltf, **gltf.get("include", {})}
        if asset.kind == "texture":
            plan = {}
            for map_name in TEXTURE_MAPS:
                sizes = listing.get(map_name, {})
                chosen = sizes.get(resolution) or sizes.get(min(sizes, default=""), {})
                if "jpg" in chosen:
                    plan[f"{asset.id}_{map_name.lower()}.jpg"] = chosen["jpg"]
            return plan
        sizes = listing["hdri"]
        chosen = sizes.get(resolution) or sizes[min(sizes)]
        return {f"{asset.id}.hdr": chosen["hdr"]}

    def _fetch(self, entry: dict, target: Path, attempts: int = 4) -> None:
        for attempt in range(attempts):
            try:
                return self._fetch_once(entry, target)
            except (httpx.TransportError, httpx.HTTPStatusError, IOError):
                if attempt == attempts - 1:
                    raise
                time.sleep(1.5 * (attempt + 1))

    def _fetch_once(self, entry: dict, target: Path) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        expected = entry.get("md5")
        if target.exists() and (not expected or hashlib.md5(target.read_bytes()).hexdigest() == expected):
            return
        digest = hashlib.md5()
        with self.client.stream("GET", entry["url"]) as response:
            response.raise_for_status()
            with target.open("wb") as handle:
                for chunk in response.iter_bytes():
                    digest.update(chunk)
                    handle.write(chunk)
        if expected and digest.hexdigest() != expected:
            target.unlink(missing_ok=True)
            raise IOError(f"checksum mismatch for {entry['url']}")
