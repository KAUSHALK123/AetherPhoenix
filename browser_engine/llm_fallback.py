import json
import os
import urllib.request
from typing import Any, Dict, Optional

from browser_engine.models import A11ySnapshot, LLMFallbackConfig


class LLMFallbackPlanner:
    """
    Optional, off-by-default single-step fallback planner inspired by
    browser-use / Stagehand action schemas. Supports local Ollama and
    OpenAI-compatible / OpenRouter APIs.
    """

    def __init__(self, config: Optional[LLMFallbackConfig] = None) -> None:
        self.config = config or LLMFallbackConfig()

    def _build_prompt(self, snapshot: A11ySnapshot, goal: str, last_error: str) -> str:
        tree_excerpt = snapshot.tree_text[:4000]
        return (
            "You are a single-step browser recovery planner.\n"
            f"Goal: {goal}\n"
            f"Current URL: {snapshot.url}\n"
            f"Title: {snapshot.title}\n"
            f"Last Error: {last_error}\n"
            "Accessibility Tree with refs:\n"
            f"{tree_excerpt}\n\n"
            "Respond ONLY with valid JSON for the next single action:\n"
            '{"action": "click|type|press|scroll", "target": "e1 or selector", "value": "...", "key": "Enter", "reason": "..."}'
        )

    async def propose_next_action(
        self, snapshot: A11ySnapshot, goal: str, last_error: str
    ) -> Optional[Dict[str, Any]]:
        if not self.config.enabled:
            return None

        prompt = self._build_prompt(snapshot, goal, last_error)
        if self.config.provider == "ollama":
            base = (self.config.base_url or "http://localhost:11434").rstrip("/")
            url = f"{base}/api/chat"
            payload = {
                "model": self.config.model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "format": "json",
            }
            headers = {"Content-Type": "application/json"}
        elif self.config.provider == "gemini":
            api_key = os.getenv(
                "GEMINI_API_KEY" if self.config.api_key_env == "OPENAI_API_KEY" else self.config.api_key_env,
                "",
            )
            if not api_key:
                raise RuntimeError("Missing GEMINI_API_KEY for gemini provider.")
            model = self.config.model if self.config.model != "qwen2.5:7b" else "gemini-2.5-flash"
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": self.config.temperature, "maxOutputTokens": self.config.max_tokens},
            }
            headers = {"Content-Type": "application/json"}
        else:
            base = (
                self.config.base_url
                or ("https://openrouter.ai/api/v1" if self.config.provider == "openrouter" else "https://api.openai.com/v1")
            ).rstrip("/")
            url = f"{base}/chat/completions"
            api_key = os.getenv(self.config.api_key_env, "")
            if not api_key:
                raise RuntimeError(
                    f"Missing API key in env var '{self.config.api_key_env}' for provider '{self.config.provider}'."
                )
            payload = {
                "model": self.config.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": self.config.temperature,
                "max_tokens": self.config.max_tokens,
            }
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            }

        req = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST"
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode("utf-8"))

        if self.config.provider == "ollama":
            content = (body.get("message") or {}).get("content", "")
        elif self.config.provider == "gemini":
            content = body["candidates"][0]["content"]["parts"][0]["text"]
        else:
            content = ((body.get("choices") or [{}])[0].get("message") or {}).get("content", "")

        content = content.strip()
        if content.startswith("```"):
            content = content.strip("`").lstrip("json").strip()
        return json.loads(content)
