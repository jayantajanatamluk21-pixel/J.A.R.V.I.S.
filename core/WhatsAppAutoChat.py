"""
core/WhatsAppAutoChat.py — J.A.R.V.I.S WhatsApp Auto-Chat (per contact)
--------------------------------------------------------------------------
Lets JARVIS carry on a WhatsApp conversation with ONE named contact on your
behalf — in YOUR casual texting voice, not the "Sir" butler voice — by
reading new incoming messages out of the WhatsApp DESKTOP window (Windows
UI Automation, the same tech a screen reader uses) and typing + sending
replies back into that same chat, the way a human would.

Read before turning this on
----------------------------
1. Requires the WhatsApp DESKTOP app (not just WhatsApp Web), signed in
   and running, plus:  pip install pywinauto
2. WhatsApp's chat window is not a documented API. JARVIS finds the open
   chat bubbles by reading on-screen text and guessing "incoming" vs
   "outgoing" from which side of the window they're on. If a reply gets
   sent to the wrong place, or new messages aren't picked up, call
   dump_chat_elements(contact_name) from a Python shell — it prints every
   piece of text JARVIS can currently see in the window, which tells you
   exactly what to adjust in _read_new_incoming() below.
3. Your friend will not automatically know he's texting an AI instead of
   you. By default, JARVIS sends ONE short heads-up line the first time it
   replies in a given sitting (see DISCLOSE_BY_DEFAULT). You can turn that
   off with WHATSAPP_AUTOCHAT_DISCLOSE=0 in .env, but please think about
   whether your friend would be upset to find out later.
4. This only acts on ONE contact at a time per call to start_auto_chat();
   call it again with a different name to also watch a second contact.
"""

import os
import re
import time
import threading

DISCLOSE_BY_DEFAULT = os.getenv("WHATSAPP_AUTOCHAT_DISCLOSE", "1").strip().lower() in ("1", "true")

_threads = {}            # contact_name_lower -> threading.Thread
_stop_flags = {}         # contact_name_lower -> threading.Event
_seen_counts = {}        # contact_name_lower -> int (how many bubbles already handled)
_disclosed = set()       # contact_name_lower already given the heads-up this run
_alert_callback = None   # Injected from Main.py: fn(str) -> show + speak on the JARVIS side


def _pywinauto_available():
    try:
        import pywinauto  # noqa: F401
        return True
    except ImportError:
        return False


def _get_whatsapp_window():
    from pywinauto import Desktop
    for win in Desktop(backend="uia").windows():
        try:
            title = (win.window_text() or "").lower()
        except Exception:
            continue
        if "whatsapp" in title:
            return win
    return None


def _open_chat(win, contact_name: str) -> bool:
    """Clicks the given contact's row in the chat list to open that thread."""
    name_l = contact_name.strip().lower()
    try:
        candidates = win.descendants(control_type="ListItem") + win.descendants(control_type="Button")
    except Exception:
        return False
    for el in candidates:
        try:
            text = (el.window_text() or "").strip().lower()
        except Exception:
            continue
        if text and name_l in text:
            try:
                el.click_input()
                return True
            except Exception:
                continue
    return False


def _chat_text_elements(win):
    """All visible text-bearing elements currently in the window, left-to-right order."""
    out = []
    try:
        for el in win.descendants(control_type="Text"):
            try:
                text = (el.window_text() or "").strip()
                if not text:
                    continue
                rect = el.rectangle()
                out.append((text, rect.left, rect.right))
            except Exception:
                continue
    except Exception:
        pass
    return out


def dump_chat_elements(contact_name: str):
    """Diagnostic helper: prints every text element JARVIS can see for this contact's chat."""
    if not _pywinauto_available():
        print("pywinauto is not installed. Run: pip install pywinauto")
        return
    win = _get_whatsapp_window()
    if not win:
        print("WhatsApp Desktop window not found — is it open?")
        return
    _open_chat(win, contact_name)
    time.sleep(0.5)
    for text, left, right in _chat_text_elements(win):
        print(f"[left={left:<5} right={right:<5}] {text}")


def _read_new_incoming(win, contact_name: str):
    """
    Returns a list of NEW incoming (not-yet-handled) message strings since
    the last check, using a left/right heuristic: WhatsApp right-aligns
    your own outgoing bubbles and left-aligns the other person's. Adjust
    this if dump_chat_elements() shows it's guessing wrong on your setup.
    """
    key = contact_name.strip().lower()
    elements = _chat_text_elements(win)
    if not elements:
        return []

    try:
        win_rect = win.rectangle()
        midpoint = (win_rect.left + win_rect.right) / 2
    except Exception:
        midpoint = None

    seen_before = _seen_counts.get(key, 0)
    new_elements = elements[seen_before:]
    _seen_counts[key] = len(elements)

    incoming = []
    for text, left, right in new_elements:
        # Skip obvious UI chrome, timestamps-only lines, and very short noise
        if len(text) < 2 or re.fullmatch(r'\d{1,2}:\d{2}(\s?[AP]M)?', text, re.I):
            continue
        is_outgoing = midpoint is not None and left > midpoint
        if not is_outgoing:
            incoming.append(text)
    return incoming


def _get_message_box(win):
    try:
        edits = win.descendants(control_type="Edit")
    except Exception:
        return None
    for el in edits:
        try:
            if el.is_visible() and el.is_enabled():
                return el
        except Exception:
            continue
    return None


def _send_whatsapp_text(win, text: str) -> bool:
    box = _get_message_box(win)
    if not box:
        return False
    try:
        box.click_input()
        box.type_keys(text, with_spaces=True, with_tabs=True)
        box.type_keys("{ENTER}")
        return True
    except Exception as e:
        print(f"[WhatsAppAutoChat] send error: {e}")
        return False


def _clean_for_chat_text(s: str) -> str:
    """Light cleanup so a model reply reads like a normal text, not markdown."""
    s = re.sub(r'```[\s\S]*?```', '', s)
    s = re.sub(r'`([^`]+)`', r'\1', s)
    s = re.sub(r'\*{1,3}([^*]+)\*{1,3}', r'\1', s)
    s = re.sub(r'^\s*[\*\-\+•]\s+', '', s, flags=re.MULTILINE)
    s = re.sub(r'\n{2,}', '\n', s).strip()
    return s


def _generate_friend_reply(username: str, friend_name: str, history: list) -> str:
    from backend.services.model import generate_sync
    system = (
        f"You are {username}, texting your friend {friend_name} on WhatsApp. "
        f"Reply the way {username} would actually text a friend: casual, warm, brief "
        f"(usually 1-3 short sentences), in plain conversational language. "
        f"Do NOT use markdown, bullet points, or a formal/assistant tone. "
        f"Do NOT say 'Sir' or talk like a butler — you ARE {username} here, not an assistant."
    )
    messages = [{"role": "system", "content": system}] + history
    answer, _, _ = generate_sync(messages, temperature=0.7)
    return _clean_for_chat_text(answer.strip())


def _auto_chat_loop(contact_name: str, username: str, interval: float = 4.0):
    key = contact_name.strip().lower()
    stop_flag = _stop_flags[key]
    history = []

    while not stop_flag.is_set():
        time.sleep(interval)
        try:
            win = _get_whatsapp_window()
            if not win:
                continue
            if not _open_chat(win, contact_name):
                continue

            new_messages = _read_new_incoming(win, contact_name)
            if not new_messages:
                continue

            for msg in new_messages:
                history.append({"role": "user", "content": msg})
                reply = _generate_friend_reply(username, contact_name, history)
                history.append({"role": "assistant", "content": reply})

                if DISCLOSE_BY_DEFAULT and key not in _disclosed:
                    disclosure = f"(quick heads up — {username}'s JARVIS assistant is chatting for him right now)"
                    _send_whatsapp_text(win, disclosure)
                    _disclosed.add(key)
                    time.sleep(1)

                _send_whatsapp_text(win, reply)

            if _alert_callback:
                try:
                    _alert_callback(f"Replied to {contact_name} on WhatsApp, Sir.")
                except Exception:
                    pass

        except Exception as e:
            print(f"[WhatsAppAutoChat] notice: {e}")


def start_auto_chat(contact_name: str, username: str = "Sir", alert_callback=None) -> str:
    """Starts auto-chatting with one WhatsApp contact. Call stop_auto_chat() to end it."""
    global _alert_callback
    if alert_callback:
        _alert_callback = alert_callback

    if not _pywinauto_available():
        return "Sir, I need the pywinauto package for this. Please run: pip install pywinauto"

    key = contact_name.strip().lower()
    if key in _threads and _threads[key].is_alive():
        return f"Sir, I'm already chatting with {contact_name} on WhatsApp."

    win = _get_whatsapp_window()
    if not win:
        return "Sir, I can't find an open WhatsApp Desktop window. Please open and sign into it first."
    if not _open_chat(win, contact_name):
        return f"Sir, I couldn't find {contact_name} in your WhatsApp chat list."

    _seen_counts[key] = len(_chat_text_elements(win))  # don't reply to old history
    _stop_flags[key] = threading.Event()
    t = threading.Thread(target=_auto_chat_loop, args=(contact_name, username), daemon=True, name=f"WhatsAppAutoChat-{contact_name}")
    _threads[key] = t
    t.start()
    return f"Right, I'll chat with {contact_name} on WhatsApp for you now, Sir. Say 'stop talking to {contact_name} on whatsapp' when you want me to hand it back."


def stop_auto_chat(contact_name: str) -> str:
    key = contact_name.strip().lower()
    if key not in _stop_flags:
        return f"Sir, I wasn't chatting with {contact_name} on WhatsApp."
    _stop_flags[key].set()
    _disclosed.discard(key)
    return f"Stopped auto-chatting with {contact_name} on WhatsApp, Sir. Back to you."


def list_active_auto_chats() -> list:
    return [name for name, t in _threads.items() if t.is_alive()]