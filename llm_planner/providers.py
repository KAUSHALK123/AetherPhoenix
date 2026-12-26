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
        response_schema: dict[str, Any] | None = None,
        model_override: str | None = None,
    ) -> str:
        if image_path and Path(image_path).exists():
            b64 = _encode_image_b64(image_path)
            user_content: Any = [
                {"type": "text", "text": user_prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ]
        else:
            user_content = user_prompt

        payload: dict[str, Any] = {
            "model": model_override or self.model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
        }
        if response_schema is not None and self.name != "ollama":
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "structured_output", "schema": response_schema},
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
        try:
            return super().complete(system_prompt, user_prompt, image_path=None, temperature=temperature, use_fast=use_fast)
        except Exception as exc:
            msg = str(exc).lower()
            if any(k in msg for k in ("401", "403", "429", "forbidden", "unauthorized", "quota", "rate limit")):
                return OllamaProvider().complete(
                    system_prompt, user_prompt, image_path=image_path, temperature=temperature, use_fast=use_fast
                )
            raise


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
        response_schema: dict[str, Any] | None = None,
        model_override: str | None = None,
    ) -> str:
        t0 = time.perf_counter()
        chosen_model = model_override or (
            (os.getenv("OLLAMA_FAST_MODEL", "").strip() or self.model) if use_fast else self.model
        )
        if response_schema is not None:
            # Ollama native /api/chat supports JSON schema directly via `format`
            api_base = self.base_url[:-3] if self.base_url.endswith("/v1") else self.base_url
            msg: dict[str, Any] = {"role": "user", "content": user_prompt}
            if image_path and Path(image_path).exists():
                msg["images"] = [_encode_image_b64(image_path)]
            body = {
                "model": chosen_model,
                "stream": False,
                "keep_alive": "30m",
                "format": response_schema,
                "options": {"temperature": temperature, "num_ctx": 2048, "num_predict": 384},
                "messages": [{"role": "system", "content": system_prompt}, msg],
            }
            req = urllib.request.Request(
                f"{api_base}/api/chat",
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                out = str((data.get("message") or {}).get("content") or "")
                print(f"[LLM_CALL] provider=ollama model={chosen_model} latency_ms={round((time.perf_counter()-t0)*1000,1)}")
                return out
            except urllib.error.HTTPError as exc:
                if exc.code != 400 or not image_path:
                    raise
                body["messages"][1].pop("images", None)
                req2 = urllib.request.Request(
                    f"{api_base}/api/chat",
                    data=json.dumps(body).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req2, timeout=self.timeout_s) as resp2:
                    data2 = json.loads(resp2.read().decode("utf-8"))
                out2 = str((data2.get("message") or {}).get("content") or "")
                print(f"[LLM_CALL] provider=ollama model={chosen_model} latency_ms={round((time.perf_counter()-t0)*1000,1)}")
                return out2

        if image_path and Path(image_path).exists():
            try:
                res = super().complete(
                    system_prompt,
                    user_prompt,
                    image_path=image_path,
                    temperature=temperature,
                    use_fast=use_fast,
                    model_override=chosen_model,
                )
                print(f"[LLM_CALL] provider=ollama model={chosen_model} latency_ms={round((time.perf_counter()-t0)*1000,1)}")
                return res
            except urllib.error.HTTPError as exc:
                if exc.code != 400:
                    raise
        res = super().complete(
            system_prompt,
            user_prompt,
            image_path=None,
            temperature=temperature,
            use_fast=use_fast,
            model_override=chosen_model,
        )
        print(f"[LLM_CALL] provider=ollama model={chosen_model} latency_ms={round((time.perf_counter()-t0)*1000,1)}")
        return res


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
        m = v_model or os.getenv("OLLAMA_VISION_MODEL", "").strip()
        return OllamaProvider(model=m) if m else None
    return None


def get_model_roles() -> dict[str, str]:
    """Returns configured model names per role (planner, resolver, fast_next_action, vision)."""
    _load_dotenv_if_present()
    installed: list[str] = []
    try:
        host = (os.getenv("OLLAMA_HOST") or "http://127.0.0.1:11434").rstrip("/")
        with urllib.request.urlopen(f"{host}/api/tags", timeout=1.5) as r:
            installed = [str(m.get("name", "")) for m in (json.loads(r.read()).get("models") or [])]
    except Exception:
        pass
    big = next((m for m in installed if any(s in m.lower() for s in (":7b", ":14b", ":32b", ":72b"))), "")
    small = next((m for m in installed if any(s in m.lower() for s in (":3b", ":1.5b", ":1b"))), "")
    vis = next((m for m in installed if any(s in m.lower() for s in ("vl", "vision", "llava", "minicpm-v"))), "")
    default_main = os.getenv("OLLAMA_MODEL") or os.getenv("LLM_MODEL") or big or small or "qwen2.5:7b"
    return {
        "planner": os.getenv("OLLAMA_PLANNER_MODEL") or big or default_main,
        "resolver": os.getenv("OLLAMA_RESOLVER_MODEL") or big or default_main,
        "fast_next_action": os.getenv("OLLAMA_FAST_MODEL") or small or default_main,
        "vision": os.getenv("VISION_LLM_MODEL") or os.getenv("OLLAMA_VISION_MODEL") or vis or "",
    }
