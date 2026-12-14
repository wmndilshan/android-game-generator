"""Pipeline stage: release."""
from gamefactory.pipeline.stages._impl import build, deploy, playtest, polish, deliver

__all__ = ['build', 'deploy', 'playtest', 'polish', 'deliver']
