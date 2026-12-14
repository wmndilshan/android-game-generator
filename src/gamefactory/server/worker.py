"""Deprecated: use gamefactory.api.worker."""
from gamefactory.api.worker import *  # noqa: F401,F403
from gamefactory.api.worker import main

if __name__ == "__main__":
    raise SystemExit(main())
