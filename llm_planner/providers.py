import base64
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Protocol


def _load_dotenv_if_present() -> None:
    """Loads key=value pairs from repo `.env` without overriding exported env vars."""
    for candidate in (Path(".env"), Path("backend/.env")):
        if not candidate.exists():
            continue
        try:
            for line in candidate.read_text(encoding="utf-8").splitlines():
                s = line.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                k = k.strip()
                v = v.strip().strip("'\"")
                if k and k not in os.environ:
                    os.environ[k] = v
        except OSError:
            pass


class LLMProvider(Protocol):
    """Pluggable text + multimodal vision LLM provider interface."""

    name: str
    model: str

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        image_path: str | None = None,
        temperature: float = 0.0,
    ) -> str:
        """Executes a chat completion (with optional image attachment) and returns raw text."""
        ...


def _encode_image_b64(image_path: str) -> str:
    return base64.b64encode(Path(image_path).read_bytes()).decode("ascii")


class OpenAICompatibleProvider:
    """Shared client for OpenRouter, OpenAI, and Ollama `/v1/chat/completions`."""

    def __init__(
        self,
        name: str,
        base_url: str,
        api_key: str,
        model: str,
        extra_headers: dict[str, str] | None = None,
        timeout_s: int = 45,
        fast_model: str | None = None,
    ) -> None:
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.fast_model = fast_model or ""
        self.extra_headers = extra_headers or {}
        self.timeout_s = timeout_s

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        image_path: str | None = None,
        temperature: float = 0.0,
        use_fast: bool = False,
    ) -> str:
        if image_path and Path(image_path).exists():
            b64 = _encode_image_b64(image_path)
            user_content: Any = [
                {"type": "text", "text": user_prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ]
        else:
            user_content = user_prompt

        payload = {
            "model": self.model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
        }
        headers = {"Content-Type": "application/json", **self.extra_headers}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        exhausted = getattr(self, "_daily_exhausted_models", None)
        if exhausted is None:
            exhausted = set()
            self._daily_exhausted_models = exhausted

        candidate_order = ([self.fast_model, self.model] if (use_fast and self.fast_model) else [self.model])
        models_to_try = [m for m in candidate_order if m and m not in exhausted]
        fb_list = getattr(self, "fallback_models", None) or (
            [getattr(self, "fallback_model", "")] if getattr(self, "fallback_model", "") else []
        )
        for fb_model in fb_list:
            if fb_model and fb_model not in models_to_try and fb_model not in exhausted:
                models_to_try.append(fb_model)
        if not models_to_try:
            models_to_try = [self.model]

        last_exc: Exception | None = None
        for m_name in models_to_try:
            payload["model"] = m_name
            for attempt in range(2):
                req = urllib.request.Request(
                    f"{self.base_url}/chat/completions",
                    data=json.dumps(payload).encode("utf-8"),
                    headers=headers,
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                    return str(data["choices"][0]["message"]["content"])
                except urllib.error.HTTPError as exc:
                    last_exc = exc
                    err_body = ""
                    try:
                        err_body = exc.read().decode("utf-8", errors="ignore")
                    except Exception:
                        pass
                    if exc.code == 429 and any(
                        tok in err_body.lower() for tok in ("per day", "rpd", "tpd")
                    ):
                        exhausted.add(m_name)
                        break  # Immediately switch to fallback model instead of sleeping on daily cap
                    if exc.code == 404 and m_name != models_to_try[-1]:
                        exhausted.add(m_name)
                        break  # Try remaining configured fallback models on 404
                    if exc.code in (429, 502, 503):
                        ra_val = None
                        try:
                            ra = exc.headers.get("Retry-After") if exc.headers else None
                            if ra:
                                ra_val = float(ra)
                        except Exception:
                            ra_val = None
                        if exc.code == 429 and ra_val is not None and ra_val > 45.0:
                            exhausted.add(m_name)
                            break
                        if exc.code == 429 and m_name != models_to_try[-1] and attempt == 0:
                            break  # Try next non-exhausted model first
                        wait_s = min(25.0, max(1.0, (ra_val + 0.5) if ra_val is not None else 4.0 * (attempt + 1)))
                        time.sleep(wait_s)
                        continue
                    raise
        assert last_exc is not None
        raise last_exc


class OpenRouterProvider(OpenAICompatibleProvider):
    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        _load_dotenv_if_present()
        key = api_key or os.getenv("OPENROUTER_API_KEY", "")
        if not key:
            raise RuntimeError("OPENROUTER_API_KEY is required for OpenRouterProvider.")
        super().__init__(
            name="openrouter",
            base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
            api_key=key,
            model=model or os.getenv("LLM_MODEL") or "google/gemini-2.5-flash",
            extra_headers={"HTTP-Referer": "https://aetherphoenix.local", "X-Title": "AetherPhoenix"},
        )


class GroqProvider(OpenAICompatibleProvider):
    """Groq OpenAI-compatible fast inference provider (routes vision calls to `VISION_LLM_MODEL` if configured)."""

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        _load_dotenv_if_present()
        key = api_key or os.getenv("GROQ_API_KEY", "")
        if not key:
            raise RuntimeError("GROQ_API_KEY is required for GroqProvider.")
        super().__init__(
            name="groq",
            base_url=os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1"),
            api_key=key,
            model=model or os.getenv("LLM_MODEL") or "openai/gpt-oss-120b",
            extra_headers={"User-Agent": "AetherPhoenix/1.0"},
        )
        self.vision_model = os.getenv("GROQ_VISION_MODEL", "").strip()
        self.fast_model = os.getenv("GROQ_FAST_MODEL", "").strip() or "openai/gpt-oss-20b"
        self.fallback_models = [
            "qwen/qwen3.8-27b",
            "openai/gpt-oss-20b",
            "openai/gpt-oss-120b",
            "openai/gpt-oss-safeguard-20b",
        ]

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        image_path: str | None = None,
        temperature: float = 0.0,
        use_fast: bool = False,
    ) -> str:
        if image_path and Path(image_path).exists():
            # Route screenshot/vision requests to dedicated OpenRouter/Gemini vision provider if configured
            vision_prov = build_vision_provider()
            if vision_prov is not None:
                try:
                    return vision_prov.complete(
                        system_prompt,
                        user_prompt,
                        image_path=image_path,
                        temperature=temperature,
                    )
                except Exception:
                    pass
            if self.vision_model:
                orig = self.model
                self.model = self.vision_model
                try:
                    return super().complete(
                        system_prompt, user_prompt, image_path=image_path, temperature=temperature, use_fast=False
                    )
                except Exception:
                    self.model = orig
                    return super().complete(
                        system_prompt, user_prompt, image_path=None, temperature=temperature, use_fast=use_fast
                    )
                finally:
                    self.model = orig
        return super().complete(system_prompt, user_prompt, image_path=None, temperature=temperature, use_fast=use_fast)


class OpenAIProvider(OpenAICompatibleProvider):
    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        _load_dotenv_if_present()
        key = api_key or os.getenv("OPENAI_API_KEY", "")
        if not key:
            raise RuntimeError("OPENAI_API_KEY is required for OpenAIProvider.")
        super().__init__(
            name="openai",
            base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            api_key=key,
            model=model or os.getenv("LLM_MODEL") or "gpt-4o-mini",
        )


class OllamaProvider(OpenAICompatibleProvider):
    def __init__(self, base_url: str | None = None, model: str | None = None) -> None:
        _load_dotenv_if_present()
        host = (base_url or os.getenv("OLLAMA_HOST") or "http://127.0.0.1:11434").rstrip("/")
        if not host.endswith("/v1"):
            host = f"{host}/v1"
        super().__init__(
            name="ollama",
            base_url=host,
            api_key=os.getenv("OLLAMA_API_KEY", "ollama"),
            model=model or os.getenv("OLLAMA_MODEL") or os.getenv("LLM_MODEL") or "qwen2.5:7b",
            timeout_s=120,
        )

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        image_path: str | None = None,
        temperature: float = 0.0,
        use_fast: bool = False,
    ) -> str:
        if image_path and Path(image_path).exists():
            try:
                return super().complete(
                    system_prompt, user_prompt, image_path=image_path, temperature=temperature, use_fast=use_fast
                )
            except urllib.error.HTTPError as exc:
                if exc.code != 400:
                    raise
        return super().complete(system_prompt, user_prompt, image_path=None, temperature=temperature, use_fast=use_fast)


class AnthropicProvider:
    """Anthropic Messages API provider (text + PNG screenshot support)."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout_s: int = 45,
    ) -> None:
        _load_dotenv_if_present()
        self.name = "anthropic"
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY", "")
        if not self.api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is required for AnthropicProvider.")
        self.model = model or os.getenv("LLM_MODEL") or "claude-sonnet-4-20250514"
        self.timeout_s = timeout_s

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        image_path: str | None = None,
        temperature: float = 0.0,
    ) -> str:
        content: list[dict[str, Any]] = []
        if image_path and Path(image_path).exists():
            content.append(
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/png",
                        "data": _encode_image_b64(image_path),
                    },
                }
            )
        content.append({"type": "text", "text": user_prompt})
        payload = {
            "model": self.model,
            "max_tokens": 2048,
            "temperature": temperature,
            "system": system_prompt,
            "messages": [{"role": "user", "content": content}],
        }
        req = urllib.request.Request(
            "https://api.anthropic.com/v1/messages",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        blocks = [b.get("text", "") for b in data.get("content", []) if b.get("type") == "text"]
        return "\n".join(blocks)


class MockLLMProvider:
    """
    Deterministic pluggable LLM provider for unit/integration tests.
    Supports scripted responses or a custom responder callback, recording every call.
    """

    def __init__(
        self,
        responses: list[str] | None = None,
        responder: Callable[[str, str, str | None], str] | None = None,
        model: str = "mock-llm-v1",
    ) -> None:
        self.name = "mock"
        self.model = model
        self._responses = list(responses or [])
        self._responder = responder
        self.calls: list[dict[str, Any]] = []

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        image_path: str | None = None,
        temperature: float = 0.0,
        use_fast: bool = False,
    ) -> str:
        self.calls.append(
            {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "image_path": image_path,
                "temperature": temperature,
                "use_fast": use_fast,
            }
        )
        if self._responder is not None:
            return self._responder(system_prompt, user_prompt, image_path)
        if self._responses:
            return self._responses.pop(0)
        return json.dumps(
            {
                "action": "clarify",
                "question": "No scripted mock response remaining; please clarify the next step.",
                "options": [],
            }
        )


def build_llm_provider(provider_name: str | None = None, model: str | None = None) -> LLMProvider:
    """Factory resolving LLM provider from explicit arg or `.env` (`LLM_PROVIDER`)."""
    _load_dotenv_if_present()
    chosen = (provider_name or os.getenv("LLM_PROVIDER") or "auto").lower().strip()
    if chosen == "mock":
        return MockLLMProvider(model=model or "mock-llm-v1")
    if chosen == "openrouter":
        return OpenRouterProvider(model=model)
    if chosen == "groq":
        return GroqProvider(model=model)
    if chosen == "openai":
        return OpenAIProvider(model=model)
    if chosen == "anthropic":
        return AnthropicProvider(model=model)
    if chosen == "ollama":
        return OllamaProvider(model=model)

    # auto detection order based on configured environment keys
    if os.getenv("OPENROUTER_API_KEY"):
        return OpenRouterProvider(model=model)
    if os.getenv("GROQ_API_KEY"):
        return GroqProvider(model=model)
    if os.getenv("OPENAI_API_KEY"):
        return OpenAIProvider(model=model)
    if os.getenv("ANTHROPIC_API_KEY"):
        return AnthropicProvider(model=model)
    if os.getenv("OLLAMA_HOST"):
        return OllamaProvider(model=model)
    return OllamaProvider(model=model)


def build_vision_provider() -> LLMProvider | None:
    """
    Returns an optional dedicated multimodal vision provider (defaulting to OpenRouter's
    `nvidia/nemotron-3.5-super-vl:free` when `OPENROUTER_API_KEY` is configured).
    """
    _load_dotenv_if_present()
    v_prov = (os.getenv("VISION_LLM_PROVIDER") or "auto").lower().strip()
    v_model = os.getenv("VISION_LLM_MODEL", "").strip() or None
    if v_prov == "openrouter" or (v_prov == "auto" and os.getenv("OPENROUTER_API_KEY")):
        if os.getenv("OPENROUTER_API_KEY"):
            return OpenRouterProvider(model=v_model or "nvidia/nemotron-3.5-super-vl:free")
    if v_prov == "openai" and os.getenv("OPENAI_API_KEY"):
        return OpenAIProvider(model=v_model or "gpt-4o-mini")
    if v_prov == "anthropic" and os.getenv("ANTHROPIC_API_KEY"):
        return AnthropicProvider(model=v_model)
    if v_prov == "ollama" and os.getenv("OLLAMA_HOST"):
        return OllamaProvider(model=v_model or "llama3.2-vision")
    return None
