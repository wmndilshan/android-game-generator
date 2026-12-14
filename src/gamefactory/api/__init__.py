"""HTTP API package. Import ``gamefactory.api.app.create_app`` explicitly."""

__all__ = ["create_app"]


def __getattr__(name: str):
    if name == "create_app":
        from gamefactory.api.app import create_app

        return create_app
    raise AttributeError(name)
