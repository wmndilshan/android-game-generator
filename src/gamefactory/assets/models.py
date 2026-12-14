from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List

KINDS = ("model", "texture", "hdri", "pack", "audio", "character")
ALLOWED_LICENSES = ("CC0", "CC-BY", "CC-BY-SA", "MIT", "Apache-2.0", "Public Domain")


@dataclass
class AssetRecord:
    id: str
    provider: str
    name: str
    kind: str
    license: str
    source_url: str
    author: str = ""
    tags: List[str] = field(default_factory=list)
    dimensions_m: List[float] = field(default_factory=list)
    files: List[str] = field(default_factory=list)
    local_dir: str = ""
    polycount: int = 0
    role: str = ""
    resolution: str = "1k"

    @property
    def attribution_required(self) -> bool:
        return self.license.upper().startswith("CC-BY")

    @property
    def license_ok(self) -> bool:
        return any(self.license.upper().startswith(allowed.upper()) for allowed in ALLOWED_LICENSES)

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["attribution_required"] = self.attribution_required
        return data
