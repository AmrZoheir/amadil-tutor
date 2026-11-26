"""Thin model gateway (§4.1): one hosted provider plus a fallback. Not a routing platform.

Privacy (§12): requests carry pseudonymous IDs only — never names or identifying details.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

import httpx

from app.core.config import Settings, get_settings


@dataclass
class GenerationRequest:
    system: str
    messages: list[dict]  # [{"role": "user"|"assistant", "content": str}]
    pseudonymous_student_id: str
    max_tokens: int = 400
    # Used by FakeProvider (and as the safe template if generation fails).
    template: str = ""
    metadata: dict = field(default_factory=dict)


@dataclass
class GenerationResult:
    text: str
    model: str
    tokens_in: int = 0
    tokens_out: int = 0


class LLMProvider(Protocol):
    name: str

    def generate(self, req: GenerationRequest) -> GenerationResult: ...


class FakeProvider:
    """Deterministic provider for local dev, tests and evals: returns the move's safe template."""
    name = "fake"

    def generate(self, req: GenerationRequest) -> GenerationResult:
        return GenerationResult(text=req.template, model="fake-0", tokens_in=len(req.system) // 4,
                                tokens_out=len(req.template) // 4)


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, settings: Settings):
        if not settings.anthropic_api_key:
            raise RuntimeError("TUTOR_ANTHROPIC_API_KEY is not set")
        self._key = settings.anthropic_api_key
        self._model = settings.llm_model

    def generate(self, req: GenerationRequest) -> GenerationResult:
        resp = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": self._key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": self._model, "max_tokens": req.max_tokens, "system": req.system,
                  "messages": req.messages, "metadata": {"user_id": req.pseudonymous_student_id}},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        usage = data.get("usage", {})
        return GenerationResult(text=text, model=data.get("model", self._model),
                                tokens_in=usage.get("input_tokens", 0), tokens_out=usage.get("output_tokens", 0))


def _build(name: str, settings: Settings) -> LLMProvider:
    if name == "fake":
        return FakeProvider()
    if name == "anthropic":
        return AnthropicProvider(settings)
    raise ValueError(f"unknown provider {name!r}")  # TODO: second hosted provider as fallback


class ModelGateway:
    def __init__(self, primary: LLMProvider, fallback: LLMProvider | None = None):
        self.primary, self.fallback = primary, fallback

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> "ModelGateway":
        s = settings or get_settings()
        fb = _build(s.llm_fallback_provider, s) if s.llm_fallback_provider else None
        return cls(_build(s.llm_provider, s), fb)

    def generate(self, req: GenerationRequest) -> GenerationResult:
        try:
            return self.primary.generate(req)
        except Exception:
            if self.fallback is None:
                raise
            return self.fallback.generate(req)
