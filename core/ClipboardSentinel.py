"""
core/ClipboardSentinel.py — J.A.R.V.I.S Smart Clipboard Monitor
Monitors clipboard every 1.5 seconds. Detects:
  - Stack traces / compiler errors → instant fix suggestions
  - Foreign language text → auto-translation
  - YouTube / web URLs → offer play or summarize
  - Code snippets → offer to analyze or explain
"""
import re
import sys
import time
import threading
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

_sentinel_thread = None
_sentinel_stop = threading.Event()
_last_clipboard = ""
_show_callback = None   # Injected from Main.py: fn(str) → shows text on GUI


# ─────── Detection helpers ───────

_ERROR_PATTERNS = [
    r"Traceback \(most recent call last\)",
    r"Exception in thread",
    r"Error:.*at line \d+",
    r"SyntaxError|NameError|TypeError|ValueError|AttributeError|ImportError|ModuleNotFoundError",
    r"error TS\d+:",
    r"NullPointerException",
    r"EXCEPTION|FATAL|CRITICAL",
    r"Build FAILED",
    r"error\[E\d+\]:",  # Rust errors
]
_ERROR_RE = re.compile("|".join(_ERROR_PATTERNS), re.IGNORECASE)

_URL_RE = re.compile(r"https?://[^\s]+", re.IGNORECASE)
_YOUTUBE_RE = re.compile(r"https?://(www\.)?(youtube\.com|youtu\.be)/[^\s]+", re.IGNORECASE)

_CODE_INDICATORS = [
    r"def |import |from |class |function |var |let |const |#include",
    r"SELECT |FROM |WHERE |INSERT |CREATE TABLE",
    r"\bif \b.*:\s*$|\bfor \b.*:\s*$|\bwhile \b.*:"
]
_CODE_RE = re.compile("|".join(_CODE_INDICATORS), re.MULTILINE)

# Simple non-ASCII ratio check for foreign language detection
def _is_foreign(text: str) -> bool:
    if len(text) < 10:
        return False
    non_ascii = sum(1 for c in text if ord(c) > 127)
    return (non_ascii / len(text)) > 0.3  # >30% non-ASCII chars


# ─────── LLM helpers ───────

def _llm_quick(prompt: str, system: str) -> str:
    try:
        from backend.services.model import generate_sync
        messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
        answer, _, _ = generate_sync(messages, temperature=0.1)
        return answer.strip()
    except Exception as e:
        return f"[Sentinel LLM]: {e}"


def analyze_error(error_text: str) -> str:
    sys_prompt = (
        "You are JARVIS, an expert debugger. Analyze the error/stack trace and provide: "
        "1) Root cause in one sentence. 2) Fix suggestion in 2-3 steps. Be concise."
    )
    result = _llm_quick(error_text[:1500], sys_prompt)
    return f"🔴 Error detected in clipboard, Sir. {result}"


def translate_text(text: str) -> str:
    sys_prompt = (
        "You are JARVIS. Translate the following text to English. "
        "Respond with only: 'Translation: <translated text>'"
    )
    result = _llm_quick(text[:800], sys_prompt)
    return f"🌐 Foreign text detected, Sir. {result}"


def handle_url(url: str, is_youtube: bool) -> str:
    if is_youtube:
        return f"🎬 YouTube link detected, Sir: {url[:60]}... Say 'play this' or 'summarize this video'."
    return f"🔗 URL copied: {url[:60]}... Say 'open this link' or 'summarize this page'."


def analyze_code_snippet(code: str) -> str:
    sys_prompt = (
        "You are JARVIS, a code reviewer. Briefly explain what this code does in 1-2 sentences "
        "and flag any obvious issues. Be concise."
    )
    result = _llm_quick(code[:800], sys_prompt)
    return f"📋 Code detected in clipboard, Sir. {result}"


# ─────── Sentinel loop ───────

def _sentinel_loop(interval: float = 1.5):
    global _last_clipboard
    try:
        from PyQt5.QtWidgets import QApplication
        from PyQt5.QtGui import QClipboard
        # Must use app clipboard — but we're in a thread, so use subprocess approach
    except ImportError:
        pass

    while not _sentinel_stop.is_set():
        time.sleep(interval)
        try:
            try:
                import pyperclip
                text = (pyperclip.paste() or "").strip()
            except Exception:
                import subprocess
                result = subprocess.run(
                    ["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3
                )
                text = (result.stdout or "").strip()
        except Exception:
            continue

        if not text or text == _last_clipboard or len(text) < 5:
            continue

        # Only process if changed
        _last_clipboard = text
        message = None

        # Priority 1: Error/stack trace detection
        if _ERROR_RE.search(text) and len(text) > 50:
            message = analyze_error(text)

        # Priority 2: YouTube URL
        elif _YOUTUBE_RE.search(text):
            url = _YOUTUBE_RE.search(text).group()
            message = handle_url(url, is_youtube=True)

        # Priority 3: Generic URL
        elif _URL_RE.search(text) and len(text.split()) <= 3:
            url = _URL_RE.search(text).group()
            message = handle_url(url, is_youtube=False)

        # Priority 4: Foreign text
        elif _is_foreign(text) and len(text) > 15:
            message = translate_text(text)

        # Priority 5: Code snippet (longer blocks)
        elif _CODE_RE.search(text) and len(text) > 80 and "\n" in text:
            message = analyze_code_snippet(text)

        if message and _show_callback:
            try:
                _show_callback(f"[Clipboard] {message}")
            except Exception:
                pass


def start_clipboard_sentinel(show_callback=None):
    """
    Start the clipboard monitoring daemon thread.
    show_callback(str): function to display messages on GUI (from Main.py).
    """
    global _sentinel_thread, _show_callback
    _show_callback = show_callback
    _sentinel_stop.clear()

    if _sentinel_thread and _sentinel_thread.is_alive():
        return  # Already running

    _sentinel_thread = threading.Thread(target=_sentinel_loop, daemon=True, name="ClipboardSentinel")
    _sentinel_thread.start()
    print("[ClipboardSentinel] Started — monitoring clipboard every 1.5s.")


def stop_clipboard_sentinel():
    """Stop the clipboard monitoring thread."""
    _sentinel_stop.set()
    print("[ClipboardSentinel] Stopped.")
