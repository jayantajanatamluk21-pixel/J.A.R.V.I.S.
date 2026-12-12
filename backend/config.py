"""Central configuration for J.A.R.V.I.S.

Values are read from .env when present. API secrets are never printed or logged.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from dotenv import load_dotenv

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(ROOT_DIR, ".env"))


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)).strip())
    except (TypeError, ValueError):
        return default


def _float_env(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)).strip())
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class Settings:
    user_name: str = os.getenv("USER_NAME") or os.getenv("Username") or "Sir"
    assistant_name: str = os.getenv("ASSISTANT_NAME") or os.getenv("AssistantName") or "JARVIS"
    ollama_base_url: str = (os.getenv("OLLAMA_BASE_URL") or "http://127.0.0.1:11434").rstrip("/")
    ollama_model: str = os.getenv("OLLAMA_MODEL") or "qwen3:0.6b"
    ollama_fallback_model: str = os.getenv("OLLAMA_FALLBACK_MODEL") or "gemma3:270m"
    ollama_embedding_model: str = os.getenv("OLLAMA_EMBEDDING_MODEL") or "nomic-embed-text"
    request_timeout_seconds: float = _float_env("OLLAMA_TIMEOUT_SECONDS", 120.0)
    num_ctx: int = _int_env("OLLAMA_NUM_CTX", 512)
    num_predict: int = _int_env("OLLAMA_NUM_PREDICT", 128)
    cors_origins: tuple[str, ...] = tuple(
        x.strip() for x in os.getenv(
            "JARVIS_CORS_ORIGINS",
            "http://127.0.0.1,http://localhost"
        ).split(",") if x.strip()
    )


settings = Settings()
