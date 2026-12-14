from abc import ABC, abstractmethod
from pathlib import Path
from typing import List, Optional

from gamefactory.assets.models import AssetRecord


class AssetProvider(ABC):
    name: str

    @abstractmethod
    def search(self, query: str, kind: Optional[str], limit: int) -> List[AssetRecord]: ...

    @abstractmethod
    def download(self, asset: AssetRecord, destination: Path, resolution: str = "1k") -> AssetRecord: ...
