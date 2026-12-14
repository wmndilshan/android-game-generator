import io
import re
import time
import zipfile
from pathlib import Path
from typing import Dict, List, Optional

import httpx

from gamefactory.assets.models import AssetRecord
from gamefactory.assets.providers.base import AssetProvider
from gamefactory.core.config import STATE_ROOT

SITE = "https://kenney.nl"
CATEGORIES = {"pack": "3D", "audio": "Audio"}
WANTED = {"pack": (".glb",), "audio": (".ogg", ".wav")}
CATALOG_TTL_SECONDS = 24 * 3600
MAX_FILES = 400
MAX_PAGES = 8
HEADERS = {"User-Agent": "gamefactory/0.1"}


class KenneyProvider(AssetProvider):
    """CC0 3D kits (GLB) and audio packs from kenney.nl, discovered by scraping the public catalogue."""

    name = "kenney"

    def __init__(self, cache_dir: Optional[Path] = None, client: Optional[httpx.Client] = None):
        self.cache_dir = cache_dir or STATE_ROOT / ".cache" / "kenney"
        self.client = client or httpx.Client(headers=HEADERS, timeout=90, follow_redirects=True, transport=httpx.HTTPTransport(retries=3))

    def _slugs(self, kind: str) -> List[str]:
        cache = self.cache_dir / f"catalog_{kind}.txt"
        if cache.exists() and time.time() - cache.stat().st_mtime < CATALOG_TTL_SECONDS:
            return cache.read_text().split()
        slugs: set = set()
        for page in range(1, MAX_PAGES + 1):
            response = self.client.get(f"{SITE}/assets/category:{CATEGORIES[kind]}" + (f"/page:{page}" if page > 1 else ""))
            if response.status_code != 200:
                break
            found = set(re.findall(r"href=['\"]%s/assets/([a-z0-9-]+)['\"]" % re.escape(SITE), response.text))
            if not found - slugs:
                break
            slugs |= found
        slugs = sorted(slugs)
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text("\n".join(slugs))
        return slugs

    def search(self, query: str, kind: Optional[str] = None, limit: int = 8) -> List[AssetRecord]:
        wanted = set(re.findall(r"[a-z0-9]+", query.lower()))
        records = []
        for asset_kind in [kind] if kind else list(CATEGORIES):
            if asset_kind not in CATEGORIES:
                continue
            for slug in self._slugs(asset_kind):
                score = len(wanted & set(slug.split("-")))
                if score:
                    records.append((score, AssetRecord(id=slug, provider=self.name, name=slug.replace("-", " ").title(), kind=asset_kind, license="CC0", source_url=f"{SITE}/assets/{slug}", author="Kenney")))
        records.sort(key=lambda item: -item[0])
        return [record for _, record in records[:limit]]

    def _zip_url(self, slug: str) -> str:
        page = self.client.get(f"{SITE}/assets/{slug}")
        page.raise_for_status()
        match = re.search(r"href=['\"](%s/media/pages/assets/%s/[^'\"]+\.zip)['\"]" % (re.escape(SITE), re.escape(slug)), page.text)
        if not match:
            raise IOError(f"{slug}: download link not found")
        return match.group(1)

    def download(self, asset: AssetRecord, destination: Path, resolution: str = "1k") -> AssetRecord:
        response = self.client.get(self._zip_url(asset.id))
        response.raise_for_status()
        root = destination / asset.id
        root.mkdir(parents=True, exist_ok=True)
        extensions = WANTED[asset.kind]
        seen: Dict[str, str] = {}
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            members = [m for m in archive.namelist() if m.lower().endswith(extensions) and not m.startswith("__MACOSX")]
            for member in sorted(members)[:MAX_FILES]:
                name = re.sub(r"[^a-z0-9._-]+", "_", Path(member).name.lower())
                if name not in seen:
                    (root / name).write_bytes(archive.read(member))
                    seen[name] = member
        if not seen:
            raise IOError(f"{asset.id}: archive has no {extensions} files")
        asset.files, asset.local_dir = sorted(seen), str(root)
        return asset
