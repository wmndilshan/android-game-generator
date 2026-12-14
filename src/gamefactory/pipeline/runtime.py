"""Shared agent runtime: LLM streaming, project snapshots, option helpers."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List

from langchain_core.messages import HumanMessage, SystemMessage

from gamefactory.core.events import emit
from gamefactory.pipeline.llm import get_chat_model, llm_available, provider
from gamefactory.pipeline.state import FactoryState

def _options(state: FactoryState) -> Dict[str, Any]:
    return state.get("options", {})



def _use_llm(state: FactoryState) -> bool:
    return llm_available() and not _options(state).get("offline")



def _system(text: str) -> SystemMessage:
    """Mark the long, stable instructions as cacheable when the provider supports prompt caching."""
    if provider() == "anthropic":
        return SystemMessage(content=[{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}])
    return SystemMessage(content=text)



def _target(args: Dict[str, Any]) -> str:
    for key in ("path", "query", "url", "asset_id", "kind", "id", "package"):
        if key in args:
            return str(args[key])[:120]
    return ""



def _emit_message(message: Any) -> str:
    """Translate one LangChain message into UI events; returns assistant text if any."""
    kind = getattr(message, "type", "")
    if kind == "ai":
        text = message.content if isinstance(message.content, str) else " ".join(b.get("text", "") for b in message.content if isinstance(b, dict))
        if text.strip():
            emit("message", {"role": "assistant", "text": text.strip()})
        for call in getattr(message, "tool_calls", []) or []:
            emit("tool.started", {"id": call["id"], "name": call["name"], "target": _target(call.get("args", {}))}, key=f"ts:{call['id']}")
        return text.strip()
    if kind == "tool":
        content = message.content if isinstance(message.content, str) else str(message.content)
        emit(
            "tool.finished",
            {"id": message.tool_call_id, "name": message.name, "ok": getattr(message, "status", "success") != "error", "summary": content[:200]},
            key=f"tf:{message.tool_call_id}",
        )
    return ""



RATE_LIMIT_MARKERS = ("RateLimit", "RESOURCE_EXHAUSTED", "429")

RATE_LIMIT_BACKOFF_SECONDS = (30, 60, 120)



def _stream_agent(tools: list, system_text: str, request: str, recursion_limit: int, response_format: Any = None) -> tuple:
    """Run the agent, waiting out provider rate limits instead of failing the whole todo."""
    for delay in (*RATE_LIMIT_BACKOFF_SECONDS, None):
        try:
            return _stream_agent_once(tools, system_text, request, recursion_limit, response_format)
        except Exception as error:
            limited = any(marker in f"{type(error).__name__} {error}" for marker in RATE_LIMIT_MARKERS)
            if not limited or delay is None:
                raise
            emit("message", {"role": "assistant", "text": f"The model is rate limited; retrying in {delay}s."})
            time.sleep(delay)
    raise RuntimeError("unreachable")



def _stream_agent_once(tools: list, system_text: str, request: str, recursion_limit: int, response_format: Any = None) -> tuple:
    from langchain.agents import create_agent
    from langchain.agents.structured_output import ToolStrategy

    # Tool-calling structured output works on every provider; native JSON-schema mode does not (e.g. DeepSeek).
    strategy = ToolStrategy(response_format) if response_format is not None else None
    agent = create_agent(get_chat_model("code"), tools=tools, system_prompt=_system(system_text), response_format=strategy)
    last_text, structured = "", None
    for update in agent.stream({"messages": [HumanMessage(request)]}, config={"recursion_limit": recursion_limit}, stream_mode="updates"):
        for payload in update.values():
            if not isinstance(payload, dict):
                continue
            for message in payload.get("messages") or []:
                text = _emit_message(message)
                last_text = text or last_text
            structured = payload.get("structured_response", structured)
    return last_text, structured



def _run_agent(tools: list, system_text: str, request: str, recursion_limit: int = 80) -> str:
    return _stream_agent(tools, system_text, request, recursion_limit)[0]



def _snapshot(project: Path) -> Dict[str, str]:
    import hashlib

    return {
        p.relative_to(project).as_posix(): hashlib.md5(p.read_bytes()).hexdigest()
        for p in project.rglob("*")
        if p.is_file() and p.suffix in {".gd", ".tscn", ".tres", ".gdshader"} and ".godot" not in p.parts
    }



def _changed(before: Dict[str, str], after: Dict[str, str]) -> List[str]:
    return sorted(path for path in after if before.get(path) != after[path]) + sorted(f"-{path}" for path in before if path not in after)



def _slug(title: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in title.lower()).strip("-") or "game"


