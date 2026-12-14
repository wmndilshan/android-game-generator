import os
import threading
from typing import Any, Dict, Optional

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel

from gamefactory.core.config import ROOT  # noqa: F401  (loads .env)

DEFAULT_MODELS = {
    "anthropic": {"fast": "claude-haiku-5-5", "code": "claude-sonnet-5-5"},
    "openai": {"fast": "gpt-4.1-mini", "code": "gpt-4.1"},
    "deepseek": {"fast": "deepseek-chat", "code": "deepseek-chat"},
    "google": {"fast": "gemini-2.5-flash", "code": "gemini-2.5-flash"},
}
VISION_PROVIDERS = ("anthropic", "openai", "google")
DEEPSEEK_URL = "https://api.deepseek.com"
KEY_ENV = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "deepseek": "DEEPSEEK_API_KEY", "google": "GEMINI_API_KEY"}


class BudgetExceeded(RuntimeError):
    pass


class UsageTracker(BaseCallbackHandler):
    """Counts model calls and tokens across a run and enforces a call budget."""

    def __init__(self, max_calls: int = 60):
        self.max_calls = max_calls
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self._lock = threading.Lock()

    def on_chat_model_start(self, serialized: Dict[str, Any], messages: Any, **kwargs: Any) -> None:
        with self._lock:
            if self.calls >= self.max_calls:
                raise BudgetExceeded(f"LLM call budget of {self.max_calls} exhausted")
            self.calls += 1

    def on_llm_end(self, response: Any, **kwargs: Any) -> None:
        for generations in response.generations:
            for generation in generations:
                usage = getattr(getattr(generation, "message", None), "usage_metadata", None) or {}
                with self._lock:
                    self.input_tokens += usage.get("input_tokens", 0)
                    self.output_tokens += usage.get("output_tokens", 0)

    def summary(self) -> Dict[str, int]:
        return {"calls": self.calls, "input_tokens": self.input_tokens, "output_tokens": self.output_tokens}


USAGE = UsageTracker()


def reset_usage(max_calls: int = 60) -> UsageTracker:
    global USAGE
    USAGE = UsageTracker(max_calls)
    return USAGE


def provider() -> Optional[str]:
    forced = os.environ.get("GAMEFACTORY_LLM_PROVIDER")
    if forced:
        return forced if os.environ.get(KEY_ENV.get(forced, ""), "") else None
    return next((name for name, env in KEY_ENV.items() if os.environ.get(env)), None)


def llm_available() -> bool:
    return provider() is not None


_LIMITERS: Dict[str, Any] = {}
DEFAULT_RPM = {"google": 9}


def _rate_limiter(name: str) -> Optional[Any]:
    """Throttle requests per minute so free-tier quotas are not blown by an agent's rapid tool-call turns."""
    rpm = int(os.environ.get("GAMEFACTORY_LLM_RPM", DEFAULT_RPM.get(name, 0)))
    if rpm <= 0:
        return None
    if name not in _LIMITERS:
        from langchain_core.rate_limiters import InMemoryRateLimiter

        _LIMITERS[name] = InMemoryRateLimiter(requests_per_second=rpm / 60, check_every_n_seconds=0.2, max_bucket_size=2)
    return _LIMITERS[name]


def vision_provider() -> Optional[str]:
    """First configured provider that accepts images (DeepSeek's chat models are text-only)."""
    name = provider()
    if name in VISION_PROVIDERS:
        return name
    return next((n for n in VISION_PROVIDERS if os.environ.get(KEY_ENV[n])), None)


def get_vision_model(temperature: float = 0.3) -> Optional[BaseChatModel]:
    name = vision_provider()
    return get_chat_model("code", temperature, provider_name=name) if name else None


def get_chat_model(role: str = "code", temperature: float = 0.2, provider_name: Optional[str] = None) -> BaseChatModel:
    """Return a LangChain chat model for the configured provider; role is 'fast' or 'code'."""
    name = provider_name or provider()
    if not name:
        raise RuntimeError("no LLM configured: set ANTHROPIC_API_KEY, OPENAI_API_KEY, DEEPSEEK_API_KEY or GEMINI_API_KEY")
    model = os.environ.get("GAMEFACTORY_LLM_MODEL") or DEFAULT_MODELS[name][role]
    callbacks = [USAGE]
    limiter = _rate_limiter(name)

    if name == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(model=model, temperature=temperature, max_tokens=8192, timeout=120, max_retries=2, callbacks=callbacks, rate_limiter=limiter)
    if name == "deepseek":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=model, temperature=temperature, max_tokens=8192, base_url=DEEPSEEK_URL, api_key=os.environ["DEEPSEEK_API_KEY"], timeout=240, max_retries=3, callbacks=callbacks)
    if name == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=model, temperature=temperature, timeout=120, max_retries=2, callbacks=callbacks, rate_limiter=limiter)
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(model=model, temperature=temperature, google_api_key=os.environ["GEMINI_API_KEY"], timeout=120, max_retries=2, callbacks=callbacks, rate_limiter=limiter)


def structured(model: BaseChatModel, schema: Any) -> Any:
    """Structured output through tool calling, which every provider supports (DeepSeek rejects native JSON-schema mode)."""
    if type(model).__name__ == "ChatOpenAI":
        return model.with_structured_output(schema, method="function_calling")
    return model.with_structured_output(schema)
