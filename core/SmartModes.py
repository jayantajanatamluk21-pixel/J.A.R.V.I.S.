"""
core/SmartModes.py — J.A.R.V.I.S Multi-App Smart Scenario Presets
Activates Coding Mode, Gaming Mode, and Focus/Study Mode (with Pomodoro timer).
"""
import os
import sys
import time
import threading
import subprocess
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

_active_mode = {"name": None}
_pomodoro_thread = None
_pomodoro_stop = threading.Event()


# ─────────────────── Utility helpers ───────────────────

def _run(cmd: list, **kwargs):
    """Non-blocking subprocess launch."""
    try:
        subprocess.Popen(cmd, shell=False, **kwargs)
    except FileNotFoundError:
        pass  # App not installed — skip silently


def _set_volume(level: int):
    """Set system volume 0–100 via PowerShell."""
    try:
        ps = (
            f"$wsh = New-Object -ComObject WScript.Shell; "
            f"$vol = {level}; "
            f"for ($i=0; $i -lt 50; $i++) {{ $wsh.SendKeys([char]174) }}; "  # mute all
            f"$steps = [int]($vol / 2); "
            f"for ($i=0; $i -lt $steps; $i++) {{ $wsh.SendKeys([char]175) }}"
        )
        subprocess.run(["powershell", "-Command", ps], capture_output=True, timeout=5)
    except Exception:
        pass


def _kill_process(name: str):
    """Kill a process by name."""
    try:
        subprocess.run(["taskkill", "/F", "/IM", name], capture_output=True)
    except Exception:
        pass


def _apply_power_plan(plan_guid: str):
    """Apply a Windows power plan by GUID."""
    try:
        subprocess.run(["powercfg", "/setactive", plan_guid], capture_output=True)
    except Exception:
        pass


def _send_notification(title: str, message: str):
    """Windows toast notification via PowerShell."""
    try:
        ps = (
            f"[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] | Out-Null; "
            f"$template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent("
            f"[Windows.UI.Notifications.ToastTemplateType]::ToastText02); "
            f"$template.GetElementsByTagName('text')[0].AppendChild($template.CreateTextNode('{title}')); "
            f"$template.GetElementsByTagName('text')[1].AppendChild($template.CreateTextNode('{message}')); "
            f"$toast = [Windows.UI.Notifications.ToastNotification]::new($template); "
            f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('JARVIS').Show($toast);"
        )
        subprocess.Popen(["powershell", "-Command", ps], capture_output=True)
    except Exception:
        pass


# ─────────────────── Mode Activators ───────────────────

def activate_coding_mode() -> str:
    """
    Coding Mode:
    - Open VS Code + Windows Terminal
    - Set volume to 25%
    - Apply Balanced power plan
    - Kill heavy background apps (Steam, Discord, Chrome)
    """
    global _active_mode
    _active_mode["name"] = "coding"

    # Open VS Code (try both common install paths)
    vscode_paths = [
        r"C:\Users\TAMLUK\AppData\Local\Programs\Microsoft VS Code\Code.exe",
        r"C:\Program Files\Microsoft VS Code\Code.exe",
        "code"
    ]
    opened_vscode = False
    for p in vscode_paths:
        try:
            subprocess.Popen([p], shell=(p == "code"))
            opened_vscode = True
            break
        except Exception:
            continue

    # Open Windows Terminal
    try:
        subprocess.Popen(["wt.exe"])
    except Exception:
        try:
            subprocess.Popen(["cmd.exe"])
        except Exception:
            pass

    # Volume down to 25%
    _set_volume(25)

    # Apply Balanced power plan
    _apply_power_plan("381b4222-f694-41f0-9685-ff5bb260df2e")

    apps_opened = []
    if opened_vscode:
        apps_opened.append("VS Code")
    apps_opened.append("Terminal")

    return (
        f"Coding Mode activated, Sir. {', '.join(apps_opened)} launched. "
        f"Volume set to 25%. System tuned for development."
    )


def activate_gaming_mode() -> str:
    """
    Gaming Mode:
    - Apply Ultimate Performance power plan
    - Kill browser + background apps
    - Set volume to 70%
    - Launch Steam and/or Discord if installed
    """
    global _active_mode
    _active_mode["name"] = "gaming"

    # Kill CPU-heavy background apps
    kill_list = ["chrome.exe", "msedge.exe", "firefox.exe", "OneDrive.exe", "SearchIndexer.exe"]
    for app in kill_list:
        _kill_process(app)

    # Apply Ultimate Performance power plan (enable first if not present)
    try:
        subprocess.run(
            ["powercfg", "-duplicatescheme", "e9a42b02-d5df-448d-aa00-03f14749eb61"],
            capture_output=True
        )
        # Get the GUID of Ultimate Performance
        result = subprocess.run(["powercfg", "/list"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        for line in result.stdout.splitlines():
            if "Ultimate Performance" in line or "e9a42b02" in line:
                parts = line.split()
                for part in parts:
                    if len(part) == 36 and part.count("-") == 4:
                        _apply_power_plan(part)
                        break
    except Exception:
        # Fallback to High Performance
        _apply_power_plan("8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c")

    # Volume up to 70%
    _set_volume(70)

    # Try launch Steam
    steam_paths = [
        r"C:\Program Files (x86)\Steam\steam.exe",
        r"C:\Program Files\Steam\steam.exe"
    ]
    launched = []
    for p in steam_paths:
        if os.path.exists(p):
            subprocess.Popen([p])
            launched.append("Steam")
            break

    # Try launch Discord
    discord_path = os.path.join(
        os.environ.get("LOCALAPPDATA", ""), "Discord", "Update.exe"
    )
    if os.path.exists(discord_path):
        subprocess.Popen([discord_path, "--processStart", "Discord.exe"])
        launched.append("Discord")

    launched_str = (", ".join(launched) + " launched. ") if launched else ""
    return (
        f"Gaming Mode activated, Sir. {launched_str}"
        f"Background apps cleared, Ultimate Performance power plan applied. "
        f"Volume set to 70%. Let the games begin!"
    )


def activate_focus_mode(duration_minutes: int = 25) -> str:
    """
    Focus/Study Mode (Pomodoro):
    - Set volume to 15%
    - Apply Balanced power plan
    - Start a Pomodoro countdown timer (default 25 min)
    - Notify at interval breaks (5 min warning) and when done
    - Try opening Notion if installed
    """
    global _active_mode, _pomodoro_thread, _pomodoro_stop
    _active_mode["name"] = "focus"

    # Volume to 15%
    _set_volume(15)
    _apply_power_plan("381b4222-f694-41f0-9685-ff5bb260df2e")

    # Try opening Notion
    notion_paths = [
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Notion", "Notion.exe"),
        r"C:\Users\TAMLUK\AppData\Local\Programs\Notion\Notion.exe"
    ]
    for p in notion_paths:
        if os.path.exists(p):
            subprocess.Popen([p])
            break

    # Start Pomodoro thread
    _pomodoro_stop.clear()

    def _pomodoro(minutes: int, stop_event: threading.Event):
        total_seconds = minutes * 60
        warn_at = max(0, total_seconds - 300)  # 5-min warning
        warned = False
        start = time.time()
        while not stop_event.is_set():
            elapsed = time.time() - start
            remaining = total_seconds - elapsed
            if remaining <= 0:
                _send_notification("JARVIS — Focus Session Complete",
                                   f"{minutes}-minute session done. Take a 5-minute break, Sir!")
                try:
                    from core.TextToSpeech import TextToSpeech
                    TextToSpeech(f"Focus session complete, Sir. {minutes} minutes elapsed. Time for a short break.")
                except Exception:
                    pass
                break
            if not warned and elapsed >= warn_at:
                _send_notification("JARVIS — Focus Mode", "5 minutes remaining in your session, Sir.")
                warned = True
            time.sleep(5)

    _pomodoro_thread = threading.Thread(
        target=_pomodoro, args=(duration_minutes, _pomodoro_stop), daemon=True
    )
    _pomodoro_thread.start()

    return (
        f"Focus Mode activated, Sir. Pomodoro timer set for {duration_minutes} minutes. "
        f"Volume at 15%. Notifications will fire at the 5-minute mark and session end. Stay sharp!"
    )


def stop_current_mode() -> str:
    """Stop any active mode and reset to balanced."""
    global _active_mode
    if _pomodoro_stop:
        _pomodoro_stop.set()
    _apply_power_plan("381b4222-f694-41f0-9685-ff5bb260df2e")
    old_mode = _active_mode.get("name") or "none"
    _active_mode["name"] = None
    return f"{old_mode.title()} Mode deactivated, Sir. System returned to balanced settings."


def get_active_mode() -> str:
    return _active_mode.get("name") or "none"


def handle_smart_mode_query(query: str) -> str:
    """Main dispatcher called from Main.py for smart_mode intents."""
    q = query.lower()

    # Extract optional duration
    duration = 25
    import re
    m = re.search(r"(\d+)\s*(min|minute)", q)
    if m:
        duration = int(m.group(1))

    if any(w in q for w in ["coding mode", "developer mode", "code mode", "dev mode"]):
        return activate_coding_mode()
    elif any(w in q for w in ["gaming mode", "game mode"]):
        return activate_gaming_mode()
    elif any(w in q for w in ["focus mode", "study mode", "pomodoro", "concentration mode"]):
        return activate_focus_mode(duration)
    elif any(w in q for w in ["stop mode", "deactivate mode", "exit mode", "normal mode", "default mode"]):
        return stop_current_mode()
    else:
        return (
            "Available modes, Sir: 'Coding Mode', 'Gaming Mode', 'Focus Mode [X minutes]'. "
            "Which would you like to activate?"
        )
