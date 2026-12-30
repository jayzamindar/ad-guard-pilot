"""Secondary OpenRouter fallback client with <think> and fence stripping."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from ad_guard_pilot.config import Settings

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)
_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)


def strip_think_and_fences(raw_text: str) -> str:
    """Remove <think>...</think> reasoning blocks and markdown code fences."""
    without_think = _THINK_BLOCK_RE.sub("", raw_text)
    without_fences = _CODE_FENCE_RE.sub("", without_think)
    return without_fences.strip()


TransportFn = Callable[[str, dict[str, Any], dict[str, str], float], tuple[int, str]]


def _default_http_post(
    url: str, payload: dict[str, Any], headers: dict[str, str], timeout_sec: float
) -> tuple[int, str]:
    """Perform a UTF-8 JSON HTTP POST using stdlib urllib."""
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            return int(resp.status), resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.read().decode("utf-8", errors="replace")


class OpenRouterFallbackClient:
    """Secondary fallback LLM client bound to Settings."""

    def __init__(
        self,
        settings: Settings,
        *,
        transport: TransportFn | None = None,
        endpoint_url: str = "https://openrouter.ai/api/v1/chat/completions",
    ) -> None:
        self.model_name = settings.openrouter_fallback_model
        self.max_output_tokens = settings.gemini_max_output_tokens
        self._api_key = settings.openrouter_api_key.get_secret_value() if settings.openrouter_api_key else None
        self._transport = transport or _default_http_post
        self._endpoint_url = endpoint_url

    def generate(self, prompt: str, *, timeout_sec: float = 15.0) -> tuple[str, int, int]:
        """Call OpenRouter-compatible endpoint and return (cleaned_content, in_tokens, out_tokens)."""
        if not self._api_key:
            raise RuntimeError("OPENROUTER_API_KEY is not configured")

        payload: dict[str, Any] = {
            "model": self.model_name,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": self.max_output_tokens,
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }
        status, raw_body = self._transport(self._endpoint_url, payload, headers, timeout_sec)
        if status >= 400:
            raise RuntimeError(f"OpenRouter HTTP {status}: {raw_body[:200]}")

        decoded = json.loads(raw_body)
        choices = decoded.get("choices") or []
        if not choices:
            raise ValueError("OpenRouter returned empty choices")
        content_raw = str(choices[0].get("message", {}).get("content") or "")
        cleaned = strip_think_and_fences(content_raw)
        if not cleaned:
            raise ValueError("OpenRouter returned empty content after <think> stripping")

        usage = decoded.get("usage") or {}
        in_tok = int(usage.get("prompt_tokens", 0))
        out_tok = int(usage.get("completion_tokens", 0))
        return cleaned, in_tok, out_tok
