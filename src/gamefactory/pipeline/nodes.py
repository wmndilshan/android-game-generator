"""Public facade for pipeline stage callables (formerly ``agents.nodes``).

Re-exports the full stage implementation module so graph monkeypatches and
tests can reach helpers like ``WORKSPACE``, ``time``, and ``AGENT_NODES``.
"""

from __future__ import annotations

from gamefactory.pipeline.stages import _impl as _impl

# Mirror the implementation module's public and private attributes.
globals().update({name: getattr(_impl, name) for name in dir(_impl) if not name.startswith("__")})

# Keep explicit names for type checkers / static imports.
from gamefactory.pipeline.stages._impl import (  # noqa: E402,F401
    AGENT_NODES,
    art_capture,
    art_fix,
    art_review,
    build,
    clarify,
    deliver,
    deploy,
    find_assets,
    implement_next,
    iterate,
    plan,
    playtest,
    polish,
    protect_story_engine,
    repair,
    research,
    scaffold,
    understand,
    validate,
    write_story,
)

__all__ = [name for name in globals() if not name.startswith("__")]
