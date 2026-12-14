import operator
from typing import Annotated, Any, Dict, List, TypedDict


class Options(TypedDict, total=False):
    android: bool
    release: bool
    device_serial: str
    use_device: bool
    interactive: bool
    offline: bool
    max_repairs: int
    playtest_steps: int
    max_llm_calls: int
    art_rounds: int
    quality: str
    depth: str


class FactoryState(TypedDict, total=False):
    project_id: str
    mode: str
    request: str
    prompt: str
    brief: Dict[str, Any]
    plan: List[Dict[str, Any]]
    options: Options
    answers: List[Dict[str, str]]
    clarify_questions: List[Dict[str, Any]]
    ir: Dict[str, Any]
    template_id: str
    kit: Dict[str, Any]
    art: Dict[str, Any]
    findings: List[Dict[str, Any]]
    assets: List[Dict[str, Any]]
    asset_notes: List[str]
    validation: Dict[str, Any]
    build: Dict[str, Any]
    device: Dict[str, Any]
    playtest: Dict[str, Any]
    repair_attempts: int
    polish_rounds: int
    polished: bool
    repair_reason: str
    status: str
    report: Dict[str, Any]
    llm_usage: Dict[str, int]
    depth: str
    log: Annotated[List[str], operator.add]
