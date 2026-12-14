import io
import json
import zipfile
from concurrent.futures import ThreadPoolExecutor
from itertools import zip_longest
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx

from gamefactory.assets.models import AssetRecord
from gamefactory.assets.providers import AmbientCGProvider, AssetProvider, KenneyProvider, PolyHavenProvider, SketchfabProvider
from gamefactory.core.config import GAME_DIR, STATE_ROOT

CACHE_DIR = STATE_ROOT / ".cache" / "assets"
MANIFEST_PATH = GAME_DIR / "ir" / "assets.json"


def default_providers() -> List[AssetProvider]:
    return [PolyHavenProvider(), AmbientCGProvider(), KenneyProvider(), SketchfabProvider()]


def search_assets(query: str, kind: Optional[str] = None, limit: int = 8, providers: Optional[List[AssetProvider]] = None, max_polycount: Optional[int] = None) -> List[AssetRecord]:
    per_provider: List[List[AssetRecord]] = []
    for provider in providers or default_providers():
        try:
            per_provider.append([asset for asset in provider.search(query, kind, limit * 3 if max_polycount else limit) if asset.license_ok and (not max_polycount or not asset.polycount or asset.polycount <= max_polycount)])
        except Exception:
            continue
    interleaved = [asset for group in zip_longest(*per_provider) for asset in group if asset]
    return interleaved[:limit]


def download_asset(asset: AssetRecord, providers: Optional[List[AssetProvider]] = None, cache_dir: Path = CACHE_DIR, resolution: str = "1k") -> AssetRecord:
    if not asset.license_ok:
        raise PermissionError(f"{asset.id}: license {asset.license!r} is not allowed")
    provider = next(p for p in providers or default_providers() if p.name == asset.provider)
    return provider.download(asset, cache_dir / provider.name / asset.kind / resolution, resolution)


def download_many(assets: List[AssetRecord], providers: Optional[List[AssetProvider]] = None, resolution: str = "1k") -> Tuple[List[AssetRecord], List[str]]:
    """Download in parallel; one failed asset never aborts the others."""

    def attempt(asset: AssetRecord) -> Tuple[Optional[AssetRecord], Optional[str]]:
        try:
            return download_asset(asset, providers, resolution=resolution), None
        except Exception as error:
            return None, f"{asset.id}: {error}"

    with ThreadPoolExecutor(max_workers=3) as pool:
        outcomes = list(pool.map(attempt, assets))
    return [record for record, _ in outcomes if record], [failure for _, failure in outcomes if failure]


def save_manifest(assets: List[AssetRecord], path: Path = MANIFEST_PATH) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([asset.to_dict() for asset in assets], indent=2))
    return path


def load_manifest(path: Path = MANIFEST_PATH) -> List[Dict]:
    return json.loads(path.read_text()) if path.exists() else []


ALLOWED_HOSTS = ("polyhaven.com", "polyhaven.org", "ambientcg.com", "kenney.nl")
ALLOWED_SUFFIXES = (".glb", ".gltf", ".bin", ".png", ".jpg", ".jpeg", ".hdr", ".ogg", ".wav", ".mp3")
MAX_DOWNLOAD_BYTES = 60 * 1024 * 1024


def fetch_allowed_url(url: str, destination: Path, client: Optional[httpx.Client] = None) -> List[Path]:
    """Download a file (or the usable files of a zip) from a CC0-hosting domain."""
    host = urlparse(url).hostname or ""
    if urlparse(url).scheme != "https" or not any(host == h or host.endswith("." + h) for h in ALLOWED_HOSTS):
        raise PermissionError(f"{host or url} is not an allowed CC0 asset host ({', '.join(ALLOWED_HOSTS)})")
    http = client or httpx.Client(timeout=90, follow_redirects=True, headers={"User-Agent": "gamefactory/0.1"})
    response = http.get(url)
    response.raise_for_status()
    if len(response.content) > MAX_DOWNLOAD_BYTES:
        raise ValueError("download is larger than 60 MB")
    destination.mkdir(parents=True, exist_ok=True)
    saved: List[Path] = []
    if zipfile.is_zipfile(io.BytesIO(response.content)):
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            for member in archive.namelist():
                if member.lower().endswith(ALLOWED_SUFFIXES):
                    target = destination / Path(member).name
                    target.write_bytes(archive.read(member))
                    saved.append(target)
    else:
        name = Path(urlparse(url).path).name or "download"
        if not name.lower().endswith(ALLOWED_SUFFIXES):
            raise ValueError(f"{name}: unsupported file type")
        target = destination / name
        target.write_bytes(response.content)
        saved.append(target)
    return saved
