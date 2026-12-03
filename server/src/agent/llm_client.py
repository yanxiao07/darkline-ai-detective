"""OpenAI-compatible chat model factory.

The application deliberately uses LangChain's ``ChatOpenAI`` adapter for both
OpenAI and compatible gateways. Gateways do not all agree on the newer token
parameter name, so the compatibility choice is kept at this boundary instead
of leaking provider conditionals into every agent.
"""
from collections.abc import Mapping
from typing import Any, Literal
from urllib.parse import urlsplit

from langchain_openai import ChatOpenAI

from src.config import get_llm_config

CompatibilityMode = Literal["auto", "modern", "legacy"]
_ChatOpenAI = ChatOpenAI


def normalize_base_url(value: str) -> str:
    """Normalize a user-entered API root without changing its provider path."""
    url = str(value or "").strip().rstrip("/")
    for suffix in ("/chat/completions", "/responses"):
        if url.lower().endswith(suffix):
            url = url[: -len(suffix)].rstrip("/")
    return url


def _model_name(config: Mapping[str, Any]) -> str:
    return str(config.get("model", "")).strip().lower()


def _is_reasoning_model(config: Mapping[str, Any]) -> bool:
    """Return true for model families that commonly reject temperature."""
    model = _model_name(config).rsplit("/", 1)[-1]
    return (
        model.startswith(("o1", "o3", "o4"))
        or (model.startswith("gpt-5") and "chat" not in model)
    )


def _is_openai_endpoint(config: Mapping[str, Any]) -> bool:
    return "api.openai.com" in normalize_base_url(str(config.get("base_url", ""))).lower()


class UnsupportedChatModel(ValueError):
    """A configured endpoint/model uses a non-chat protocol."""


def _is_direct_dashscope(config: Mapping[str, Any]) -> bool:
    endpoint = normalize_base_url(str(config.get("base_url", "")))
    host = urlsplit(endpoint).hostname or ""
    return host in {"dashscope.aliyuncs.com", "dashscope-intl.aliyuncs.com"} or host.endswith(".maas.aliyuncs.com")


def supports_generation_json_object(config: Mapping[str, Any]) -> bool:
    if not _is_direct_dashscope(config):
        return False
    options = config.get('extra_body') or {}
    if options.get('enable_thinking') or options.get('reasoning_effort'):
        return False
    return _model_name(config) in {'kimi-k3.1-pro', 'deepseek-v4.1-flash', 'deepseek-v4.1-flash-1017'}


def _uses_fixed_sampling(config: Mapping[str, Any]) -> bool:
    model = _model_name(config).rsplit("/", 1)[-1]
    return _is_direct_dashscope(config) and model in {"kimi-k3", "kimi-k3.1-pro", "kimi-k3.1-pro-highspeed"}


def resolve_compatibility_mode(config: Mapping[str, Any]) -> CompatibilityMode:
    requested = str(config.get("compatibility_mode", "auto")).strip().lower()
    if requested in {"modern", "legacy"}:
        return requested  # type: ignore[return-value]

    # Official OpenAI and modern reasoning models use the current parameter.
    # Older-compatible gateways default to max_tokens because many of them
    # reject max_completion_tokens even though they advertise OpenAI protocol.
    if _is_openai_endpoint(config) or _is_reasoning_model(config):
        return "modern"
    return "legacy"


def _provider_options(config: Mapping[str, Any]) -> dict[str, Any]:
    """Return provider-specific options without affecting other gateways."""
    options = dict(config.get("extra_body") or {})
    model = _model_name(config).rsplit("/", 1)[-1]
    base_url = normalize_base_url(str(config.get("base_url", ""))).lower()
    if model.startswith("qwen") and "dashscope.aliyuncs.com" in base_url:
        # DashScope Qwen thinking can consume a small structured-output budget
        # before emitting content. Only apply this to the direct endpoint;
        # relays may reject the vendor-specific field.
        options.setdefault("enable_thinking", False)
    dashscope_deepseek_flash = _is_direct_dashscope(config) and model in {
        "deepseek-v4.1-flash", "deepseek-v4.1-flash-1017",
    }
    if (_uses_fixed_sampling(config) or dashscope_deepseek_flash) and "reasoning_effort" not in options:
        # Keep the stage output budget available for the structured answer.
        options.setdefault("enable_thinking", False)
    return {"extra_body": options} if options else {}


def _legacy_chat_openai_class():
    """Create a compatible ChatOpenAI subclass for old relay token names."""
    class LegacyChatOpenAI(_ChatOpenAI):
        def _get_request_payload(self, input_: Any, *, stop=None, **kwargs: Any) -> dict:
            payload = super()._get_request_payload(input_, stop=stop, **kwargs)
            if "max_completion_tokens" in payload:
                payload["max_tokens"] = payload.pop("max_completion_tokens")
            return payload

    return LegacyChatOpenAI


def build_llm_from_config(
    config: Mapping[str, Any],
    *,
    temperature: float | None = None,
    streaming: bool = False,
    timeout: float | None = None,
    max_retries: int | None = None,
) -> ChatOpenAI:
    """Build a ChatOpenAI-compatible model from a validated config mapping."""
    if _model_name(config) in {"decision-model", "decision-model-preview"} and _is_direct_dashscope(config):
        raise UnsupportedChatModel("阿里云决策模型仅支持分类和评分。案件创作与人物聊天需要文本生成模型。")
    mode = resolve_compatibility_mode(config)
    model_temperature = config.get("temperature", 0.85) if temperature is None else temperature
    if _is_reasoning_model(config) or _uses_fixed_sampling(config):
        model_temperature = None

    kwargs: dict[str, Any] = {
        "model": str(config.get("model", "")).strip(),
        # The SDK requires a nonempty value even for keyless local servers.
        # A dummy value also prevents it from consulting unrelated env secrets.
        "api_key": str(config.get("api_key", "")) or 'not-required',
        "base_url": normalize_base_url(str(config.get("base_url", ""))),
        "temperature": model_temperature,
        "max_tokens": int(config.get("max_tokens", 4096)),
        "streaming": streaming,
        **_provider_options(config),
    }
    if timeout is not None:
        kwargs["timeout"] = timeout
    if max_retries is not None:
        kwargs["max_retries"] = max_retries

    # Keep monkeypatching the public factory possible in tests and integrations.
    # In normal execution the legacy adapter subclasses the real ChatOpenAI.
    if mode == "legacy" and isinstance(ChatOpenAI, type):
        model_class = _legacy_chat_openai_class()
    else:
        model_class = ChatOpenAI
    return model_class(**kwargs)


def build_llm(
    temperature: float | None = None,
    streaming: bool = False,
    timeout: float | None = None,
    max_retries: int | None = None,
) -> ChatOpenAI:
    """Build the currently configured OpenAI-compatible chat model."""
    return build_llm_from_config(
        get_llm_config(),
        temperature=temperature,
        streaming=streaming,
        timeout=timeout,
        max_retries=max_retries,
    )


def content_to_text(content: Any) -> str:
    """Normalize string and OpenAI content-block responses to plain text."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, Mapping):
                text = block.get("text") or block.get("content")
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts).strip()
    return str(content or "").strip()


def extract_usage(response: Any) -> dict[str, int] | None:
    """
    Extract token usage from a LangChain chat response.

    Prefers the provider-reported usage (LangChain ``usage_metadata``),
    falling back to the raw OpenAI ``token_usage`` kwargs. Returns None when
    the provider reports nothing — callers may estimate instead of guessing.
    """
    meta = getattr(response, "usage_metadata", None)
    if isinstance(meta, Mapping):
        input_tokens = int(meta.get("input_tokens") or 0)
        output_tokens = int(meta.get("output_tokens") or 0)
        if input_tokens or output_tokens:
            total = int(meta.get("total_tokens") or (input_tokens + output_tokens))
            return {"input_tokens": input_tokens, "output_tokens": output_tokens, "total_tokens": total}

    usage = (getattr(response, "additional_kwargs", None) or {}).get("token_usage")
    if isinstance(usage, Mapping):
        input_tokens = int(usage.get("prompt_tokens") or 0)
        output_tokens = int(usage.get("completion_tokens") or 0)
        if input_tokens or output_tokens:
            total = int(usage.get("total_tokens") or (input_tokens + output_tokens))
            return {"input_tokens": input_tokens, "output_tokens": output_tokens, "total_tokens": total}
    return None


def get_llm() -> ChatOpenAI:
    return build_llm()
