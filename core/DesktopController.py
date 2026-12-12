import os
import sys
import time
import ctypes
import subprocess
import webbrowser
import psutil
import pyautogui
import pygetwindow as gw
from dotenv import dotenv_values, load_dotenv

load_dotenv()
env_vars = dotenv_values(".env")

Username = env_vars.get("Username") or "Ambarish"
AssistantName = env_vars.get("AssistantName") or "JARVIS"

# Configure pyautogui safety
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.1

class DesktopController:
    """
    Unified Desktop Controller giving JARVIS complete operational control
    over the Windows desktop environment.
    """
    def __init__(self):
        self.username = Username
        self.assistant_name = AssistantName

    # -----------------------------------------------------------------------
    # 1. WINDOW & APPLICATION MANAGEMENT
    # -----------------------------------------------------------------------
    def ListOpenWindows(self) -> list:
        """Returns names of all visible, non-empty desktop windows."""
        try:
            windows = gw.getAllTitles()
            visible = [w.strip() for w in windows if w.strip()]
            return visible
        except Exception as e:
            print(f"[Desktop] Window list error: {e}")
            return []

    def FocusWindow(self, window_title: str) -> str:
        """Brings the requested application window to the foreground."""
        title_clean = window_title.lower().strip()
        try:
            for w in gw.getAllWindows():
                if title_clean in w.title.lower():
                    if w.isMinimized:
                        w.restore()
                    w.activate()
                    return f"Focused '{w.title}', Sir."
            return f"Window matching '{window_title}' was not found open, Sir."
        except Exception as e:
            return f"Could not focus window: {e}"

    def MinimizeAllWindows(self) -> str:
        """Minimizes all windows to reveal the desktop (Win + D)."""
        pyautogui.hotkey('win', 'd')
        return "Minimized all desktop windows, Sir."

    def CloseActiveWindow(self) -> str:
        """Closes the current foreground window (Alt + F4)."""
        pyautogui.hotkey('alt', 'f4')
        return "Closed the active window, Sir."

    def CloseTab(self) -> str:
        """Closes the active browser or editor tab (Ctrl + W)."""
        pyautogui.hotkey('ctrl', 'w')
        return "Closed the active tab, Sir."

    def NewTab(self) -> str:
        """Opens a new browser tab (Ctrl + T)."""
        pyautogui.hotkey('ctrl', 't')
        return "Opened a new tab, Sir."

    def NextTab(self) -> str:
        """Switches to the next browser tab (Ctrl + Tab)."""
        pyautogui.hotkey('ctrl', 'tab')
        return "Switched to the next tab, Sir."

    def PrevTab(self) -> str:
        """Switches to the previous browser tab (Ctrl + Shift + Tab)."""
        pyautogui.hotkey('ctrl', 'shift', 'tab')
        return "Switched to the previous tab, Sir."

    def MaximizeWindow(self) -> str:
        """Maximizes the active window (Win + Up)."""
        pyautogui.hotkey('win', 'up')
        return "Maximized the active window, Sir."

    def RestoreWindow(self) -> str:
        """Restores or minimizes the active window (Win + Down)."""
        pyautogui.hotkey('win', 'down')
        return "Restored the active window, Sir."

    def SnapWindow(self, direction: str = "left") -> str:
        """Snaps the active window to the left or right half of the screen."""
        d = direction.lower().strip()
        pyautogui.hotkey('win', d)
        return f"Snapped window to {d}, Sir."

    def EmptyRecycleBin(self) -> str:
        """Empties the Windows Recycle Bin silently."""
        try:
            ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 7)
            return "Emptied the Recycle Bin, Sir."
        except Exception as e:
            try:
                subprocess.run(["powershell", "-Command", "Clear-RecycleBin -Force -ErrorAction SilentlyContinue"], capture_output=True)
                return "Emptied the Recycle Bin, Sir."
            except Exception:
                return f"Could not empty Recycle Bin: {e}"

    def CloseYouTube(self) -> str:
        """Closes YouTube tabs or dedicated YouTube windows."""
        from core.FileFolderOps import close_youtube_tab_or_window
        return close_youtube_tab_or_window()

    def OpenInApp(self, filepath: str, app_name: str) -> str:
        """Opens any file in a designated desktop application."""
        from core.FileFolderOps import open_file_in_app
        return open_file_in_app(filepath, app_name)

    def CloseTarget(self, target: str) -> str:
        """Closes any specified file, tab, or application."""
        from core.FileFolderOps import close_target
        return close_target(target)

    # -----------------------------------------------------------------------
    # 2. MOUSE & KEYBOARD CONTROL
    # -----------------------------------------------------------------------
    def TypeText(self, text: str, mode: str = "human", press_enter: bool = False) -> str:
        """Types text into whichever field or document is currently focused ('human', 'robot', or 'instant')."""
        from core.ComputerUseAgent import type_text
        return type_text(text, press_enter=press_enter, mode=mode)

    def MoveMouse(self, x: int, y: int) -> str:
        from core.ComputerUseAgent import move_mouse
        return move_mouse(x, y)

    def ClickAt(self, x: int, y: int, button: str = "left", clicks: int = 1) -> str:
        from core.ComputerUseAgent import click_coordinate
        return click_coordinate(x, y, button=button, clicks=clicks)

    def DragMouse(self, x1: int, y1: int, x2: int, y2: int) -> str:
        from core.ComputerUseAgent import drag_mouse
        return drag_mouse(x1, y1, x2, y2)

    def PressKey(self, key_combination: str) -> str:
        """Presses single key or hotkey combination (e.g. 'enter', 'ctrl+c', 'alt+tab')."""
        keys = [k.strip().lower() for k in key_combination.split('+') if k.strip()]
        if len(keys) == 1:
            pyautogui.press(keys[0])
        elif len(keys) > 1:
            pyautogui.hotkey(*keys)
        return f"Executed key combination '{key_combination}', Sir."

    def Scroll(self, clicks: int = -5) -> str:
        """Scrolls up (positive) or down (negative)."""
        pyautogui.scroll(clicks * 100)
        direction = "up" if clicks > 0 else "down"
        return f"Scrolled {direction}, Sir."

    # -----------------------------------------------------------------------
    # 3. PROCESS & RESOURCE MONITORING
    # -----------------------------------------------------------------------
    def GetSystemHealth(self) -> str:
        """Returns live CPU load, Memory percentage, and Disk usage."""
        try:
            cpu = psutil.cpu_percent(interval=0.3)
            ram = psutil.virtual_memory().percent
            disk = psutil.disk_usage('C:').percent
            return f"Sir, CPU utilization is at {cpu}%, RAM usage is at {ram}%, and Disk C: is at {disk}% capacity."
        except Exception as e:
            return f"Error reading system diagnostics: {e}"

    def KillProcessByName(self, proc_name: str) -> str:
        """Terminates any hung or unwanted background process."""
        clean_name = proc_name.lower().replace(".exe", "").strip()
        killed = 0
        try:
            for p in psutil.process_iter(['name', 'pid']):
                if clean_name in p.info['name'].lower():
                    p.kill()
                    killed += 1
            if killed > 0:
                return f"Terminated {killed} process instances of '{clean_name}', Sir."
            return f"No running process matching '{clean_name}' was found, Sir."
        except Exception as e:
            return f"Error terminating process: {e}"

    # -----------------------------------------------------------------------
    # 4. SYSTEM HARDWARE & POWER COMMANDS
    # -----------------------------------------------------------------------
    def LockDesktop(self) -> str:
        """Immediately locks the Windows workstation."""
        try:
            ctypes.windll.user32.LockWorkStation()
            return "Workstation locked securely, Sir."
        except Exception as e:
            return f"Could not lock desktop: {e}"

    def OpenTaskManager(self) -> str:
        """Opens Windows Task Manager."""
        subprocess.Popen("taskmgr.exe")
        return "Opened Task Manager, Sir."

    def OpenSettings(self) -> str:
        """Opens Windows Settings."""
        os.system("start ms-settings:")
        return "Opened Windows Settings, Sir."

    def OpenTerminal(self) -> str:
        """Opens Windows Terminal / PowerShell."""
        subprocess.Popen("powershell.exe")
        return "Opened PowerShell Terminal, Sir."

    def OpenFileExplorer(self, path: str = None) -> str:
        """Opens File Explorer at target directory or This PC."""
        target = path if path and os.path.exists(path) else ""
        if target:
            os.startfile(target)
        else:
            subprocess.Popen("explorer.exe")
        return f"Opened File Explorer{' at ' + path if path else ''}, Sir."

    # -----------------------------------------------------------------------
    # 5. DISPATCHER & COMMAND PARSER
    # -----------------------------------------------------------------------
    def ExecuteDesktopCommand(self, command: str) -> str:
        """Parses and executes raw desktop control instructions."""
        cmd = command.lower().strip()

        # YouTube and browser tab control
        if "youtube" in cmd and any(w in cmd for w in ["close", "kill", "terminate", "exit"]):
            return self.CloseYouTube()
        if any(w in cmd for w in ["close tab", "close the tab", "close current tab"]):
            return self.CloseTab()
        if any(w in cmd for w in ["new tab", "open new tab"]):
            return self.NewTab()
        if any(w in cmd for w in ["next tab", "switch tab", "switch to next tab"]):
            return self.NextTab()
        if any(w in cmd for w in ["previous tab", "prev tab"]):
            return self.PrevTab()

        # Window controls
        if any(w in cmd for w in ["list windows", "list open windows", "open windows"]):
            wins = self.ListOpenWindows()
            return ("Open windows: " + ", ".join(wins[:12]) + ", Sir.") if wins else "No visible windows found, Sir."
        if any(w in cmd for w in ["maximize", "maximize window", "maximize active"]):
            return self.MaximizeWindow()
        if any(w in cmd for w in ["minimize window", "minimize active"]):
            return self.RestoreWindow()
        if any(w in cmd for w in ["restore window", "unmaximize", "restore active"]):
            return self.RestoreWindow()
        if any(w in cmd for w in ["snap left", "tile left"]):
            return self.SnapWindow("left")
        if any(w in cmd for w in ["snap right", "tile right"]):
            return self.SnapWindow("right")
        if any(w in cmd for w in ["empty recycle bin", "clean recycle bin", "clear recycle bin"]):
            return self.EmptyRecycleBin()

        if any(w in cmd for w in ["lock desktop", "lock screen", "lock computer", "lock pc"]):
            return self.LockDesktop()
        if any(w in cmd for w in ["minimize all", "show desktop"]):
            return self.MinimizeAllWindows()
        if any(w in cmd for w in ["close window", "close current window", "close active"]):
            return self.CloseActiveWindow()
        if any(w in cmd for w in ["task manager", "open task manager"]):
            return self.OpenTaskManager()
        if any(w in cmd for w in ["settings", "open settings"]):
            return self.OpenSettings()
        if any(w in cmd for w in ["terminal", "powershell", "open terminal"]):
            return self.OpenTerminal()
        if any(w in cmd for w in ["file explorer", "open explorer", "open files"]):
            return self.OpenFileExplorer()
        if any(w in cmd for w in ["system health", "cpu", "ram", "memory usage", "disk usage", "diagnostics"]):
            return self.GetSystemHealth()
        if any(w in cmd for w in ["scroll down", "scroll up"]):
            clicks = 5 if "up" in cmd else -5
            return self.Scroll(clicks)
        if cmd.startswith("type ") or cmd.startswith("human type ") or cmd.startswith("robot type "):
            from core.ComputerUseAgent import handle_computer_use_query
            handled, res = handle_computer_use_query(command)
            if handled:
                return res
            text_to_type = command[5:].strip()
            return self.TypeText(text_to_type)
        if cmd.startswith("focus ") or cmd.startswith("switch to "):
            target = cmd.replace("focus", "").replace("switch to", "").strip()
            return self.FocusWindow(target)
        if cmd.startswith("close "):
            target = cmd.replace("close", "", 1).strip()
            return self.CloseTarget(target)
        if cmd.startswith("kill ") or cmd.startswith("terminate "):
            proc = cmd.replace("kill", "").replace("terminate", "").strip()
            return self.KillProcessByName(proc)

        # Fall back to ComputerUseAgent for mouse/key/clipboard/browser-shortcut commands
        from core.ComputerUseAgent import handle_computer_use_query
        handled, res = handle_computer_use_query(command)
        if handled:
            return res

        return f"Desktop command '{command}' could not be matched, Sir."

_desktop_singleton = DesktopController()

def GetDesktopController() -> DesktopController:
    return _desktop_singleton