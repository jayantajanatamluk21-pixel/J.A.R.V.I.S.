"""Synchronous/asynchronous chat service used by the local FastAPI endpoint."""
from __future__ import annotations

import asyncio
from typing import Any

from backend.config import settings
from backend.services.model import generate_sync

SYSTEM_PROMPT = (
    f"You are {settings.assistant_name}, a capable personal desktop assistant. "
    "Always address the user as 'Sir' in every response. "
    "Be accurate, practical, concise, and transparent about uncertainty. "
    "Do not claim to have performed actions unless a tool actually performed them. "
    "The user may communicate in English, Hindi, or Bengali; answer in the language used."
)


def chat_with_jarvis_sync(message: str) -> dict[str, Any]:
    message = str(message or "").strip()
    if not message:
        return {"reply": "Please tell me what you need, Sir.", "model": "direct", "fallback_used": False}
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": message}]
    try:
        reply, model_used, fallback_used = generate_sync(messages, temperature=0.45)
        return {"reply": str(reply).strip(), "model": model_used, "fallback_used": bool(fallback_used)}
    except Exception as exc:
        # Keep the API responsive when Ollama is offline; no credentials or raw secrets are exposed.
        return {
            "reply": (
                f"I received your message, Sir, but the configured AI model is currently unavailable. "
                f"Please check that Ollama is running at {settings.ollama_base_url} and that a model is installed."
            ),
            "model": "unavailable",
            "fallback_used": True,
            "error": type(exc).__name__,
        }


async def chat_with_jarvis(message: str) -> dict[str, Any]:
    return await asyncio.to_thread(chat_with_jarvis_sync, message)
