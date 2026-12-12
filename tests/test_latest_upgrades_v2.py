"""
tests/test_latest_upgrades_v2.py
================================
Unit tests verifying the latest J.A.R.V.I.S upgrades:
1. Local Offline Whisper STT & VAD
2. Local Neural TTS & text sanitization
3. Centralized Camera Frame Broker (non-blocking concurrent frames)
4. ComputerUseAgent (Click, Type, Copy, Paste, Hotkeys, Screen Navigation)
5. Agentic ReAct (Planner-Critic compound loop)
6. Multi-Brain Router (Fast-Path SLM + Deep-Thinking Fallback)
"""

import os
import sys
from pathlib import Path

# Ensure root dir on sys.path
ROOT = str(Path(__file__).resolve().parent.parent)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest
import numpy as np


def test_whisper_stt_import_and_vad():
    import whisper
    import core.SpeechToText as STT
    assert STT.QueryModifier("who are you") == "Who are you?"
    assert STT.QueryModifier("open youtube") == "Open youtube."

    model = STT._get_whisper_model()
    assert model is not None, "Local Whisper model should load successfully"

    # Transcribe silent dummy buffer to verify offline inference
    dummy_audio = np.zeros(16000, dtype=np.float32)
    res = model.transcribe(dummy_audio, fp16=False)
    assert isinstance(res, dict)
    assert "text" in res


def test_text_to_speech_engine_and_cleaner():
    from core.TextToSpeech import clean_for_speech

    raw_text = "```python\nprint('hello')\n```\nHere is C++ and C# code w/ [link](https://example.com)!"
    cleaned = clean_for_speech(raw_text)
    assert "```" not in cleaned
    assert "https://" not in cleaned
    assert "C plus plus" in cleaned
    assert "C sharp" in cleaned


def test_camera_frame_broker():
    import core.CameraUtils as CameraUtils

    status = CameraUtils.get_camera_status()
    assert isinstance(status, dict)
    assert "available" in status
    assert "holders" in status

    # Verify get_latest_frame non-blocking call
    ok, frame = CameraUtils.get_latest_frame(copy=True)
    assert isinstance(ok, bool)


def test_computer_use_desktop_actions():
    import core.ComputerUseAgent as CUA

    # Verify voice query matching
    handled, res = CUA.handle_computer_use_query("copy this")
    assert handled is True
    assert "Copied" in res

    handled, res = CUA.handle_computer_use_query("select all")
    assert handled is True
    assert "Selected all" in res

    handled, res = CUA.handle_computer_use_query("scroll down")
    assert handled is True
    assert "Scrolled down" in res

    handled, res = CUA.handle_computer_use_query("hit enter")
    assert handled is True
    assert "enter" in res


def test_agentic_react_planner():
    import core.AgenticReAct as ReAct

    assert ReAct.is_compound_task("Search for weather in Tokyo and then save it in my vault") is True
    assert ReAct.is_compound_task("What is the time?") is False

    plan = ReAct._generate_plan("Search for AAPL stock price and save note to vault")
    assert isinstance(plan, list)
    assert len(plan) >= 1
    assert "tool" in plan[0]


def test_brain_router_fastpath():
    import core.BrainRouter as BR

    # Fast-Path Computer Use
    fast_res = BR.route_and_answer("select all")
    assert fast_res["success"] is True
    assert "Fast-Path" in fast_res["brain_used"]

    # Conversational knowledge
    know_res = BR.route_and_answer("Say 'Operational' in one word.")
    assert know_res["success"] is True
    assert len(know_res["answer"]) > 0
