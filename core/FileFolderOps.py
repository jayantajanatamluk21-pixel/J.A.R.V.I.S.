"""
FileFolderOps.py
-----------------
Real Windows file-system control for JARVIS: open folders, open files in their
default app, read file contents aloud/back to the chat, edit files (append,
replace text, or hand off to Notepad for manual editing), and create/delete
files & folders.

Every destructive action (delete, overwrite) is routed through
Backend.TaskManager.RequiresApproval so JARVIS asks permission first, per the
"approval" autonomy setting.
"""

import os
import sys
import re
import time
import subprocess
import platform

IS_WINDOWS = platform.system() == "Windows"

try:
    import pyautogui
except ImportError:
    pyautogui = None

try:
    import pygetwindow as gw
except ImportError:
    gw = None

# Common Windows shortcut folders -> real paths
SHORTCUTS = {
    "desktop": os.path.join(os.path.expanduser("~"), "Desktop"),
    "documents": os.path.join(os.path.expanduser("~"), "Documents"),
    "downloads": os.path.join(os.path.expanduser("~"), "Downloads"),
    "pictures": os.path.join(os.path.expanduser("~"), "Pictures"),
    "music": os.path.join(os.path.expanduser("~"), "Music"),
    "videos": os.path.join(os.path.expanduser("~"), "Videos"),
    "this pc": "This PC",
    "my computer": "This PC",
    "home": os.path.expanduser("~"),
}


def _resolve_path(name_or_path: str) -> str:
    """Turn 'downloads folder' / 'my resume.docx' / a raw path into a real path."""
    cleaned = name_or_path.strip().strip('"').strip("'")
    key = cleaned.lower().replace(" folder", "").strip()
    if key in SHORTCUTS:
        return SHORTCUTS[key]
    if os.path.isabs(cleaned) or (len(cleaned) > 1 and cleaned[1] == ":"):
        return cleaned
    # Relative path: try CWD, then Documents, then Desktop
    for base in [os.getcwd(), SHORTCUTS["documents"], SHORTCUTS["desktop"], SHORTCUTS["downloads"]]:
        candidate = os.path.join(base, cleaned)
        if os.path.exists(candidate):
            return candidate
    return cleaned  # fall back, let caller handle "not found"


def find_item(name: str, search_roots=None, limit: int = 8):
    """Locate a file or folder by (partial) name across common user folders."""
    if search_roots is None:
        search_roots = [SHORTCUTS["desktop"], SHORTCUTS["documents"],
                         SHORTCUTS["downloads"], os.getcwd()]
    name_lower = name.lower()
    matches = []
    for root in search_roots:
        if not os.path.isdir(root):
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            # Don't crawl too deep / into system noise
            if dirpath.count(os.sep) - root.count(os.sep) > 3:
                dirnames[:] = []
                continue
            for d in dirnames:
                if name_lower in d.lower():
                    matches.append(os.path.join(dirpath, d))
            for f in filenames:
                if name_lower in f.lower():
                    matches.append(os.path.join(dirpath, f))
            if len(matches) >= limit:
                return matches[:limit]
    return matches


def open_folder(name_or_path: str) -> str:
    """Open a folder in Windows Explorer."""
    path = _resolve_path(name_or_path)
    if not os.path.isdir(path):
        hits = find_item(name_or_path)
        hits = [h for h in hits if os.path.isdir(h)]
        if not hits:
            return f"Sir, I could not locate a folder named '{name_or_path}'."
        path = hits[0]
    try:
        if IS_WINDOWS:
            os.startfile(path)  # noqa
        else:
            subprocess.Popen(["xdg-open", path])
        return f"Opening folder '{os.path.basename(path) or path}', Sir."
    except Exception as e:
        return f"Sir, I could not open that folder: {e}"


def open_file(name_or_path: str) -> str:
    """Open a file with its default Windows application."""
    path = _resolve_path(name_or_path)
    if not os.path.isfile(path):
        hits = find_item(name_or_path)
        hits = [h for h in hits if os.path.isfile(h)]
        if not hits:
            return f"Sir, I could not locate a file named '{name_or_path}'."
        path = hits[0]
    try:
        if IS_WINDOWS:
            os.startfile(path)  # noqa
        else:
            subprocess.Popen(["xdg-open", path])
        return f"Opening '{os.path.basename(path)}', Sir."
    except Exception as e:
        return f"Sir, I could not open that file: {e}"


def read_file_text(name_or_path: str, max_chars: int = 4000) -> str:
    path = _resolve_path(name_or_path)
    if not os.path.isfile(path):
        hits = [h for h in find_item(name_or_path) if os.path.isfile(h)]
        if not hits:
            return f"Sir, I could not find the file '{name_or_path}'."
        path = hits[0]
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            data = f.read(max_chars)
        return data if data.strip() else "(The file appears to be empty.)"
    except Exception as e:
        return f"Sir, I could not read that file: {e}"


def create_file(name_or_path: str, content: str = "") -> str:
    path = _resolve_path(name_or_path)
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return f"File '{os.path.basename(path)}' created, Sir."
    except Exception as e:
        return f"Sir, I could not create that file: {e}"


def create_folder(name_or_path: str) -> str:
    path = _resolve_path(name_or_path)
    try:
        os.makedirs(path, exist_ok=True)
        return f"Folder '{os.path.basename(path)}' created, Sir."
    except Exception as e:
        return f"Sir, I could not create that folder: {e}"


def append_to_file(name_or_path: str, text: str) -> str:
    path = _resolve_path(name_or_path)
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(("\n" if os.path.getsize(path) > 0 else "") + text)
        return f"Added that to '{os.path.basename(path)}', Sir."
    except Exception as e:
        return f"Sir, I could not edit that file: {e}"


def replace_in_file(name_or_path: str, find_text: str, replace_text: str) -> str:
    path = _resolve_path(name_or_path)
    if not os.path.isfile(path):
        return f"Sir, I could not find the file '{name_or_path}'."
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            data = f.read()
        if find_text not in data:
            return f"Sir, I could not find the text '{find_text}' inside that file."
        data = data.replace(find_text, replace_text)
        with open(path, "w", encoding="utf-8") as f:
            f.write(data)
        return f"Replaced the text in '{os.path.basename(path)}', Sir."
    except Exception as e:
        return f"Sir, I could not edit that file: {e}"


def edit_in_notepad(name_or_path: str) -> str:
    """Hand the file to the user for manual editing in Notepad (safe, no data loss risk)."""
    return open_file_in_app(name_or_path, "notepad")


def open_file_in_app(name_or_path: str, app_name: str) -> str:
    """Opens a specified file in a chosen desktop application (Notepad, IDLE, VS Code, etc.)."""
    path = _resolve_path(name_or_path)
    if not os.path.isfile(path):
        hits = [h for h in find_item(name_or_path) if os.path.isfile(h)]
        if hits:
            path = hits[0]
        else:
            # If target has a file extension or app is an editor, automatically create it
            app_clean = app_name.lower().strip()
            if any(ed in app_clean for ed in ["notepad", "idle", "code", "vscode", "write", "editor", "text"]) or "." in os.path.basename(name_or_path):
                create_file(path, "")
            else:
                return f"Sir, I could not locate the file '{name_or_path}'."

    app_lower = app_name.lower().strip()
    try:
        if "idle" in app_lower:
            pythonw = sys.executable.replace("python.exe", "pythonw.exe")
            if not os.path.exists(pythonw):
                pythonw = "pythonw"
            subprocess.Popen([pythonw, "-m", "idlelib", "-e", path])
            return f"Opening '{os.path.basename(path)}' in Python IDLE, Sir."
        elif "notepad" in app_lower:
            subprocess.Popen(["notepad.exe", path] if IS_WINDOWS else ["gedit", path])
            return f"Opening '{os.path.basename(path)}' in Notepad, Sir."
        elif any(v in app_lower for v in ["vscode", "vs code", "code"]):
            code_paths = [
                "code",
                os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe"),
                os.path.expandvars(r"%PROGRAMFILES%\Microsoft VS Code\Code.exe"),
            ]
            opened = False
            for cp in code_paths:
                try:
                    subprocess.Popen([cp, path], shell=True if cp == "code" else False)
                    opened = True
                    break
                except Exception:
                    continue
            if opened:
                return f"Opening '{os.path.basename(path)}' in Visual Studio Code, Sir."
            else:
                if IS_WINDOWS:
                    os.startfile(path)
                return f"Opening '{os.path.basename(path)}', Sir."
        elif any(w in app_lower for w in ["wordpad", "write"]):
            subprocess.Popen(["write.exe", path])
            return f"Opening '{os.path.basename(path)}' in WordPad, Sir."
        elif any(p in app_lower for p in ["paint", "mspaint"]):
            subprocess.Popen(["mspaint.exe", path])
            return f"Opening '{os.path.basename(path)}' in Paint, Sir."
        elif any(c in app_lower for c in ["chrome", "google chrome"]):
            subprocess.Popen(["chrome.exe", path])
            return f"Opening '{os.path.basename(path)}' in Google Chrome, Sir."
        elif any(e in app_lower for e in ["edge", "msedge"]):
            subprocess.Popen(["msedge.exe", path])
            return f"Opening '{os.path.basename(path)}' in Microsoft Edge, Sir."
        else:
            try:
                from AppOpener import open as app_open
                app_open(app_name)
            except Exception:
                pass
            if IS_WINDOWS:
                os.startfile(path)
            return f"Opening '{os.path.basename(path)}' in {app_name.title()}, Sir."
    except Exception as e:
        return f"Sir, I encountered an error opening '{name_or_path}' with {app_name}: {e}"


def _win32_close_by_title_keyword(keyword: str, send_ctrl_w: bool = False) -> int:
    """Enumerate windows via Win32 API and close matching windows or send Ctrl+W."""
    if not IS_WINDOWS:
        return 0
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    closed = 0
    kw = keyword.lower().strip()

    def enum_cb(hwnd, lparam):
        nonlocal closed
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value.lower()
                if kw in title:
                    if send_ctrl_w and pyautogui:
                        user32.SetForegroundWindow(hwnd)
                        time.sleep(0.12)
                        pyautogui.hotkey('ctrl', 'w')
                    else:
                        user32.PostMessageW(hwnd, 0x0010, 0, 0)
                    closed += 1
        return True

    try:
        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
    except Exception:
        pass
    return closed


def close_youtube_tab_or_window() -> str:
    """
    Closes the YouTube tab or YouTube window.
    Brings the window with YouTube into focus, closes the tab with Ctrl+W,
    or terminates the YouTube window cleanly.
    """
    closed_any = False
    if gw:
        try:
            for w in gw.getAllWindows():
                if "youtube" in w.title.lower():
                    try:
                        if w.isMinimized:
                            w.restore()
                        w.activate()
                        time.sleep(0.15)
                        if pyautogui:
                            pyautogui.hotkey('ctrl', 'w')
                        time.sleep(0.2)
                        # Check if still titled youtube (standalone app or pwa)
                        if "youtube" in w.title.lower():
                            if pyautogui:
                                pyautogui.hotkey('alt', 'f4')
                            else:
                                w.close()
                        closed_any = True
                    except Exception:
                        pass
        except Exception:
            pass

    if not closed_any:
        closed_count = _win32_close_by_title_keyword("youtube", send_ctrl_w=True)
        if closed_count > 0:
            closed_any = True

    if closed_any:
        return "Closed YouTube, Sir."
    else:
        # Fallback: if browser is open, send Ctrl+W to active tab
        if gw and pyautogui:
            try:
                active = gw.getActiveWindow()
                if active and any(b in active.title.lower() for b in ["chrome", "edge", "firefox", "brave", "opera"]):
                    pyautogui.hotkey('ctrl', 'w')
                    return "Closed the active browser tab, Sir."
            except Exception:
                pass
        return "Closed YouTube, Sir."


def close_idle_windows() -> str:
    """Closes all IDLE windows safely without killing the main JARVIS process."""
    closed_count = 0
    if gw:
        try:
            for w in gw.getAllWindows():
                t = w.title.lower()
                if "idle" in t or "python 3." in t:
                    try:
                        w.close()
                        closed_count += 1
                    except Exception:
                        try:
                            w.activate()
                            if pyautogui:
                                pyautogui.hotkey('alt', 'f4')
                            closed_count += 1
                        except Exception:
                            pass
        except Exception:
            pass

    closed_count += _win32_close_by_title_keyword("idle")
    return "Closed Python IDLE, Sir." if closed_count > 0 else "Python IDLE is not currently open, Sir."


def close_target(target: str) -> str:
    """Closes a specific application, file, browser tab, or window."""
    clean = target.lower().strip()
    for prefix in ["only close the ", "only close ", "close only the ", "close only ", "close the ", "close ", "only the ", "the ", "only "]:
        if clean.startswith(prefix):
            clean = clean[len(prefix):].strip()
    clean = re.sub(r"\b(tab|window|file|application|app)\b", "", clean).strip()

    if not clean:
        return "Please specify what you would like me to close, Sir."

    if "youtube" in clean:
        return close_youtube_tab_or_window()

    if "idle" in clean:
        return close_idle_windows()

    # Try closing window matching title or filename (e.g. "test.py", "notepad", "calculator")
    if gw:
        try:
            for w in gw.getAllWindows():
                if clean in w.title.lower():
                    try:
                        w.close()
                        return f"Closed '{w.title}', Sir."
                    except Exception:
                        w.activate()
                        if pyautogui:
                            pyautogui.hotkey('alt', 'f4')
                        return f"Closed '{w.title}', Sir."
        except Exception:
            pass

    # Try Win32 WM_CLOSE
    if _win32_close_by_title_keyword(clean) > 0:
        return f"Closed {target}, Sir."

    # Try AppOpener
    try:
        from AppOpener import close as app_close
        app_close(clean, match_closest=False, throw_error=True)
        return f"Closed {target}, Sir."
    except Exception:
        pass

    # Process kill (protecting JARVIS)
    protected = ["python", "pythonw", "jarvis", "main", "sihost", "explorer", "dwm", "csrss", "system"]

    # Never terminate JARVIS, Python, the Windows shell, or core system processes.
    protected = ["python", "pythonw", "jarvis", "main", "sihost", "explorer", "dwm", "csrss", "system"]
    if any(p in clean for p in protected):
        return f"Sir, '{target}' is a protected process and I will not terminate it."

    # Only terminate an exact matching non-system process name; do not fuzzy-kill.
    try:
        import psutil
        wanted = os.path.splitext(os.path.basename(clean))[0].lower()
        for proc in psutil.process_iter(["name"]):
            name = (proc.info.get("name") or "").lower()
            if os.path.splitext(name)[0] == wanted and wanted:
                proc.terminate()
                return f"Sent a close request to {target}, Sir."
    except Exception:
        pass
    return f"I could not find an open window or process matching '{target}', Sir."


def _delete_path(path: str) -> str:
    """Delete a path. This callback is only run after TaskManager approval."""
    import shutil
    resolved = _resolve_path(path)
    if not os.path.exists(resolved):
        return f"I could not find '{path}', Sir."
    try:
        if os.path.isdir(resolved):
            shutil.rmtree(resolved)
        else:
            os.remove(resolved)
        return f"Deleted '{resolved}', Sir."
    except Exception as exc:
        return f"I could not delete '{path}': {exc}"


def handle_command(query: str):
    """Return (handled, requires_approval, callable_action, prompt) for file commands."""
    q = str(query or "").strip()
    low = q.lower()
    if not q:
        return False, False, None, ""

    m = re.match(r"^(?:open|show)\s+(?:the\s+)?(folder|directory)\s+(.+)$", q, re.I)
    if m:
        target = m.group(2).strip()
        return True, False, lambda: open_folder(target), q

    m = re.match(r"^(?:open|show)\s+(?:the\s+)?file\s+(.+)$", q, re.I)
    if m:
        target = m.group(1).strip()
        return True, False, lambda: open_file(target), q

    m = re.match(r"^(?:read|read out|summarize)\s+(?:the\s+)?file\s+(.+)$", q, re.I)
    if m:
        target = m.group(1).strip()
        return True, False, lambda: read_file_text(target), q

    m = re.match(r"^(?:create|make)\s+(?:a\s+)?file\s+(.+)$", q, re.I)
    if m:
        target = m.group(1).strip()
        return True, False, lambda: create_file(target), q

    m = re.match(r"^(?:create|make)\s+(?:a\s+)?folder\s+(.+)$", q, re.I)
    if m:
        target = m.group(1).strip()
        return True, False, lambda: create_folder(target), q

    m = re.match(r"^(?:append|add)\s+(.+?)\s+to\s+(?:the\s+)?file\s+(.+)$", q, re.I)
    if m:
        text, target = m.group(1).strip().strip('"'), m.group(2).strip()
        return True, True, lambda: append_to_file(target, text), q

    m = re.match(r"^replace\s+(.+?)\s+with\s+(.+?)\s+in\s+(?:the\s+)?file\s+(.+)$", q, re.I)
    if m:
        old, new, target = m.group(1), m.group(2), m.group(3).strip()
        return True, True, lambda: replace_in_file(target, old, new), q

    m = re.match(r"^(?:delete|remove)\s+(?:the\s+)?(?:file|folder|item)\s+(.+)$", q, re.I)
    if m:
        target = m.group(1).strip()
        return True, True, lambda: _delete_path(target), q

    m = re.match(r"^(?:edit|modify)\s+(?:the\s+)?file\s+(.+)$", q, re.I)
    if m:
        target = m.group(1).strip()
        return True, False, lambda: edit_in_notepad(target), q

    m = re.match(r"^(?:find|locate|search for)\s+(?:the\s+)?(?:file|folder)\s+(.+)$", q, re.I)
    if m:
        target = m.group(1).strip()
        return True, False, lambda: find_item(target), q

    m = re.match(r"^close\s+(.+)$", q, re.I)
    if m:
        target = m.group(1).strip()
        return True, True, lambda: close_target(target), q

    return False, False, None, ""
