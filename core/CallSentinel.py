"""
core/CallSentinel.py — J.A.R.V.I.S WhatsApp Call Auto-Answer
--------------------------------------------------------------
WhatsApp has no official API for voice/video calls (only the desktop/mobile
apps can place or receive them), so there is no "send an accept signal"
endpoint to call. What this module automates instead is the WhatsApp
DESKTOP app's own on-screen Accept button, on YOUR machine, using the same
Windows UI Automation that screen readers use to find and press buttons by
name. It never touches WhatsApp's servers or anyone else's account.

Requires the WhatsApp Desktop app (not just WhatsApp Web) to be installed,
signed in, and left running, plus the `pywinauto` package:
    pip install pywinauto

Two ways to use it:
  1. On demand: "JARVIS, answer my WhatsApp call" -> answer_whatsapp_call_now()
  2. Always-on: a background thread that answers every incoming WhatsApp
     call automatically. OFF by default — opt in with
     WHATSAPP_AUTO_ANSWER=1 in .env, or the voice command
     "start answering my whatsapp calls".

Caveat: this depends on WhatsApp Desktop's current button labels/layout.
If WhatsApp changes their UI, the matching below may need a name tweak.
"""

import os
import time
import threading

_sentinel_thread = None
_sentinel_stop = threading.Event()
_auto_answer_enabled = os.getenv("WHATSAPP_AUTO_ANSWER", "0").strip().lower() in ("1", "true")
_alert_callback = None  # Injected from Main.py: fn(str) -> show + speak
_last_answered_at = 0.0
_DEBOUNCE_SECONDS = 8  # avoid re-clicking the same call window repeatedly

_ACCEPT_NAMES = ("accept", "answer", "answer call", "pick up")
_IGNORE_NAMES = ("decline", "reject", "end call", "hang up", "ignore")


def _pywinauto_available():
    try:
        import pywinauto  # noqa: F401
        return True
    except ImportError:
        return False


def _find_and_click_accept_button() -> bool:
    """
    Looks across all open WhatsApp windows for a visible button whose
    accessible name matches an "accept/answer" call control, and clicks it.
    Returns True if a call was found and answered.
    """
    from pywinauto import Desktop

    for win in Desktop(backend="uia").windows():
        try:
            title = (win.window_text() or "").lower()
        except Exception:
            continue
        if "whatsapp" not in title:
            continue

        try:
            buttons = win.descendants(control_type="Button")
        except Exception:
            continue

        for btn in buttons:
            try:
                name = (btn.window_text() or "").strip().lower()
            except Exception:
                continue
            if not name or any(bad in name for bad in _IGNORE_NAMES):
                continue
            if any(good in name for good in _ACCEPT_NAMES):
                try:
                    if not btn.is_visible() or not btn.is_enabled():
                        continue
                    btn.click_input()
                    return True
                except Exception:
                    continue
    return False


def answer_whatsapp_call_now() -> str:
    """One-shot: try to answer a WhatsApp call right now (voice-triggered)."""
    if not _pywinauto_available():
        return (
            "Sir, I need the pywinauto package to control the WhatsApp window. "
            "Please run: pip install pywinauto"
        )
    try:
        if _find_and_click_accept_button():
            return "Answered your WhatsApp call, Sir."
        return "Sir, I don't see an incoming WhatsApp call to answer right now."
    except Exception as e:
        return f"Sir, I couldn't answer the WhatsApp call: {e}"


def _sentinel_loop(interval: float = 1.0):
    global _last_answered_at
    while not _sentinel_stop.is_set():
        time.sleep(interval)
        if not _auto_answer_enabled:
            continue
        now = time.time()
        if now - _last_answered_at < _DEBOUNCE_SECONDS:
            continue
        try:
            if _find_and_click_accept_button():
                _last_answered_at = now
                if _alert_callback:
                    try:
                        _alert_callback("Incoming WhatsApp call — I've answered it for you, Sir.")
                    except Exception:
                        pass
        except Exception as e:
            print(f"[CallSentinel] notice: {e}")


def set_auto_answer(enabled: bool) -> str:
    """Flip auto-answer on/off at runtime (voice command)."""
    global _auto_answer_enabled
    _auto_answer_enabled = bool(enabled)
    state = "enabled" if enabled else "disabled"
    return f"Automatic WhatsApp call answering is now {state}, Sir."


def is_auto_answer_enabled() -> bool:
    return _auto_answer_enabled


def start_call_sentinel(alert_callback=None):
    """
    Starts the background thread that watches for incoming WhatsApp calls.
    The thread always runs, but it only clicks Accept while auto-answer is
    turned on (set_auto_answer / WHATSAPP_AUTO_ANSWER=1 in .env).
    """
    global _sentinel_thread, _alert_callback
    _alert_callback = alert_callback
    _sentinel_stop.clear()

    if not _pywinauto_available():
        print("[CallSentinel] pywinauto not installed — WhatsApp call answering is unavailable "
              "until you run: pip install pywinauto")
        return

    if _sentinel_thread and _sentinel_thread.is_alive():
        return  # Already running

    _sentinel_thread = threading.Thread(target=_sentinel_loop, daemon=True, name="CallSentinel")
    _sentinel_thread.start()
    print(f"[CallSentinel] Started — WhatsApp auto-answer is {'ON' if _auto_answer_enabled else 'OFF (say \"start answering my whatsapp calls\" to enable)'}.")


def stop_call_sentinel():
    """Stops the background WhatsApp call-watching thread."""
    _sentinel_stop.set()
    print("[CallSentinel] Stopped.")