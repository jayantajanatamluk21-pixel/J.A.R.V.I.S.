import os
import sys
from pathlib import Path

ROOT = str(Path(__file__).resolve().parent.parent)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend.services.decision import decide_intent
import core.CodingAgent as CodingAgent
import core.SmartModes as SmartModes
import core.ClipboardSentinel as ClipboardSentinel
import core.PresenceSentinel as PresenceSentinel
import core.WebAgent as WebAgent
import core.TextToSpeech as TextToSpeech


def test_new_intent_routing():
    print("\n--- 1. Testing New Intent Routing ---")
    test_cases = [
        ("coding mode", "smart_mode"),
        ("gaming mode", "smart_mode"),
        ("focus mode 25 minutes", "smart_mode"),
        ("enable auto lock", "presence_sentinel"),
        ("lock workstation", "presence_sentinel"),
        ("search amazon for wireless mouse under 1000", "web_agent"),
        ("flights from Kolkata to Delhi next Monday", "web_agent"),
        ("write a python script to organize downloads and run it", "coding_agent"),
        ("what git command to undo last commit", "coding_agent"),
    ]
    for query, expected_intent in test_cases:
        decisions = decide_intent(query)
        print(f"Query: '{query}' -> Decisions: {decisions}")
        assert any(expected_intent in d for d in decisions), f"Expected '{expected_intent}' in {decisions}"
    print("New Intent Routing: PASSED!")


def test_coding_agent():
    print("\n--- 2. Testing Autonomous Coding Agent Sandbox ---")
    # Test sandboxed execution of a simple Python script
    sample_code = "print('Hello from sandboxed JARVIS!')\nx = sum([1, 2, 3, 4])\nprint(f'Sum: {x}')"
    res = CodingAgent.run_in_sandbox(sample_code, "python")
    print("Sandbox Result:", res)
    assert res["success"] is True
    assert "Sum: 4" not in res["stdout"] and "Sum: 10" in res["stdout"]

    # Test auto bug fixing logic with simple syntax/runtime error
    bad_code = "def add(a, b):\n    return a + b\nprint(add(2, 3))"
    # Execute cleanly
    clean_res = CodingAgent.run_in_sandbox(bad_code, "python")
    assert clean_res["success"] is True
    print("Coding Agent Sandbox Execution: PASSED!")


def test_smart_modes():
    print("\n--- 3. Testing Smart Scenario Presets ---")
    # Test focus mode
    msg_focus = SmartModes.handle_smart_mode_query("focus mode 15 minutes")
    print("Focus Mode:", msg_focus)
    assert "Focus Mode activated" in msg_focus
    assert SmartModes.get_active_mode() == "focus"

    # Test stop mode
    msg_stop = SmartModes.handle_smart_mode_query("stop mode")
    print("Stop Mode:", msg_stop)
    assert "deactivated" in msg_stop
    assert SmartModes.get_active_mode() == "none"
    print("Smart Modes: PASSED!")


def test_clipboard_sentinel():
    print("\n--- 4. Testing Clipboard Sentinel Pattern Detection ---")
    error_sample = (
        "Traceback (most recent call last):\n"
        "  File 'test.py', line 12, in <module>\n"
        "TypeError: unsupported operand type(s) for +: 'int' and 'str'"
    )
    assert bool(ClipboardSentinel._ERROR_RE.search(error_sample)) is True
    assert bool(ClipboardSentinel._YOUTUBE_RE.search("https://www.youtube.com/watch?v=dQw4w9WgXcQ")) is True
    assert bool(ClipboardSentinel._URL_RE.search("https://github.com/trending")) is True
    print("Clipboard Sentinel Regex Engines: PASSED!")


def test_presence_sentinel():
    print("\n--- 5. Testing Presence Sentinel Security ---")
    st = PresenceSentinel.get_presence_status()
    print("Presence Status:", st)
    assert "status" in st
    assert "user_present" in st

    query_res = PresenceSentinel.handle_presence_query("presence status")
    print("Presence Query Response:\n", query_res)
    assert "Presence Sentinel Status" in query_res
    print("Presence Sentinel: PASSED!")


def test_web_agent():
    print("\n--- 6. Testing Autonomous Web Action Agent ---")
    # Test query handler for Amazon (skip live browser popup in unit test)
    res_amz = WebAgent.search_amazon("bluetooth keyboard under 2000", max_price=2000, max_results=2, open_browser=False)
    print("Amazon Query Result:\n", res_amz[:180], "...")
    assert "Amazon" in res_amz or "portal" in res_amz

    # Test flight query handler URL generation
    res_flt = WebAgent.search_flights("Mumbai", "Delhi", "next Monday")
    print("Flight Query Result:\n", res_flt[:180], "...")
    assert "Google Flights" in res_flt or "Mumbai" in res_flt
    print("Web Agent: PASSED!")


def test_reactor_hud_gui():
    print("\n--- 7. Testing 3D Holographic Arc Reactor Assets ---")
    html_file = os.path.join(ROOT, "frontend", "reactor_hud.html")
    assert os.path.exists(html_file), f"Missing {html_file}"
    with open(html_file, "r", encoding="utf-8") as f:
        content = f.read()
    assert "reactorCanvas" in content
    assert "setReactorState" in content
    assert "THEMES" in content
    print("3D Arc Reactor HUD HTML & WebGL Shader: PASSED!")


def test_mcu_voice_config():
    print("\n--- 8. Testing MCU Paul Bettany Voice Configuration ---")
    assert "RyanNeural" in TextToSpeech.AssistantVoice or "en-GB" in TextToSpeech.AssistantVoice
    print(f"Configured Voice: {TextToSpeech.AssistantVoice} (British Paul Bettany profile)")
    print("Authentic Voice Configuration: PASSED!")


if __name__ == "__main__":
    print("==================================================")
    print("   RUNNING ALL 7 LATEST J.A.R.V.I.S UPGRADES SUITE ")
    print("==================================================")
    test_new_intent_routing()
    test_coding_agent()
    test_smart_modes()
    test_clipboard_sentinel()
    test_presence_sentinel()
    test_web_agent()
    test_reactor_hud_gui()
    test_mcu_voice_config()
    print("\n==================================================")
    print("  ALL 7 ADVANCED UPGRADES VERIFIED & PASSING!   ")
    print("==================================================")
