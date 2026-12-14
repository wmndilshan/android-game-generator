import io
import json
import os
import re
import subprocess
import time
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

import httpx

from gamefactory.assets.models import AssetRecord
from gamefactory.assets.providers.base import AssetProvider

API = "https://api.sketchfab.com/v3"
LICENSES = {"cc0": "CC0", "by": "CC-BY"}
HEADERS = {"User-Agent": "gamefactory/0.1"}
BLOCKED = {"sexy", "nsfw", "nude", "naked", "bikini", "booty", "lingerie", "erotic", "hentai", "gore", "porn", "ecchi", "boobs"}
REAL = {"photorealistic", "realistic", "archviz", "people", "visualization", "scan", "casual", "game-ready", "pbr"}
UNREAL = {"galaxy", "robot", "mech", "alien", "astronaut", "armor", "armour", "anime", "cartoon", "monster", "zombie", "fantasy", "cyborg", "android", "gynoid", "demon", "chibi", "stylized", "furry", "superhero", "batman", "naruto", "psx", "lowpoly", "low-poly", "pixel"}
PERSON = {"man", "woman", "boy", "girl", "male", "female", "person", "lady", "guy", "elder", "child", "kid"}
FILLER = {"realistic", "photorealistic", "young", "casual", "clothes", "outfit", "wearing", "person", "human", "character", "adult"}
MAX_ARCHIVE_MB = {"low": 25, "standard": 60, "high": 120}


def token() -> Optional[str]:
    return os.environ.get("SKETCHFAB_API_TOKEN") or None


def token_available() -> bool:
    return token() is not None


class SketchfabProvider(AssetProvider):
    """Downloadable CC0 / CC-BY models from Sketchfab, including rigged and animated realistic characters (needs an API token to download)."""

    name = "sketchfab"

    def __init__(self, client: Optional[httpx.Client] = None, tier: Optional[str] = None, max_faces: Optional[int] = None):
        self.client = client
        self.tier = tier or os.environ.get("GAMEFACTORY_TIER", "standard")
        self.max_faces = max_faces or {"low": 15_000, "standard": 60_000, "high": 120_000}.get(self.tier, 60_000)

    def search(self, query: str, kind: Optional[str] = None, limit: int = 8) -> List[AssetRecord]:
        if kind not in ("character", "model"):
            return []
        found: List[Dict[str, Any]] = []
        variants = [query] if kind != "character" else self._variants(query)
        for license_slug, variant in [(lic, v) for v in variants for lic in ("cc0", "by")]:
            if len({item["uid"] for item in found}) >= limit * 3:
                break
            params = {"type": "models", "q": variant, "downloadable": "true", "license": license_slug, "sort_by": "-likeCount", "count": min(max(limit * 3, 10), 24)}
            if kind == "character":
                params["animated"] = "true"
            try:
                found += [{**item, "_license": license_slug} for item in self._get_search(params).get("results", [])]
            except (IOError, ValueError):
                continue
        records = []
        cap = MAX_ARCHIVE_MB[self.tier] * 1_000_000
        wanted = {w for w in re.findall(r"[a-z]+", query.lower()) if w not in FILLER}
        human = {"humanoid", "human", "people", "person", "rigged", "realistic", "scan", "character", "woman", "man", "girl", "boy", "female", "male"}

        def _words(item: Dict[str, Any]) -> set:
            return {t.get("name", "").lower() for t in item.get("tags", [])} | set(re.findall(r"[a-z]+", item.get("name", "").lower()))

        def relevance(item: Dict[str, Any]) -> int:
            tags = _words(item)
            return len(tags & wanted) * 10 + len(tags & human) * 3 + len(tags & REAL) * 6 - len(tags & UNREAL) * 12

        if kind == "character" and wanted:
            found = [item for item in found if relevance(item) >= 10 and (_words(item) & human)]
            found = [item for item in found if not ({t.get('name', '').lower() for t in item.get('tags', [])} | set(re.findall(r'[a-z]+', item.get('name', '').lower()))) & UNREAL] or found
        for item in sorted(found, key=lambda m: (-relevance(m), -int(m.get("likeCount") or 0))):
            faces = int(item.get("faceCount") or 0)
            archive = int(((item.get("archives") or {}).get("gltf") or {}).get("size") or 0)
            license_key = item.get("_license", "")
            words = {t.get("name", "").lower() for t in item.get("tags", [])} | set(re.findall(r"[a-z]+", item.get("name", "").lower()))
            if words & BLOCKED or any(r.id == item["uid"] for r in records):
                continue
            if not license_key or license_key not in LICENSES or (faces and faces > self.max_faces) or (archive and archive > cap):
                continue
            records.append(
                AssetRecord(
                    id=item["uid"],
                    provider=self.name,
                    name=item.get("name", item["uid"]),
                    kind=kind,
                    license=LICENSES[license_key],
                    source_url=item.get("viewerUrl", f"https://sketchfab.com/3d-models/{item['uid']}"),
                    author=(item.get("user") or {}).get("displayName", ""),
                    tags=[t.get("name", "") for t in item.get("tags", [])][:10],
                    polycount=faces,
                )
            )
            if len(records) >= limit:
                break
        return records

    @staticmethod
    def _variants(query: str) -> List[str]:
        """Sketchfab ANDs every word, so long descriptive queries find nothing: fall back to the key nouns."""
        words = re.findall(r"[a-z]+", query.lower())
        core = [w for w in words if w not in FILLER] or words
        nouns = [w for w in core if w in PERSON]
        variants = [" ".join(words), " ".join(core), " ".join(nouns + [w for w in core if w not in PERSON][:1]), nouns[0] if nouns else (core[-1] if core else "")]
        return [v for i, v in enumerate(variants) if v and v not in variants[:i]]

    def _curl(self, url: str, headers: Optional[Dict[str, str]] = None, timeout: int = 90) -> bytes:
        """Sketchfab's CDN answers non-browser TLS fingerprints (httpx/urllib) with an empty 202, so API calls go through curl."""
        command = ["curl", "-sS", "-L", "-m", str(timeout), "-A", "gamefactory/0.1", "-w", "\n%{http_code}"]
        for key, value in (headers or {}).items():
            command += ["-H", f"{key}: {value}"]
        result = subprocess.run([*command, url], capture_output=True, timeout=timeout + 15)
        body, _, status = result.stdout.rpartition(b"\n")
        if result.returncode != 0 or not status.strip().isdigit():
            raise IOError(f"curl failed for {url}: {result.stderr.decode(errors='replace')[:200]}")
        code = int(status)
        if code in (401, 403):
            raise PermissionError(f"Sketchfab refused the request ({code})")
        if code >= 400:
            raise IOError(f"Sketchfab returned {code}")
        return body

    def _get_search(self, params: Dict[str, Any]) -> Dict[str, Any]:
        for _ in range(6):
            body = self._curl(f"{API}/search?{urlencode(params)}", timeout=40)
            if body.strip():
                return json.loads(body)
            time.sleep(1.5)
        raise IOError("Sketchfab search did not return results in time")

    def download(self, asset: AssetRecord, destination: Path, resolution: str = "1k") -> AssetRecord:
        api_token = token()
        if not api_token:
            raise PermissionError("SKETCHFAB_API_TOKEN is not set (create one at sketchfab.com/settings#password)")
        info = json.loads(self._curl(f"{API}/models/{asset.id}/download", {"Authorization": f"Token {api_token}"}))
        link = (info.get("gltf") or {}).get("url")
        if not link:
            raise IOError(f"{asset.id}: no glTF archive offered")
        archive_bytes = self._curl(link, timeout=600)
        root = destination / asset.id
        root.mkdir(parents=True, exist_ok=True)
        files = self._extract(archive_bytes, root)
        if not any(f.endswith((".gltf", ".glb")) for f in files):
            raise IOError(f"{asset.id}: archive has no glTF scene")
        asset.files, asset.local_dir, asset.resolution = sorted(files), str(root), resolution
        return asset

    @staticmethod
    def _extract(content: bytes, root: Path) -> List[str]:
        written: List[str] = []
        with zipfile.ZipFile(io.BytesIO(content)) as bundle:
            for member in bundle.namelist():
                if member.endswith("/") or member.startswith("__MACOSX"):
                    continue
                relative = re.sub(r"^[^/]+/(?=scene\.|textures/|source/)", "", member) if member.count("/") > 1 else member
                target = (root / relative).resolve()
                if root.resolve() not in target.parents:
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(bundle.read(member))
                written.append(str(target.relative_to(root.resolve())))
        return written
