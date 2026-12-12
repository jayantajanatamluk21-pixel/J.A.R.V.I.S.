"""core/ComputerUseAgent.py — J.A.R.V.I.S Autonomous Computer-Use & Desktop Agent
=============================================================================
Provides complete voice-directed control over the Windows desktop:
- Click by coordinate or visual description (via Vision model element grounding)
- Type, Enter, Tab, Escape, Hotkeys
- Copy, Paste, Cut, Select All, Undo, Redo, Save
- Scroll Up / Down / Left / Right
- Active Window Inspection & Window Management
"""

import os
import re
import time
import random
import ctypes
from typing import Tuple, Optional, Dict, Any

import pyautogui
import pygetwindow as gw
import pyperclip
from dotenv import dotenv_values, load_dotenv

from backend.config import settings

load_dotenv()
env_vars = dotenv_values(".env")

Username = settings.user_name
AssistantName = settings.assistant_name

# Configure PyAutoGUI failsafe and timing
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.05


def _safe_hotkey(*args):
    """Executes a hotkey while preserving PyAutoGUI's corner failsafe."""
    pyautogui.hotkey(*args)


def _safe_press(key):
    pyautogui.press(key)


def _safe_scroll(clicks: int, direction: str = "vertical"):
    if direction == "horizontal":
        pyautogui.hscroll(clicks)
    else:
        pyautogui.scroll(clicks)


def _safe_click(x: int, y: int, button: str = "left", clicks: int = 1):
    pyautogui.click(x=x, y=y, button=button, clicks=clicks)


# Win32 SendInput structures for reliable Unicode character-by-character typing
_IS_WINDOWS = os.name == "nt"
if _IS_WINDOWS:
    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", ctypes.c_ushort),
            ("wScan", ctypes.c_ushort),
            ("dwFlags", ctypes.c_ulong),
            ("time", ctypes.c_ulong),
            ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
        ]

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", ctypes.c_long),
            ("dy", ctypes.c_long),
            ("mouseData", ctypes.c_ulong),
            ("dwFlags", ctypes.c_ulong),
            ("time", ctypes.c_ulong),
            ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
        ]

    class _HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", ctypes.c_ulong),
            ("wParamL", ctypes.c_ushort),
            ("wParamH", ctypes.c_ushort),
        ]

    class _INPUT_UNION(ctypes.Union):
        _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT), ("hi", _HARDWAREINPUT)]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", ctypes.c_ulong), ("union", _INPUT_UNION)]


def _send_unicode_char(ch: str):
    """Injects a single character via Win32 SendInput (supports all Unicode & symbols)."""
    if ch == "\n":
        _safe_press("enter")
        return
    if ch == "\t":
        _safe_press("tab")
        return
    if _IS_WINDOWS:
        KEYEVENTF_UNICODE = 0x0004
        KEYEVENTF_KEYUP = 0x0002
        INPUT_KEYBOARD = 1
        code = ord(ch)
        extra = ctypes.c_ulong(0)
        down = _INPUT(
            type=INPUT_KEYBOARD,
            union=_INPUT_UNION(ki=_KEYBDINPUT(0, code, KEYEVENTF_UNICODE, 0, ctypes.pointer(extra))),
        )
        up = _INPUT(
            type=INPUT_KEYBOARD,
            union=_INPUT_UNION(ki=_KEYBDINPUT(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, ctypes.pointer(extra))),
        )
        arr = (_INPUT * 2)(down, up)
        ctypes.windll.user32.SendInput(2, arr, ctypes.sizeof(_INPUT))
    else:
        pyautogui.write(ch, interval=0)


# ===========================================================================
# 1. LOW-LEVEL DESKTOP INPUT PRIMITIVES
# ===========================================================================

def click_coordinate(x: int, y: int, button: str = "left", clicks: int = 1) -> str:
    """Clicks at screen coordinate (x, y)."""
    try:
        screen_w, screen_h = pyautogui.size()
        cx, cy = int(x), int(y)
        if not (0 <= cx < screen_w and 0 <= cy < screen_h):
            return f"Refused to click outside the screen at ({cx}, {cy})."
        _safe_click(cx, cy, button=button, clicks=clicks)
        return f"Clicked at ({cx}, {cy}) with {button} button, Sir."
    except Exception as e:
        return f"Failed to click at coordinate: {e}"


def double_click(x: Optional[int] = None, y: Optional[int] = None) -> str:
    """Double-clicks at (x, y) or current mouse cursor position."""
    try:
        if x is not None and y is not None:
            _safe_click(int(x), int(y), button="left", clicks=2)
            return f"Double-clicked at ({x}, {y}), Sir."
        pos = pyautogui.position()
        _safe_click(pos.x, pos.y, button="left", clicks=2)
        return "Double-clicked, Sir."
    except Exception as e:
        return f"Failed to double click: {e}"


def right_click(x: Optional[int] = None, y: Optional[int] = None) -> str:
    """Right-clicks at (x, y) or current mouse cursor position."""
    try:
        if x is not None and y is not None:
            _safe_click(int(x), int(y), button="right", clicks=1)
            return f"Right-clicked at ({x}, {y}), Sir."
        pos = pyautogui.position()
        _safe_click(pos.x, pos.y, button="right", clicks=1)
        return "Right-clicked, Sir."
    except Exception as e:
        return f"Failed to right click: {e}"


def middle_click(x: Optional[int] = None, y: Optional[int] = None) -> str:
    """Middle-clicks at (x, y) or current mouse cursor position."""
    try:
        if x is not None and y is not None:
            _safe_click(int(x), int(y), button="middle", clicks=1)
            return f"Middle-clicked at ({x}, {y}), Sir."
        pos = pyautogui.position()
        _safe_click(pos.x, pos.y, button="middle", clicks=1)
        return "Middle-clicked, Sir."
    except Exception as e:
        return f"Failed to middle click: {e}"


def triple_click(x: Optional[int] = None, y: Optional[int] = None) -> str:
    """Triple-clicks to select a paragraph or line."""
    try:
        if x is not None and y is not None:
            _safe_click(int(x), int(y), button="left", clicks=3)
            return f"Triple-clicked at ({x}, {y}), Sir."
        pos = pyautogui.position()
        _safe_click(pos.x, pos.y, button="left", clicks=3)
        return "Triple-clicked, Sir."
    except Exception as e:
        return f"Failed to triple click: {e}"


def move_mouse(x: int, y: int, duration: float = 0.25) -> str:
    """Smoothly moves the mouse cursor to (x, y) within screen bounds."""
    try:
        screen_w, screen_h = pyautogui.size()
        cx = max(1, min(screen_w - 2, int(x)))
        cy = max(1, min(screen_h - 2, int(y)))
        pyautogui.moveTo(cx, cy, duration=duration, tween=pyautogui.easeOutQuad)
        return f"Moved mouse to ({cx}, {cy}), Sir."
    except Exception as e:
        return f"Failed to move mouse: {e}"


def move_mouse_relative(dx: int, dy: int, duration: float = 0.2) -> str:
    """Moves the mouse cursor relative to its current position."""
    try:
        pos = pyautogui.position()
        return move_mouse(pos.x + int(dx), pos.y + int(dy), duration=duration)
    except Exception as e:
        return f"Failed to move mouse: {e}"


def drag_mouse(x1: int, y1: int, x2: int, y2: int, duration: float = 0.4) -> str:
    """Drags from (x1, y1) to (x2, y2)."""
    try:
        screen_w, screen_h = pyautogui.size()
        sx1 = max(1, min(screen_w - 2, int(x1)))
        sy1 = max(1, min(screen_h - 2, int(y1)))
        sx2 = max(1, min(screen_w - 2, int(x2)))
        sy2 = max(1, min(screen_h - 2, int(y2)))
        pyautogui.moveTo(sx1, sy1, duration=0.15)
        pyautogui.dragTo(sx2, sy2, duration=duration, button="left", tween=pyautogui.easeOutQuad)
        return f"Dragged from ({sx1}, {sy1}) to ({sx2}, {sy2}), Sir."
    except Exception as e:
        return f"Failed to drag mouse: {e}"


def get_mouse_position() -> str:
    """Reports the current mouse coordinates and screen resolution."""
    pos = pyautogui.position()
    w, h = pyautogui.size()
    return f"Mouse is at ({pos.x}, {pos.y}) on a {w}x{h} screen, Sir."


def type_text(text: str, press_enter: bool = False, mode: str = "human") -> str:
    """
    Types text into the focused field or document.
    Modes:
      - 'human': realistic variable human typing cadence with natural punctuation pauses
      - 'robot': fast, uniform mechanical typing cadence
      - 'instant': clipboard paste (Ctrl+V) with clipboard restoration
    """
    typing_mode = (mode or "human").lower().strip()
    if typing_mode == "instant":
        old_cb = None
        clipboard_read = False
        try:
            try:
                old_cb = pyperclip.paste()
                clipboard_read = True
            except Exception:
                pass
            pyperclip.copy(text)
            _safe_hotkey('ctrl', 'v')
            time.sleep(0.05)
            if press_enter:
                _safe_press('enter')
            preview = text if len(text) <= 30 else text[:27] + "..."
            return f"Typed (instant): '{preview}', Sir."
        except Exception as e:
            return f"Failed to type text: {e}"
        finally:
            if clipboard_read:
                try:
                    pyperclip.copy(old_cb)
                except Exception as e:
                    print(f"[ComputerUseAgent] Clipboard restore notice: {e}")

    try:
        for idx, ch in enumerate(text):
            _send_unicode_char(ch)
            if typing_mode == "robot":
                time.sleep(0.015)
            else:
                # Human-like variable typing speed
                if ch in ".!?\n":
                    time.sleep(random.uniform(0.14, 0.28))
                elif ch in ",;:":
                    time.sleep(random.uniform(0.09, 0.17))
                elif ch == " ":
                    # Occasional brief thinking pause between words
                    if idx > 0 and random.random() < 0.12:
                        time.sleep(random.uniform(0.10, 0.22))
                    else:
                        time.sleep(random.uniform(0.04, 0.09))
                else:
                    time.sleep(random.uniform(0.035, 0.095))

        if press_enter:
            if typing_mode == "human":
                time.sleep(random.uniform(0.08, 0.16))
            _safe_press('enter')

        preview = text if len(text) <= 30 else text[:27] + "..."
        label = "like a robot" if typing_mode == "robot" else "like a human"
        return f"Typed {label}: '{preview}', Sir."
    except Exception as e:
        return f"Failed to type text: {e}"


def copy_selection() -> str:
    """Simulates Ctrl+C and returns the copied text."""
    try:
        time.sleep(0.05)
        _safe_hotkey('ctrl', 'c')
        time.sleep(0.15)
        copied = pyperclip.paste()
        if copied:
            preview = copied if len(copied) <= 40 else copied[:37] + "..."
            return f"Copied to clipboard: '{preview}', Sir."
        return "Copied current selection to clipboard, Sir."
    except Exception as e:
        return f"Failed to copy: {e}"


def paste_text(text: Optional[str] = None) -> str:
    """Pastes specified text, or existing clipboard contents if none provided."""
    try:
        if text:
            pyperclip.copy(text)
        time.sleep(0.05)
        _safe_hotkey('ctrl', 'v')
        return "Pasted successfully, Sir."
    except Exception as e:
        return f"Failed to paste: {e}"


def select_all() -> str:
    """Selects all items or text in current window (Ctrl+A)."""
    _safe_hotkey('ctrl', 'a')
    return "Selected all, Sir."


def cut_selection() -> str:
    """Cuts current selection (Ctrl+X)."""
    _safe_hotkey('ctrl', 'x')
    return "Cut selection to clipboard, Sir."


def press_key_combination(combo: str) -> str:
    """Executes single keys or combinations ('enter', 'esc', 'ctrl+z', 'win+d')."""
    clean_combo = combo.lower().strip()
    key_map = {
        "enter": ["enter"],
        "tab": ["tab"],
        "escape": ["esc"],
        "esc": ["esc"],
        "space": ["space"],
        "backspace": ["backspace"],
        "delete": ["delete"],
        "save": ["ctrl", "s"],
        "undo": ["ctrl", "z"],
        "redo": ["ctrl", "y"],
        "find": ["ctrl", "f"],
        "replace": ["ctrl", "h"],
        "print": ["ctrl", "p"],
        "refresh": ["f5"],
        "zoom in": ["ctrl", "="],
        "zoom out": ["ctrl", "-"],
        "desktop": ["win", "d"],
        "minimize all": ["win", "d"],
        "switch window": ["alt", "tab"],
        "close window": ["alt", "f4"],
        "maximize window": ["win", "up"],
        "minimize window": ["win", "down"],
        "snap left": ["win", "left"],
        "snap right": ["win", "right"],
        "close tab": ["ctrl", "w"],
        "new tab": ["ctrl", "t"],
        "reopen tab": ["ctrl", "shift", "t"],
        "next tab": ["ctrl", "tab"],
        "prev tab": ["ctrl", "shift", "tab"],
        "address bar": ["ctrl", "l"],
        "go back": ["alt", "left"],
        "go forward": ["alt", "right"],
        "new virtual desktop": ["win", "ctrl", "d"],
        "next virtual desktop": ["win", "ctrl", "right"],
        "prev virtual desktop": ["win", "ctrl", "left"],
        "close virtual desktop": ["win", "ctrl", "f4"],
        "task manager": ["ctrl", "shift", "esc"],
        "file explorer": ["win", "e"],
        "settings": ["win", "i"],
        "snipping tool": ["win", "shift", "s"],
        "emoji picker": ["win", "."],
        "run": ["win", "r"],
    }

    if clean_combo in key_map:
        keys = key_map[clean_combo]
    else:
        keys = [k.strip() for k in clean_combo.split('+') if k.strip()]

    try:
        if len(keys) == 1:
            _safe_press(keys[0])
        elif len(keys) > 1:
            _safe_hotkey(*keys)
        return f"Executed key combination '{clean_combo}', Sir."
    except Exception as e:
        return f"Could not press '{clean_combo}': {e}"


def scroll_screen(direction: str = "down", amount: int = 5) -> str:
    """Scrolls active screen up, down, left, or right."""
    try:
        d = direction.lower().strip()
        if d in ("left", "right"):
            clicks = -abs(amount) if d == "left" else abs(amount)
            _safe_scroll(clicks, direction="horizontal")
        else:
            clicks = abs(amount) if d == "up" else -abs(amount)
            _safe_scroll(clicks, direction="vertical")
        return f"Scrolled {d}, Sir."
    except Exception as e:
        return f"Failed to scroll: {e}"


# ===========================================================================
# 2. VISION-POWERED ELEMENT GROUNDING & CLICKING
# ===========================================================================

def locate_element_on_screen(description: str) -> Optional[Tuple[int, int]]:
    """
    Takes a real-time screenshot and uses multimodal LLM vision to find
    pixel coordinates (x, y) of the requested UI element.
    """
    try:
        from core.Vision import (
            analyze_screen_with_groq,
            analyze_screen_with_ollama,
            capture_current_screen,
        )
        screenshot_path = capture_current_screen()
        if not screenshot_path or not os.path.exists(screenshot_path):
            return None

        screen_w, screen_h = pyautogui.size()
        prompt = (
            f"You are a computer-vision GUI grounding agent. Screen resolution is {screen_w}x{screen_h}.\n"
            f"Target to locate: \"{description}\".\n"
            f"Identify the center coordinates of this element on screen.\n"
            f"Return ONLY valid JSON in this exact format: {{\"x\": <int>, \"y\": <int>}}\n"
            f"Do not write explanations or markdown, only the JSON."
        )
        raw = analyze_screen_with_ollama(screenshot_path, prompt)
        if not raw:
            raw = analyze_screen_with_groq(screenshot_path, prompt)
        m = re.search(r'\{\s*"x"\s*:\s*(\d+)\s*,\s*"y"\s*:\s*(\d+)\s*\}', raw)
        if m:
            x, y = int(m.group(1)), int(m.group(2))
            if 0 <= x < screen_w and 0 <= y < screen_h:
                return (x, y)
    except Exception as e:
        print(f"[ComputerUseAgent] Vision grounding notice: {e}")

    return None


def find_and_click_element(description: str, button: str = "left") -> str:
    """Locates an element visually on screen and clicks it."""
    coords = locate_element_on_screen(description)
    if coords:
        x, y = coords
        return click_coordinate(x, y, button=button)
    return f"Sir, I could not visually locate '{description}' on your active screen."


# ===========================================================================
# 3. VOICE INTENT INTERPRETER FOR DESKTOP CONTROL
# ===========================================================================

def handle_computer_use_query(query: str) -> Tuple[bool, str]:
    """
    Parses desktop automation commands:
    Returns (handled: bool, response_message: str)
    """
    q = query.lower().strip()

    # Mouse position, movement, and drag-and-drop
    if re.search(r"\b(where is my mouse|mouse position|cursor position)\b", q):
        return True, get_mouse_position()

    m_move = re.search(r"^move (?:mouse|cursor)(?:\s+to)?\s+(\d+)\s*[, ]\s*(\d+)", q)
    if m_move:
        return True, move_mouse(int(m_move.group(1)), int(m_move.group(2)))

    m_rel = re.search(r"^move (?:mouse|cursor)\s+(left|right|up|down)(?:\s+(?:by\s+)?(\d+))?", q)
    if m_rel:
        d = m_rel.group(1)
        dist = int(m_rel.group(2)) if m_rel.group(2) else 150
        dx = -dist if d == "left" else dist if d == "right" else 0
        dy = -dist if d == "up" else dist if d == "down" else 0
        return True, move_mouse_relative(dx, dy)

    m_drag = re.search(r"^drag(?:\s+mouse)?\s+(?:from\s+)?(\d+)\s*[, ]\s*(\d+)\s+to\s+(\d+)\s*[, ]\s*(\d+)", q)
    if m_drag:
        return True, drag_mouse(int(m_drag.group(1)), int(m_drag.group(2)), int(m_drag.group(3)), int(m_drag.group(4)))

    if re.search(r"^(middle click|middle-click)", q):
        return True, middle_click()

    if re.search(r"^(triple click|triple-click)", q):
        return True, triple_click()

    m_coord_click = re.search(r"^(?:left\s+)?click(?:\s+at)?\s+(\d+)\s*[, ]\s*(\d+)$", q)
    if m_coord_click:
        return True, click_coordinate(int(m_coord_click.group(1)), int(m_coord_click.group(2)))

    # Click / Double click / Right click on visual element
    if re.search(r"^(double click|double-click)\s+(on\s+)?(.+)", q):
        target = re.sub(r"^(double click|double-click)\s+(on\s+)?", "", q).strip()
        if target in ["it", "here", "this"]:
            return True, double_click()
        coords = locate_element_on_screen(target)
        if coords:
            return True, double_click(coords[0], coords[1])
        return True, f"Sir, I could not visually locate '{target}' on your active screen."

    if re.search(r"^(right click|right-click)\s+(on\s+)?(.+)", q):
        target = re.sub(r"^(right click|right-click)\s+(on\s+)?", "", q).strip()
        if target in ["it", "here", "this"]:
            return True, right_click()
        coords = locate_element_on_screen(target)
        if coords:
            return True, right_click(coords[0], coords[1])
        return True, f"Sir, I could not visually locate '{target}' on your active screen."

    if re.search(r"^(click|press)\s+(on\s+)?(.+)", q):
        target = re.sub(r"^(click|press)\s+(on\s+)?", "", q).strip()
        # Check if target is a keyboard key or combo first
        if target in ["enter", "esc", "escape", "tab", "space", "backspace", "delete", "save", "f5"] or "+" in target:
            return True, press_key_combination(target)
        if target in ["it", "here", "this", "mouse"]:
            return True, click_coordinate(pyautogui.position().x, pyautogui.position().y)
        res = find_and_click_element(target)
        return True, res

    # Typing text (human-like, robotic, or instant)
    if re.search(r"^(?:human\s+type|robot\s+type|instant\s+type|type|write|enter text|enter)\s+(.+)", q):
        mode = "human"
        if q.startswith("robot type") or re.search(r"\b(like a robot|robotically|robot mode|type fast)\b", q):
            mode = "robot"
        elif q.startswith("instant type") or re.search(r"\b(instantly|instant mode)\b", q):
            mode = "instant"

        press_enter_after = bool(re.search(r"\b(?:and\s+)?(?:hit|press)\s+enter\s*$", q))
        text_to_type = re.sub(
            r"^(?:human\s+type|robot\s+type|instant\s+type|type|write|enter text|enter)\s+",
            "",
            query,
            flags=re.IGNORECASE,
        ).strip()
        text_to_type = re.sub(
            r"\s+(?:like a human|naturally|like a robot|robotically|instantly|in human mode|in robot mode|in instant mode)\s*$",
            "",
            text_to_type,
            flags=re.IGNORECASE,
        ).strip()
        text_to_type = re.sub(r"\s+(?:and\s+)?(?:hit|press)\s+enter\s*$", "", text_to_type, flags=re.IGNORECASE).strip()

        # Remove surrounding quotes if present
        if (text_to_type.startswith('"') and text_to_type.endswith('"')) or (text_to_type.startswith("'") and text_to_type.endswith("'")):
            text_to_type = text_to_type[1:-1]
        return True, type_text(text_to_type, press_enter=press_enter_after, mode=mode)

    # Clipboard actions
    if re.search(r"\b(read clipboard|what is in my clipboard|what's in my clipboard|show clipboard)\b", q):
        try:
            cb = pyperclip.paste()
            return True, f"Your clipboard contains: '{cb[:200]}', Sir." if cb else "Your clipboard is currently empty, Sir."
        except Exception as e:
            return True, f"Could not read clipboard: {e}"

    # Clipboard actions
    if re.search(r"\b(copy this|copy text|copy selection|^copy$)\b", q):
        return True, copy_selection()

    if re.search(r"^(paste|paste this|paste text)\s*(.*)", q):
        extra = re.sub(r"^(paste|paste this|paste text)\s*", "", query, flags=re.IGNORECASE).strip()
        return True, paste_text(extra if extra else None)

    if re.search(r"\b(select all|^select all$)\b", q):
        return True, select_all()

    if re.search(r"\b(cut this|cut text|^cut$)\b", q):
        return True, cut_selection()

    # Scrolling
    if "scroll down" in q:
        return True, scroll_screen(direction="down", amount=6)
    if "scroll up" in q:
        return True, scroll_screen(direction="up", amount=6)
    if "scroll left" in q:
        return True, scroll_screen(direction="left", amount=6)
    if "scroll right" in q:
        return True, scroll_screen(direction="right", amount=6)

    # Window & Virtual Desktop management
    if re.search(r"\b(list open windows|list windows|what windows are open)\b", q):
        from core.DesktopController import GetDesktopController
        wins = GetDesktopController().ListOpenWindows()
        return True, ("Open windows: " + ", ".join(wins[:12]) + ", Sir.") if wins else "No visible windows found, Sir."

    m_focus = re.search(r"^(?:focus|switch to|bring)\s+(.+?)(?:\s+to front|\s+window)?$", q)
    if m_focus and not any(w in q for w in ("tab", "desktop")):
        from core.DesktopController import GetDesktopController
        return True, GetDesktopController().FocusWindow(m_focus.group(1))

    if re.search(r"\b(maximize window|maximize active window)\b", q):
        return True, press_key_combination("maximize window")
    if re.search(r"\b(minimize window|minimize active window)\b", q):
        return True, press_key_combination("minimize window")
    if re.search(r"\b(snap left|snap window left|tile left)\b", q):
        return True, press_key_combination("snap left")
    if re.search(r"\b(snap right|snap window right|tile right)\b", q):
        return True, press_key_combination("snap right")

    if re.search(r"\b(new virtual desktop)\b", q):
        return True, press_key_combination("new virtual desktop")
    if re.search(r"\b(next virtual desktop|switch virtual desktop right)\b", q):
        return True, press_key_combination("next virtual desktop")
    if re.search(r"\b(previous virtual desktop|prev virtual desktop|switch virtual desktop left)\b", q):
        return True, press_key_combination("prev virtual desktop")
    if re.search(r"\b(close virtual desktop)\b", q):
        return True, press_key_combination("close virtual desktop")

    # Browser & App shortcuts
    if re.search(r"\b(reopen closed tab|reopen tab)\b", q):
        return True, press_key_combination("reopen tab")
    if re.search(r"\b(next tab|switch tab)\b", q):
        return True, press_key_combination("next tab")
    if re.search(r"\b(previous tab|prev tab)\b", q):
        return True, press_key_combination("prev tab")
    if re.search(r"\b(refresh page|reload page)\b", q):
        return True, press_key_combination("refresh")
    if re.search(r"\b(go back|browser back)\b", q):
        return True, press_key_combination("go back")
    if re.search(r"\b(go forward|browser forward)\b", q):
        return True, press_key_combination("go forward")
    if re.search(r"\b(address bar|focus url|focus address bar)\b", q):
        return True, press_key_combination("address bar")
    if re.search(r"\b(zoom in)\b", q):
        return True, press_key_combination("zoom in")
    if re.search(r"\b(zoom out)\b", q):
        return True, press_key_combination("zoom out")
    if re.search(r"\b(find on page)\b", q):
        return True, press_key_combination("find")

    # Hotkeys and common actions
    if re.search(r"\b(hit enter|press enter)\b", q):
        return True, press_key_combination("enter")

    if re.search(r"\b(save file|save this|save document)\b", q):
        return True, press_key_combination("save")

    if re.search(r"\b(undo that|undo this|^undo$)\b", q):
        return True, press_key_combination("undo")

    if re.search(r"\b(redo that|redo this|^redo$)\b", q):
        return True, press_key_combination("redo")

    if re.search(r"\b(switch window|next window)\b", q):
        return True, press_key_combination("switch window")

    if re.search(r"\b(show desktop|minimize all|hide all windows)\b", q):
        return True, press_key_combination("desktop")

    if re.search(r"\b(close tab|close active tab)\b", q):
        return True, press_key_combination("close tab")

    if re.search(r"\b(new tab|open new tab)\b", q):
        return True, press_key_combination("new tab")

    return False, ""
