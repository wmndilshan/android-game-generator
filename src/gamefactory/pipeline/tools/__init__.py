"""Tool factories used by authoring / research / art agents."""

__all__ = ["make_asset_tools", "make_generate_tools", "make_project_tools", "make_research_tools"]


def __getattr__(name: str):
    if name == "make_asset_tools":
        from gamefactory.pipeline.tools.assets import make_asset_tools

        return make_asset_tools
    if name == "make_generate_tools":
        from gamefactory.pipeline.tools.generate import make_generate_tools

        return make_generate_tools
    if name == "make_project_tools":
        from gamefactory.pipeline.tools.project import make_project_tools

        return make_project_tools
    if name == "make_research_tools":
        from gamefactory.pipeline.tools.research import make_research_tools

        return make_research_tools
    raise AttributeError(name)
