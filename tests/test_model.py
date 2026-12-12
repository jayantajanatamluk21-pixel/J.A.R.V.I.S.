import os
import sys
from pathlib import Path

# Ensure project root is in sys.path
ROOT = str(Path(__file__).resolve().parent.parent)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import asyncio
from response_timing import report_response_time
from backend.services.model import generate, generate_sync, ollama_status
from backend.services.chatbot import chat_with_jarvis_sync
from backend.services.decision import decide_intent


@report_response_time
def test_ollama_status():
    status = asyncio.run(ollama_status())
    print("Ollama status:", status)
    assert status["ollama_reachable"] is True, "Ollama must be reachable"
    assert status["model_available"] is True, "At least one model must be available"


@report_response_time
def test_generate_sync():
    messages = [
        {"role": "system", "content": "You are JARVIS. Answer in one sentence."},
        {"role": "user", "content": "Status report, please."}
    ]
    reply, model_used, fallback_used = generate_sync(messages)
    print(f"Reply: '{reply}' (Model: {model_used}, Fallback: {fallback_used})")
    assert len(reply) > 0, "Response cannot be empty"


@report_response_time
def test_chatbot():
    res = chat_with_jarvis_sync("Hello JARVIS, are you ready?")
    print("Chatbot test reply:", res)
    assert len(res["reply"]) > 0


@report_response_time
def test_decision():
    queries = [
        ("open chrome", "open chrome"),
        ("take a screenshot", "screenshot"),
        ("who was alexander the great", "general who was alexander the great"),
        ("today's news", "realtime today's news")
    ]
    for q, expected in queries:
        directives = decide_intent(q)
        print(f"Query: '{q}' -> Directives: {directives}")
        assert len(directives) > 0


if __name__ == "__main__":
    print("Running Model & Service Tests...")
    test_ollama_status()
    test_generate_sync()
    test_chatbot()
    test_decision()
    print("ALL MODEL & SERVICE TESTS PASSED!")
