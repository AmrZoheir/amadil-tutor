"""Figure captioning. A caption is what makes a figure retrievable and usable by a text-only tutor turn.

- context:   offline; builds the caption from the lesson title and the text printed around the figure.
- anthropic: a vision model describes the figure (labels, values, what it illustrates). Better, costs tokens.
"""
from __future__ import annotations

import base64
from typing import Protocol

import httpx

from app.core.config import Settings, get_settings

VISION_PROMPT = (
    "This figure is from a Grade 7 mathematics textbook (Egyptian curriculum, in English). Describe it for a "
    "maths tutor in 2-4 sentences: what kind of figure it is, every label and number printed on it, and the "
    "concept it illustrates. Do not solve anything. Plain text only."
)


class Captioner(Protocol):
    name: str

    def caption(self, png: bytes, context: str, lesson_title: str | None) -> str: ...


class ContextCaptioner:
    name = "context"

    def caption(self, png: bytes, context: str, lesson_title: str | None) -> str:
        ctx = " ".join(context.split())[:280]
        head = f"Figure from the lesson '{lesson_title}'." if lesson_title else "Figure."
        return f"{head} Nearby text: {ctx}" if ctx else head


class AnthropicVisionCaptioner:
    name = "anthropic"

    def __init__(self, settings: Settings):
        if not settings.anthropic_api_key:
            raise RuntimeError("TUTOR_ANTHROPIC_API_KEY is not set")
        self._key, self._model = settings.anthropic_api_key, settings.llm_model

    def caption(self, png: bytes, context: str, lesson_title: str | None) -> str:
        content = [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                         "data": base64.b64encode(png).decode()}},
            {"type": "text", "text": f"{VISION_PROMPT}\nLesson: {lesson_title or 'unknown'}\n"
                                     f"Text near the figure: {context[:600]}"},
        ]
        r = httpx.post("https://api.anthropic.com/v1/messages",
                       headers={"x-api-key": self._key, "anthropic-version": "2023-06-01"},
                       json={"model": self._model, "max_tokens": 300,
                             "messages": [{"role": "user", "content": content}]},
                       timeout=60)
        r.raise_for_status()
        return "".join(b.get("text", "") for b in r.json()["content"] if b.get("type") == "text").strip()


def get_captioner(settings: Settings | None = None) -> Captioner:
    s = settings or get_settings()
    return AnthropicVisionCaptioner(s) if s.rag_captioner == "anthropic" else ContextCaptioner()
