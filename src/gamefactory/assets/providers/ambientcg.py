import io
import zipfile
from pathlib import Path
from typing import List, Optional

import httpx

from gamefactory.assets.models import AssetRecord
from gamefactory.assets.providers.base import AssetProvider

API = "https://ambientcg.com/api/v2/full_json"
SUFFIX_MAP = {"_Color": "diffuse", "_NormalGL": "nor_gl", "_Roughness": "rough", "_AmbientOcclusion": "ao"}
HEADERS = {"User-Agent": "gamefactory/0.1"}


class AmbientCGProvider(AssetProvider):
    """CC0 PBR materials from ambientcg.com."""

    name = "ambientcg"

    def __init__(self, client: Optional[httpx.Client] = None):
        self.client = client or httpx.Client(headers=HEADERS, timeout=90, follow_redirects=True, transport=httpx.HTTPTransport(retries=3))
        self._links = {}

    def search(self, query: str, kind: Optional[str] = None, limit: int = 8) -> List[AssetRecord]:
        if kind not in (None, "texture"):
            return []
        response = self.client.get(API, params={"q": query, "type": "Material", "include": "downloadData", "limit": limit, "sort": "Popular"})
        response.raise_for_status()
        records = []
        for item in response.json().get("foundAssets", []):
            downloads = item["downloadFolders"]["default"]["downloadFiletypeCategories"].get("zip", {}).get("downloads", [])
            links = {d["attribute"]: d["downloadLink"] for d in downloads if d["attribute"].endswith("-JPG")}
            if "1K-JPG" not in links:
                continue
            self._links[item["assetId"]] = links
            records.append(
                AssetRecord(
                    id=item["assetId"],
                    provider=self.name,
                    name=item.get("displayName", item["assetId"]),
                    kind="texture",
                    license="CC0",
                    source_url=f"https://ambientcg.com/view?id={item['assetId']}",
                    author="ambientCG",
                    tags=item.get("tags", [])[:10],
                )
            )
        return records

    def download(self, asset: AssetRecord, destination: Path, resolution: str = "1k") -> AssetRecord:
        attribute = f"{resolution.upper()}-JPG"
        links = self._links.get(asset.id, {})
        link = links.get(attribute) or links.get("1K-JPG") or f"https://ambientcg.com/get?file={asset.id}_{attribute}.zip"
        asset.resolution = resolution
        response = self.client.get(link)
        response.raise_for_status()
        root = destination / asset.id
        root.mkdir(parents=True, exist_ok=True)
        files = []
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            for member in archive.namelist():
                marker = next((m for m in ("_1K-JPG", "_2K-JPG", "_4K-JPG") if m in member), "")
                stem = Path(member).stem.split(marker)[-1] if marker else ""
                suffix = next((s for s in SUFFIX_MAP if stem == s), None)
                if suffix and member.endswith(".jpg"):
                    target = root / f"{asset.id}_{SUFFIX_MAP[suffix]}.jpg"
                    target.write_bytes(archive.read(member))
                    files.append(target.name)
        if not files:
            raise IOError(f"{asset.id}: no usable texture maps in archive")
        asset.files, asset.local_dir = sorted(files), str(root)
        return asset
