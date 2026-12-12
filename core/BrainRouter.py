"""core/BrainRouter.py — Multi-Brain Cognitive Router for J.A.R.V.I.S
===================================================================
Orchestrates a 4-tier cognitive hierarchy:
1. Fast-Path Heuristics & Desktop Control (<0.5ms)
2. Agentic ReAct Planner-Critic Loop (for multi-step compound tasks)
3. Local SLM (Ollama Qwen/Gemma, <100ms local inference)
4. Deep-Thinking Fallback (Cloud Groq Llama 3.3 70B / DeepSeek for complex reasoning)
"""

import os
import re
from typing import Dict, Any

from backend.config import settings
from backend.services.model import generate_sync, generate_local_sync

MAX_CONTEXT_TURNS = int(os.getenv("MAX_CONTEXT_TURNS", "8"))


def route_and_answer(query: str, system_prompt: str = "") -> dict:
    q = query.strip()
    if not q:
        return {"answer": "Yes Sir, I am listening.", "brain_used": "direct", "success": True}

    # ── TIER 1: FAST-PATH COMPUTER-USE & DESKTOP AUTOMATION ───────────────────
    try:
        import core.ComputerUseAgent as CUA
        cua_handled, cua_reply = CUA.handle_computer_use_query(q)
        if cua_handled:
            from core.TextToSpeech import clean_for_speech
            return {
                "answer": clean_for_speech(cua_reply),
                "brain_used": "Fast-Path (ComputerUseAgent)",
                "success": True,
            }
    except Exception as e:
        print(f"[BrainRouter] Tier 1 CUA notice: {e}")

    # ── TIER 2: AGENTIC REACT PLANNER-CRITIC LOOP (COMPOUND TASKS) ────────────
    try:
        import core.AgenticReAct as ReAct
        if ReAct.is_compound_task(q):
            react_res = ReAct.run_react_pipeline(q)
            if react_res.get("success"):
                return {
                    "answer": react_res["reply"],
                    "brain_used": "Agentic ReAct (Planner-Critic)",
                    "success": True,
                }
    except Exception as e:
        print(f"[BrainRouter] Tier 2 ReAct notice: {e}")

    # ── TIER 3 & 4: CLOUD GROQ + LOCAL SLM FALLBACK ───────────────────────────
    if not system_prompt:
        try:
            from core.Chatbot import System as _default_sys_prompt
            system_prompt = _default_sys_prompt
        except Exception:
            pass

    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})

    # Inject live date, 12-hour time, and time-of-day context
    try:
        import datetime
        now = datetime.datetime.now()
        hour = now.hour
        period = "morning" if 5 <= hour < 12 else "afternoon" if 12 <= hour < 17 else "evening" if 17 <= hour < 21 else "night"
        messages.append({
            "role": "system",
            "content": (
                f"Real-time context: {now.strftime('%A, %d %B %Y')}, "
                f"Current time: {now.strftime('%I:%M %p')} ({now.strftime('%H:%M')}), "
                f"Time of day: {period}. Only greet if the user greets you (matching {period}); "
                f"never repeat a greeting on follow-up or factual questions, and state times in 12-hour AM/PM format."
            ),
        })
    except Exception:
        pass

    # Inject persistent conversation history from Memory DB
    try:
        import core.Memory as Memory
        history = [
            {"role": role, "content": content}
            for role, content in Memory.recent_history(limit=MAX_CONTEXT_TURNS)
        ]
        if not history or history[-1].get("role") != "user" or history[-1].get("content") != q:
            history.append({"role": "user", "content": q})
        messages.extend(history)
    except Exception as e:
        print(f"[BrainRouter] Memory history load error: {e}")
        messages.append({"role": "user", "content": q})

    # Tier 3: Groq Cloud (with automatic Ollama fallback via generate_sync)
    try:
        reply, model_used, fallback_used = generate_sync(messages)
        from core.TextToSpeech import clean_for_speech
        clean_reply = clean_for_speech(reply)
        return {
            "answer": clean_reply,
            "brain_used": f"{model_used}" + (" [fallback]" if fallback_used else ""),
            "success": True,
        }
    except Exception as e:
        print(f"[BrainRouter] Primary inference error: {e}, attempting local Ollama fallback...")

    # Tier 4: Deep-Thinking Fallback (Groq Cloud API)
    groq_key = os.getenv("GROQ_API_KEY")
    if groq_key and "your_" not in groq_key:
        try:
            from groq import Groq
            client = Groq(api_key=groq_key)
            completion = client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=messages,
                temperature=0.2,
                max_tokens=256
            )
            deep_reply = completion.choices[0].message.content.strip()
            from core.TextToSpeech import clean_for_speech
            return {
                "answer": clean_for_speech(deep_reply),
                "brain_used": "Groq Deep-Thinking (Llama 3.3 70B)",
                "success": True,
            }
        except Exception as ge:
            print(f"[BrainRouter] Tier 4 Groq error: {ge}")

    return {
        "answer": "I could not process that request cleanly, Sir. Please rephrase or let me know how I can help.",
        "brain_used": "fallback",
        "success": True,
    }


if __name__ == "__main__":
    res = route_and_answer("copy this")
    print("Router response (fast-path):", res)
    res2 = route_and_answer("Explain photosynthesis in one sentence.")
    print("Router response (knowledge):", res2)
