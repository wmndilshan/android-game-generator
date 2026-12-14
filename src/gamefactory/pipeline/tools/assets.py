from pathlib import Path
from typing import List, Optional

from langchain_core.tools import BaseTool, tool

from gamefactory.assets.library import download_asset, fetch_allowed_url, save_manifest
from gamefactory.assets.library import search_assets as library_search
from gamefactory.assets.models import AssetRecord
from gamefactory.core.config import PROJECT_PATH
from gamefactory.content.assemble import import_project_assets, install_asset, write_credits


def make_asset_tools(project: Path = PROJECT_PATH, installed: Optional[List[AssetRecord]] = None) -> List[BaseTool]:
    installed = installed if installed is not None else []

    @tool
    def search_assets(query: str, kind: str = "model") -> str:
        """Search CC0 game assets. kind: model (single props), pack (3D kits with many ready scenes), texture (PBR materials), hdri (skies), audio (sound packs). Returns ids to pass to install_asset."""
        results = library_search(query, kind, limit=6)
        if not results:
            return "No matching licensed assets. Use Godot primitive meshes with StandardMaterial3D instead."
        return "\n".join(f"{a.id} | {a.name} | {a.kind} | {a.license} | size_m={a.dimensions_m}" for a in results)

    @tool("install_asset")
    def install_asset_tool(asset_id: str, kind: str = "model") -> str:
        """Download an asset by id (from search_assets) and install it into the project. Models become res://scenes/props/<id>.tscn, textures res://materials/<id>.tres."""
        match = next((a for a in library_search(asset_id.replace("_", " "), kind, limit=10) if a.id == asset_id), None)
        if not match:
            return f"Asset {asset_id} not found."
        record = download_asset(match)
        installed.append(record)
        paths = install_asset(record, project)
        save_manifest(installed)
        write_credits(installed, project)
        import_project_assets(project)
        return "Installed: " + ", ".join(f"{k}={v}" for k, v in paths.items())

    @tool
    def download_url_asset(url: str, name: str) -> str:
        """Download a file or zip found via web_search into res://assets/downloads/<name>/. Only CC0-hosting domains (polyhaven, ambientcg, kenney) are accepted."""
        try:
            paths = fetch_allowed_url(url, project / "assets" / "downloads" / name)
        except (PermissionError, ValueError, OSError) as error:
            return f"Refused: {error}"
        return "Saved: " + ", ".join(f"res://{p.relative_to(project).as_posix()}" for p in paths[:40])

    return [search_assets, install_asset_tool, download_url_asset]
