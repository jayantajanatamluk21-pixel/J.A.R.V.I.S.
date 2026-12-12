import logging
import os
from typing import List, Dict, Tuple
import ollama

from backend.config import settings

logger = logging.getLogger("jarvis.model")


class ModelUnavailableError(RuntimeError):
    """Raised when both cloud and local models fail."""
    pass


def ensure_ollama_running() -> bool:
    """Ensure local Ollama service is running; spawn in background if not."""
    import requests
    import subprocess
    import time

    def reachable() -> bool:
        try:
            response = requests.get(
                f"{settings.ollama_base_url}/api/tags",
                timeout=1.5,
            )
            return response.status_code == 200
        except Exception:
            return False

    if reachable():
        return True

    try:
        flags = 0x08000000 if os.name == "nt" else 0
        subprocess.Popen(
            ["ollama", "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
        )
    except Exception as e:
        logger.warning(f"Failed to auto-spawn Ollama: {e}")
        return False

    for _ in range(20):
        if reachable():
            return True
        time.sleep(0.25)

    logger.warning(
        f"Ollama did not become reachable at {settings.ollama_base_url}"
    )
    return False


def _client_async():
    ensure_ollama_running()
    return ollama.AsyncClient(
        host=settings.ollama_base_url,
        timeout=settings.request_timeout_seconds,
    )


def _client_sync():
    ensure_ollama_running()
    return ollama.Client(
        host=settings.ollama_base_url,
        timeout=settings.request_timeout_seconds,
    )


def _try_groq_sync(messages: List[Dict[str, str]], temperature: float = 0.4) -> str:
    """Execute query using Groq Cloud API if configured."""
    groq_key = os.getenv("GROQ_API_KEY")
    if not groq_key or groq_key.strip() == "" or "your_groq" in groq_key:
        raise RuntimeError("No valid Groq API key")

    from groq import Groq
    client = Groq(api_key=groq_key)
    models_to_try = [
        "qwen/qwen3.8-27b",
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
    ]
    for m in models_to_try:
        try:
            response = client.chat.completions.create(
                model=m,
                messages=messages,
                temperature=temperature,
                max_tokens=max(settings.num_predict or 512, 768),
            )
            text = response.choices[0].message.content or ""
            if text.strip():
                return text.strip()
        except Exception as e:
            logger.debug(f"Groq model {m} failed: {e}")
            continue
    raise RuntimeError("All configured Groq models failed")


async def _try_groq_async(messages: List[Dict[str, str]], temperature: float = 0.4) -> str:
    import asyncio
    return await asyncio.to_thread(_try_groq_sync, messages, temperature)


async def _generate_ollama_async(client, model: str, messages: List[Dict[str, str]], temperature: float = 0.4) -> str:
    response = await client.chat(
        model=model,
        messages=messages,
        options={
            "temperature": temperature,
            "num_ctx": settings.num_ctx,
            "num_predict": settings.num_predict,
        },
    )
    message = response.get("message") if isinstance(response, dict) else response.message
    content = message.get("content", "") if isinstance(message, dict) else getattr(message, "content", "")
    content = (content or "").strip()
    if not content:
        thinking = message.get("thinking", "") if isinstance(message, dict) else getattr(message, "thinking", "")
        content = (thinking or "").strip()
    if not content:
        raise RuntimeError(f"{model} returned an empty response")
    return content


def _generate_ollama_sync(client, model: str, messages: List[Dict[str, str]], temperature: float = 0.4) -> str:
    response = client.chat(
        model=model,
        messages=messages,
        options={
            "temperature": temperature,
            "num_ctx": settings.num_ctx,
            "num_predict": settings.num_predict,
        },
    )
    message = response.get("message") if isinstance(response, dict) else response.message
    content = message.get("content", "") if isinstance(message, dict) else getattr(message, "content", "")
    content = (content or "").strip()
    if not content:
        thinking = message.get("thinking", "") if isinstance(message, dict) else getattr(message, "thinking", "")
        content = (thinking or "").strip()
    if not content:
        raise RuntimeError(f"{model} returned an empty response")
    return content


async def generate(messages: List[Dict[str, str]], temperature: float = 0.4) -> Tuple[str, str, bool]:
    """
    Asynchronous generation:
    1. If GROQ_API_KEY is configured, try Groq first for high-speed 27B intelligence.
    2. If Groq fails or offline, fall back to local Ollama primary model.
    3. If primary fails, fall back to local Ollama fallback model.
    """
    has_groq = bool(os.getenv("GROQ_API_KEY") and "your_" not in os.getenv("GROQ_API_KEY"))
    if has_groq:
        try:
            text = await _try_groq_async(messages, temperature)
            return text, "groq:llama-3.3-70b-versatile", False
        except Exception as e:
            logger.warning(f"Groq API call failed ({e}). Falling back to local Ollama...")

    client = _client_async()
    try:
        text = await _generate_ollama_async(client, settings.ollama_model, messages, temperature)
        return text, settings.ollama_model, has_groq
    except Exception as primary_error:
        logger.warning(f"Local model {settings.ollama_model} failed: {primary_error}")

    if settings.ollama_fallback_model and settings.ollama_fallback_model != settings.ollama_model:
        try:
            text = await _generate_ollama_async(client, settings.ollama_fallback_model, messages, temperature)
            return text, settings.ollama_fallback_model, True
        except Exception as fallback_error:
            logger.warning(f"Local fallback {settings.ollama_fallback_model} failed: {fallback_error}")

    raise ModelUnavailableError(
        f"All AI providers failed. Check your internet connection or verify Ollama is running at {settings.ollama_base_url}."
    )


def generate_sync(messages: List[Dict[str, str]], temperature: float = 0.4) -> Tuple[str, str, bool]:
    """
    Synchronous generation for PyQt5 UI & Background Thread:
    1. If GROQ_API_KEY is configured, try Groq first for high-speed 27B intelligence.
    2. If Groq fails or offline, fall back to local Ollama primary model.
    3. If primary fails, fall back to local Ollama fallback model.
    """
    has_groq = bool(os.getenv("GROQ_API_KEY") and "your_" not in os.getenv("GROQ_API_KEY"))
    if has_groq:
        try:
            text = _try_groq_sync(messages, temperature)
            return text, "groq:llama-3.3-70b-versatile", False
        except Exception as e:
            logger.warning(f"Groq API call failed ({e}). Falling back to local Ollama...")

    client = _client_sync()
    try:
        text = _generate_ollama_sync(client, settings.ollama_model, messages, temperature)
        return text, settings.ollama_model, has_groq
    except Exception as primary_error:
        logger.warning(f"Local model {settings.ollama_model} failed: {primary_error}")

    if settings.ollama_fallback_model and settings.ollama_fallback_model != settings.ollama_model:
        try:
            text = _generate_ollama_sync(client, settings.ollama_fallback_model, messages, temperature)
            return text, settings.ollama_fallback_model, True
        except Exception as fallback_error:
            logger.warning(f"Local fallback {settings.ollama_fallback_model} failed: {fallback_error}")

    raise ModelUnavailableError(
        f"All AI providers failed. Check your internet connection or verify Ollama is running at {settings.ollama_base_url}."
    )


def generate_local_sync(
    messages: List[Dict[str, str]],
    temperature: float = 0.4,
) -> Tuple[str, str, bool]:
    """Generates with local Ollama models only, without invoking cloud providers."""
    client = _client_sync()
    try:
        text = _generate_ollama_sync(client, settings.ollama_model, messages, temperature)
        return text, settings.ollama_model, False
    except Exception as primary_error:
        logger.warning(f"Local model {settings.ollama_model} failed: {primary_error}")

    if settings.ollama_fallback_model and settings.ollama_fallback_model != settings.ollama_model:
        try:
            text = _generate_ollama_sync(
                client,
                settings.ollama_fallback_model,
                messages,
                temperature,
            )
            return text, settings.ollama_fallback_model, True
        except Exception as fallback_error:
            logger.warning(f"Local fallback {settings.ollama_fallback_model} failed: {fallback_error}")

    raise ModelUnavailableError(
        f"Local Ollama models are unavailable at {settings.ollama_base_url}."
    )


async def ollama_status() -> dict:
    """Check connectivity and status of all configured providers."""
    has_groq = bool(os.getenv("GROQ_API_KEY") and "your_" not in os.getenv("GROQ_API_KEY"))
    try:
        client = _client_async()
        tags = await client.list()
        models = tags.get("models", []) if isinstance(tags, dict) else tags.models
        names = [
            item.get("name", "") if isinstance(item, dict) else getattr(item, "model", "")
            for item in models
        ]
        def present(model_name: str) -> bool:
            return any(name == model_name or name.startswith(model_name + ":") for name in names)

        primary_ok = present(settings.ollama_model)
        fallback_ok = present(settings.ollama_fallback_model)
        return {
            "ollama_reachable": True,
            "ollama_base_url": settings.ollama_base_url,
            "primary_model": settings.ollama_model,
            "primary_available": primary_ok,
            "fallback_model": settings.ollama_fallback_model,
            "fallback_available": fallback_ok,
            "groq_connected": has_groq,
            "model_available": primary_ok or fallback_ok or has_groq,
            "installed_models": names,
        }
    except Exception as exc:
        return {
            "ollama_reachable": False,
            "ollama_base_url": settings.ollama_base_url,
            "primary_model": settings.ollama_model,
            "primary_available": False,
            "fallback_model": settings.ollama_fallback_model,
            "fallback_available": False,
            "groq_connected": has_groq,
            "model_available": has_groq,
            "installed_models": [],
            "error": str(exc),
        }
