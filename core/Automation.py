import subprocess
import os
import re
import json
import time
import difflib
import importlib.util
import webbrowser
import platform
import asyncio
from dotenv import dotenv_values, load_dotenv

load_dotenv()
env_vars = dotenv_values(".env")

Username = env_vars.get("Username") or env_vars.get("USER_NAME") or "User"
AssistantName = env_vars.get("AssistantName") or env_vars.get("ASSISTANT_NAME") or "Jarvis"
GroqAPIKey = env_vars.get("GroqAPIKey") or env_vars.get("GrogAPIKey") or os.getenv("GROQ_API_KEY")

def _set_windows_volume_exact(pct: int) -> bool:
    """Set Windows master volume to an exact 0-100 percentage via Core Audio COM."""
    try:
        import ctypes
        import comtypes
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL, GUID, IUnknown, COMMETHOD, HRESULT

        class IAudioEndpointVolume(IUnknown):
            _iid_ = GUID("{5CDF2C82-841E-4546-9722-0CF74078229A}")
            _methods_ = [
                COMMETHOD([], HRESULT, "RegisterControlChangeNotify", (["in"], ctypes.c_void_p, "pNotify")),
                COMMETHOD([], HRESULT, "UnregisterControlChangeNotify", (["in"], ctypes.c_void_p, "pNotify")),
                COMMETHOD([], HRESULT, "GetChannelCount", (["out"], POINTER(ctypes.c_uint), "pnChannelCount")),
                COMMETHOD([], HRESULT, "SetMasterVolumeLevel", (["in"], ctypes.c_float, "fLevelDB"), (["in"], ctypes.c_void_p, "pguidEventContext")),
                COMMETHOD([], HRESULT, "SetMasterVolumeLevelScalar", (["in"], ctypes.c_float, "fLevel"), (["in"], ctypes.c_void_p, "pguidEventContext")),
                COMMETHOD([], HRESULT, "GetMasterVolumeLevel", (["out"], POINTER(ctypes.c_float), "pfLevelDB")),
                COMMETHOD([], HRESULT, "GetMasterVolumeLevelScalar", (["out"], POINTER(ctypes.c_float), "pfLevel")),
            ]

        class IMMDevice(IUnknown):
            _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
            _methods_ = [
                COMMETHOD([], HRESULT, "Activate", (["in"], POINTER(GUID), "iid"), (["in"], ctypes.c_uint, "dwClsCtx"), (["in"], ctypes.c_void_p, "pActivationParams"), (["out"], POINTER(ctypes.c_void_p), "ppInterface")),
            ]

        class IMMDeviceEnumerator(IUnknown):
            _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
            _methods_ = [
                COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], ctypes.c_int, "dataFlow"), (["in"], ctypes.c_uint, "dwStateMask"), (["out"], POINTER(ctypes.c_void_p), "ppDevices")),
                COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], ctypes.c_int, "dataFlow"), (["in"], ctypes.c_int, "role"), (["out"], POINTER(POINTER(IMMDevice)), "ppEndpoint")),
            ]

        comtypes.CoInitialize()
        enumerator = comtypes.CoCreateInstance(GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), IMMDeviceEnumerator, CLSCTX_ALL)
        dev = enumerator.GetDefaultAudioEndpoint(0, 1)
        iface = dev.Activate(ctypes.byref(IAudioEndpointVolume._iid_), CLSCTX_ALL, None)
        vol = cast(iface, POINTER(IAudioEndpointVolume))
        vol.SetMasterVolumeLevelScalar(max(0.0, min(1.0, pct / 100.0)), None)
        return True
    except Exception:
        return False


class Automation:
    # Cache of every app Windows itself knows about (desktop software AND
    # built-in apps), rebuilt at most every _APP_INDEX_TTL seconds so repeated
    # "open X" commands don't re-scan the whole PC every time.
    _app_index_cache = {"apps": None, "ts": 0.0}
    _APP_INDEX_TTL = 600  # seconds

    def __init__(self):
        self.os_type = platform.system()
        self.username = Username
        self.assistant_name = AssistantName

    def GoogleSearch(self, topic: str):
        topic = str(topic).strip()
        try:
            from pywhatkit import search
            search(topic)
        except Exception:
            webbrowser.open(f"https://www.google.com/search?q={topic}")
        print(f"[Automation] Google search executed for: {topic}")
        return True

    def YoutubeSearch(self, topic: str):
        topic = str(topic).strip()
        url = f"https://www.youtube.com/results?search_query={topic}"
        webbrowser.open(url)
        print(f"[Automation] YouTube search executed for: {topic}")
        return True

    def PlayYoutube(self, query: str):
        query = str(query).strip()
        try:
            from pywhatkit import playonyt
            playonyt(query)
        except Exception:
            webbrowser.open(f"https://www.youtube.com/results?search_query={query}")
        print(f"[Automation] Playing on YouTube: {query}")
        return True

    def _get_installed_apps(self):
        """
        Actually ask Windows what is installed/launchable, instead of relying
        on a fixed list: combines (1) Get-StartApps, the same source the
        Start Menu / Windows Search uses -- covers every installed desktop
        program AND built-in apps (Word, Excel, Calculator, Clock, Camera,
        Settings, etc.) under whatever name Windows itself gives them, and
        (2) the registry's Uninstall list, which catches installed software
        that isn't necessarily pinned anywhere in the Start Menu. Cached in
        memory for _APP_INDEX_TTL seconds so this isn't re-run on every
        single command.
        """
        now = time.time()
        cached = Automation._app_index_cache
        if cached["apps"] is not None and (now - cached["ts"]) < Automation._APP_INDEX_TTL:
            return cached["apps"]

        apps = []

        # Source 1: Get-StartApps -- Name + AppID for every Start Menu entry
        # (traditional win32 programs and modern/UWP apps alike).
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                 "Get-StartApps | ConvertTo-Json -Compress"],
                capture_output=True, text=True, timeout=15
            )
            if result.returncode == 0 and result.stdout.strip():
                data = json.loads(result.stdout)
                if isinstance(data, dict):
                    data = [data]
                for entry in data:
                    name, app_id = entry.get("Name"), entry.get("AppID")
                    if name and app_id:
                        apps.append({"name": name, "kind": "start_app", "app_id": app_id})
        except Exception as e:
            print(f"[Automation] Get-StartApps enumeration notice: {e}")

        # Source 2: registry Uninstall keys -- display name + an actual
        # executable/launch command, for software that may not surface via
        # Get-StartApps.
        try:
            import winreg
            uninstall_roots = [
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
            ]
            seen_names = {a["name"].lower() for a in apps}
            for hive, path in uninstall_roots:
                try:
                    key = winreg.OpenKey(hive, path)
                except OSError:
                    continue
                for i in range(winreg.QueryInfoKey(key)[0]):
                    try:
                        sub_name = winreg.EnumKey(key, i)
                        sub = winreg.OpenKey(key, sub_name)
                        display_name = winreg.QueryValueEx(sub, "DisplayName")[0]
                        launch_cmd = None
                        try:
                            launch_cmd = winreg.QueryValueEx(sub, "DisplayIcon")[0].split(",")[0].strip('"')
                        except Exception:
                            pass
                        if display_name and display_name.lower() not in seen_names:
                            apps.append({"name": display_name, "kind": "registry", "launch_cmd": launch_cmd})
                            seen_names.add(display_name.lower())
                    except Exception:
                        continue
        except Exception as e:
            print(f"[Automation] Registry app enumeration notice: {e}")

        Automation._app_index_cache = {"apps": apps, "ts": now}
        return apps

    def _resolve_installed_app(self, query: str):
        """Find the best-matching real, installed application for `query`
        by reasoning over the actual app index (exact name, then substring,
        then fuzzy match) rather than a fixed if/elif list."""
        apps = self._get_installed_apps()
        if not apps:
            return None
        q = query.lower().strip()

        for a in apps:
            if a["name"].lower() == q:
                return a

        contains = [
            a for a in apps
            if q in a["name"].lower()
            or (len(a["name"].strip()) >= 4 and re.search(rf"\b{re.escape(a['name'].lower())}\b", q))
        ]
        if contains:
            contains.sort(key=lambda a: len(a["name"]))
            return contains[0]

        names = {a["name"].lower(): a for a in apps}
        close = difflib.get_close_matches(q, names.keys(), n=1, cutoff=0.80)
        if close:
            return names[close[0]]
        return None

    def _launch_installed_app(self, matched: dict) -> bool:
        try:
            if matched["kind"] == "start_app":
                subprocess.Popen(["explorer.exe", f"shell:appsFolder\\{matched['app_id']}"])
                return True
            elif matched["kind"] == "registry" and matched.get("launch_cmd"):
                launch_cmd = matched["launch_cmd"]
                if os.path.isfile(launch_cmd):
                    subprocess.Popen([launch_cmd])
                else:
                    os.system(f'start "" "{launch_cmd}"')
                return True
        except Exception as e:
            print(f"[Automation] Could not launch '{matched.get('name')}': {e}")
        return False

    def _search_filesystem_for_app(self, query: str):
        """
        Absolute last resort: actually walk the real Program Files /
        AppData\\Local\\Programs folders on disk looking for an .exe whose
        name matches the query. Time-boxed so it can't hang indefinitely.
        """
        if self.os_type != "Windows":
            return None
        q = query.lower().replace(" ", "")
        roots = [
            os.environ.get("ProgramFiles", r"C:\Program Files"),
            os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
            os.path.join(os.environ.get("LocalAppData", ""), "Programs"),
        ]
        deadline = time.time() + 8  # don't scan the whole disk forever
        best = None
        try:
            for root in roots:
                if not root or not os.path.isdir(root):
                    continue
                for cur_root, _dirs, files in os.walk(root):
                    if time.time() > deadline:
                        return best
                    for fname in files:
                        if not fname.lower().endswith(".exe"):
                            continue
                        stem = os.path.splitext(fname)[0].lower().replace(" ", "")
                        if q == stem:
                            return os.path.join(cur_root, fname)
                        if best is None and (q in stem or stem in q):
                            best = os.path.join(cur_root, fname)
        except Exception as e:
            print(f"[Automation] Filesystem app search notice: {e}")
        return best

    def _launch_windows_target(self, value: str) -> bool:
        """
        Launch a Windows target by executable name or URI. Tries a direct
        process start first (works for System32 utilities like notepad.exe,
        calc.exe, which are on PATH); if that fails -- which is normal for
        apps like winword.exe/excel.exe/powerpnt.exe that are NOT on PATH --
        falls back to the "start" shell command, which Windows resolves
        through the "App Paths" registry regardless of PATH, so it finds
        installed Office/Edge/etc binaries by name alone. Also handles
        URI-scheme targets (ms-clock:, ms-settings:, etc.) via "start".
        Returns True if a launch attempt did not raise.
        """
        try:
            if value.endswith(".exe"):
                try:
                    subprocess.Popen(value)
                    return True
                except Exception:
                    os.system(f'start "" {value}')
                    return True
            else:
                os.system(f'start "" {value}')
                return True
        except Exception as e:
            print(f"[Automation] Could not launch '{value}': {e}")
            return False

    def _find_start_menu_shortcut(self, name: str):
        """
        Search the real Windows Start Menu shortcut folders (both the
        machine-wide ProgramData one and the current user's AppData one) for
        a .lnk whose name best matches `name`, and return its full path, or
        None if nothing close enough was found. This is a general-purpose
        fallback for any installed desktop app that isn't hardcoded above.
        """
        if self.os_type != "Windows":
            return None
        try:
            import difflib

            search_dirs = [
                os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"),
                             r"Microsoft\Windows\Start Menu\Programs"),
                os.path.join(os.environ.get("APPDATA", ""),
                             r"Microsoft\Windows\Start Menu\Programs"),
            ]
            candidates = {}
            for base in search_dirs:
                if not base or not os.path.isdir(base):
                    continue
                for root, _dirs, files in os.walk(base):
                    for fname in files:
                        if fname.lower().endswith(".lnk"):
                            stem = os.path.splitext(fname)[0]
                            candidates[stem.lower()] = os.path.join(root, fname)

            if not candidates:
                return None

            if name in candidates:
                return candidates[name]

            # Exact-ish: the asked-for name is fully contained in a shortcut's name
            contains_matches = [k for k in candidates if name in k]
            if contains_matches:
                contains_matches.sort(key=len)
                return candidates[contains_matches[0]]

            close = difflib.get_close_matches(name, candidates.keys(), n=1, cutoff=0.6)
            if close:
                return candidates[close[0]]
        except Exception as e:
            print(f"[Automation] Start Menu shortcut search error: {e}")
        return None

    def _llm_resolve_open_target(self, raw_request: str, common_urls: dict) -> dict | None:
        """Use the LLM to reason about an ambiguous or descriptive open request."""
        try:
            from backend.services.model import generate_sync
        except Exception:
            return None

        installed_names = []
        try:
            for item in self._get_installed_apps()[:80]:
                name = item.get("name")
                if name:
                    installed_names.append(name)
        except Exception:
            pass

        sys_prompt = (
            "You resolve natural-language 'open' requests on a Windows PC into an exact target.\n"
            "Think about what the user actually wants to open and return ONLY valid JSON:\n"
            '{"kind": "app" | "url" | "file" | "unknown", "target": "<exact name, URL, or file>"}\n'
            "Rules:\n"
            "- If the user asks for a website/service (e.g. YouTube, Twitter, Gmail) and no desktop app matches, "
            "return kind='url' with the full https:// URL.\n"
            "- If the user asks for an installed app (even indirectly, e.g. 'an app named YouTube' or 'text editor'), "
            "pick the best matching installed app name or standard Windows command (e.g. notepad, calc).\n"
            "- Never invent file paths."
        )
        user_prompt = (
            f"User request: {raw_request}\n"
            f"Known web shortcuts: {', '.join(sorted(common_urls.keys()))}\n"
            f"Installed apps sample: {', '.join(installed_names[:60]) if installed_names else 'none'}"
        )
        try:
            raw, _, _ = generate_sync(
                [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_prompt}],
                temperature=0.0,
            )
            m = re.search(r"\{.*\}", str(raw), re.S)
            if not m:
                return None
            data = json.loads(m.group(0))
            if isinstance(data, dict) and data.get("kind") in {"app", "url", "file"} and data.get("target"):
                return data
        except Exception as e:
            print(f"[Automation] LLM target resolution notice: {e}")
        return None

    def OpenApp(self, app: str, _allow_llm: bool = True):
        app = str(app).strip().rstrip(".,!?;:")
        app = re.sub(r"\s+(?:for me|please)$", "", app, flags=re.I).strip()
        print(f"[Automation] Opening: {app}")

        # 1. Check if user wants to open a file in a specific application (e.g. "test.py in notepad", "main.py in idle")
        m_in = re.search(r"^['\"]?([a-zA-Z0-9_\-\. ]+?)['\"]?\s+(?:in|with)\s+['\"]?([a-zA-Z0-9_\- ]+)['\"]?$", app, re.I)
        if m_in:
            fname, app_name = m_in.group(1).strip(), m_in.group(2).strip()
            from core.FileFolderOps import open_file_in_app
            return open_file_in_app(fname, app_name)

        # Strip filler words ("the", "a", "an", "my", "an app named ...") so natural
        # speech resolves to the actual app/site name.
        app_lower = re.sub(
            r"^(?:(?:an?|the|my)\s+)?(?:app(?:lication)?|program|software|website|site)\s+(?:named|called)\s+",
            "",
            app.lower().strip(),
        ).strip()
        app_lower = re.sub(r"^(?:the|a|an|my)\s+", "", app_lower).strip()
        if not app_lower:
            app_lower = app.lower()

        # 2. Python IDLE specific handling
        if app_lower in ["idle", "python idle", "idle python"]:
            try:
                import sys
                pythonw = sys.executable.replace("python.exe", "pythonw.exe")
                if not os.path.exists(pythonw):
                    pythonw = "pythonw"
                subprocess.Popen([pythonw, "-m", "idlelib"])
                return "Opened Python IDLE, Sir."
            except Exception as e:
                return f"Could not launch IDLE: {e}"

        # 3. Direct URL or generic browser request
        if app_lower.startswith(("http://", "https://", "www.")):
            target_url = app if app_lower.startswith("http") else f"https://{app}"
            try:
                webbrowser.open(target_url)
                return f"Opened {target_url} in your browser, Sir."
            except Exception as e:
                return f"Could not open URL {target_url}: {e}"

        if app_lower in {"browser", "web browser", "default browser", "internet", "internet browser"}:
            return self._open_default_browser()

        browser_exes = {
            "chrome": "chrome.exe",
            "google chrome": "chrome.exe",
            "edge": "msedge.exe",
            "microsoft edge": "msedge.exe",
            "firefox": "firefox.exe",
            "mozilla firefox": "firefox.exe",
            "brave": "brave.exe",
            "opera": "opera.exe",
        }
        if app_lower in browser_exes and self.os_type == "Windows":
            exe_name = browser_exes[app_lower]
            if self._launch_browser_exe(exe_name):
                return f"Opened {app.title()}, Sir."

        # 4. If target is a file or has a file extension (e.g. "test.py", "notes.txt")
        if "." in os.path.basename(app) and not any(app_lower.endswith(ext) for ext in [".com", ".org", ".net", ".io", ".co", ".in", ".edu", ".gov"]):
            from core.FileFolderOps import open_file
            return open_file(app)

        # Check AppOpener first if installed
        if importlib.util.find_spec("AppOpener") is not None:
            try:
                from AppOpener import open as app_open
                app_open(app_lower, match_closest=True, throw_error=True)
                return f"Opened {app}, Sir."
            except Exception as e:
                print(f"[Automation] AppOpener could not match '{app_lower}': {type(e).__name__}: {e}")

        if self.os_type == "Windows":
            # Reason over what is ACTUALLY installed on this machine instead
            # of a fixed if/elif table: ask Windows itself (Get-StartApps +
            # the Uninstall registry) what applications exist, then pick the
            # best name match for what was asked for. This is how "word",
            # "clock", "calculator", any Office app, and any third-party
            # software the user has installed all get found by the same
            # single code path, with no per-app special-casing required.
            matched = self._resolve_installed_app(app_lower)
            if matched and self._launch_installed_app(matched):
                return f"Opened {matched['name']}, Sir."

            # A handful of core OS commands are always present on every
            # Windows install and are cheaper to hit directly than to wait on
            # a PowerShell enumeration -- kept as a thin instant-response
            # layer, not a substitute for the real lookup above.
            core_os_commands = {
                "notepad": "notepad.exe", "cmd": "cmd.exe", "command prompt": "cmd.exe",
                "terminal": "wt.exe", "powershell": "powershell.exe",
                "explorer": "explorer.exe", "file explorer": "explorer.exe",
                "settings": "ms-settings:", "taskmgr": "taskmgr.exe",
                "task manager": "taskmgr.exe", "control panel": "control.exe",
            }
            if app_lower in core_os_commands:
                if self._launch_windows_target(core_os_commands[app_lower]):
                    return f"Opened {app.title()}, Sir."

            # Still nothing: search the real Start Menu shortcut folders (the
            # same ones the user sees when they open the Start Menu) for a
            # .lnk that matches, and launch that shortcut directly.
            shortcut = self._find_start_menu_shortcut(app_lower)
            if shortcut:
                try:
                    os.startfile(shortcut)
                    return f"Opened {app.title()}, Sir."
                except Exception as e:
                    print(f"[Automation] Could not launch shortcut '{shortcut}': {e}")

            # Absolute last resort: actually walk Program Files / AppData on
            # disk for a matching .exe (time-boxed, see _search_filesystem_for_app).
            exe_path = self._search_filesystem_for_app(app_lower)
            if exe_path:
                try:
                    subprocess.Popen([exe_path])
                    return f"Opened {app.title()}, Sir."
                except Exception as e:
                    print(f"[Automation] Could not launch found executable '{exe_path}': {e}")

        # Common web targets -- only checked once every real, on-disk lookup
        # above has failed, so a website guess never masks a real local app.
        common_urls = {
            "chrome": "https://www.google.com",
            "google": "https://www.google.com",
            "youtube": "https://www.youtube.com",
            "facebook": "https://www.facebook.com",
            "instagram": "https://www.instagram.com",
            "whatsapp": "https://web.whatsapp.com",
            "github": "https://www.github.com",
            "gmail": "https://mail.google.com",
            "mail": "https://mail.google.com",
            "email": "https://mail.google.com",
            "mails": "https://mail.google.com",
            "inbox": "https://mail.google.com",
            "linear": "https://linear.app",
            "notion": "https://www.notion.so",
            "asana": "https://app.asana.com",
            "todoist": "https://todoist.com/app/today",
            "trello": "https://trello.com",
            "slack": "https://app.slack.com/client",
            "discord": "https://discord.com/app",
            "pulls": "https://github.com/pulls",
            "twitter": "https://www.twitter.com",
            "reddit": "https://www.reddit.com",
        }

        # Every real, on-disk lookup has failed. Do NOT silently guess a
        # website domain and then claim "Opened X, Sir." -- that produced
        # false positives (e.g. "the clock" silently opening some guessed
        # theclock.com and being reported as success). Only open a browser
        # here when the target actually looks like a real website (has a
        # dot, or is a known web keyword); otherwise say plainly that it was
        # not found rather than fabricating success.
        if app_lower in common_urls:
            target_url = common_urls[app_lower]
        elif "." in app_lower:
            target_url = app_lower if app_lower.startswith("http") else f"https://{app_lower}"
        else:
            if _allow_llm:
                resolved = self._llm_resolve_open_target(app, common_urls)
                if resolved:
                    kind = resolved["kind"]
                    target = str(resolved["target"]).strip()
                    if kind == "url" and target.startswith(("http://", "https://")):
                        try:
                            webbrowser.open(target)
                            return f"Opened {target}, Sir."
                        except Exception as e:
                            return f"Could not open {target}: {e}"
                    if kind == "file":
                        from core.FileFolderOps import open_file
                        return open_file(target)
                    if kind == "app" and target.lower() != app_lower:
                        return self.OpenApp(target, _allow_llm=False)

            return (
                f"I searched the Start Menu, your installed applications, and Program Files, "
                f"but could not find \"{app}\" on this PC, Sir. "
                f"Tell me the exact app name, or say \"search {app}\" if you want it on the web instead."
            )

        try:
            webbrowser.open(target_url)
            return f"Opened {app}, Sir."
        except Exception as e:
            print(f"[Automation] Open error: {e}")
            return f"Could not open {app}: {e}"

    def _launch_browser_exe(self, exe_name: str) -> bool:
        """Attempt to launch a specific browser executable via App Paths or PATH."""
        try:
            import winreg
            for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                try:
                    with winreg.OpenKey(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe_name}") as k:
                        exe_path, _ = winreg.QueryValueEx(k, "")
                        if exe_path and os.path.exists(exe_path.strip('"')):
                            subprocess.Popen([exe_path.strip('"')])
                            return True
                except OSError:
                    continue
        except Exception:
            pass
        try:
            res = subprocess.run(["where", exe_name], capture_output=True, text=True, timeout=3)
            if res.returncode == 0 and res.stdout.strip():
                subprocess.Popen([res.stdout.strip().splitlines()[0]])
                return True
        except Exception:
            pass
        return False

    def _open_default_browser(self) -> str:
        """Opens the user's default web browser cleanly on Windows or other OS."""
        if self.os_type == "Windows":
            # Try reading the user's default HTTPS browser ProgId first
            try:
                import winreg
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice",
                ) as k:
                    prog_id, _ = winreg.QueryValueEx(k, "ProgId")
                prog_lower = str(prog_id).lower()
                if "chrome" in prog_lower and self._launch_browser_exe("chrome.exe"):
                    return "Opened Google Chrome, Sir."
                if "edge" in prog_lower and self._launch_browser_exe("msedge.exe"):
                    return "Opened Microsoft Edge, Sir."
                if "firefox" in prog_lower and self._launch_browser_exe("firefox.exe"):
                    return "Opened Mozilla Firefox, Sir."
                if "brave" in prog_lower and self._launch_browser_exe("brave.exe"):
                    return "Opened Brave Browser, Sir."
                if "opera" in prog_lower and self._launch_browser_exe("opera.exe"):
                    return "Opened Opera Browser, Sir."
            except Exception:
                pass
        try:
            if webbrowser.open("https://www.google.com", new=2):
                return "Opened your default web browser, Sir."
        except Exception:
            pass
        if self.os_type == "Windows":
            for fallback_exe in ("chrome.exe", "msedge.exe", "firefox.exe"):
                if self._launch_browser_exe(fallback_exe):
                    return f"Opened {fallback_exe.replace('.exe', '').title()}, Sir."
            try:
                os.startfile("https://www.google.com")
                return "Opened your default web browser, Sir."
            except Exception as e:
                return f"Could not open browser: {e}"
        return "Could not open browser, Sir."

    def CloseApp(self, app: str):
        app = str(app).strip()
        print(f"[Automation] Closing: {app}")

        # Route through the unified close engine in FileFolderOps
        try:
            from core.FileFolderOps import close_target
            res = close_target(app)
            return res
        except Exception as e:
            print(f"[Automation] Close error: {e}")
            return f"Could not close {app}: {e}"

    def System(self, command: str):
        cmd = str(command).lower().strip()
        print(f"[Automation] System command: {cmd}")
        try:
            if "shutdown" in cmd:
                if self.os_type == "Windows":
                    try:
                        from core.TextToSpeech import TextToSpeech
                        TextToSpeech("Initiating workstation shutdown, Sir. Goodbye.")
                    except Exception:
                        pass
                    os.system("shutdown /s /t 5")
                else:
                    os.system("shutdown -h +1")
                return True
            elif "restart" in cmd or "reboot" in cmd:
                if self.os_type == "Windows":
                    os.system("shutdown /r /t 60 /c \"J.A.R.V.I.S initiating restart in 60 seconds. Run 'shutdown /a' to cancel.\"")
                else:
                    os.system("shutdown -r +1")
                return True
            elif "sleep" in cmd:
                if self.os_type == "Windows":
                    os.system("rundll32.exe powrprof.dll,SetSuspendState 0,1,0")
                return True

            import re
            # Brightness control via screen_brightness_control
            if "brightness" in cmd:
                try:
                    import screen_brightness_control as sbc
                    b_match = re.search(r"\bbrightness\s*(?:to|at|=)?\s*(\d{1,3})\b", cmd)
                    if b_match:
                        pct = max(0, min(100, int(b_match.group(1))))
                        sbc.set_brightness(pct)
                        return True
                    current = sbc.get_brightness(display=0)
                    cur_val = current[0] if isinstance(current, list) else int(current)
                    if "up" in cmd or "increase" in cmd:
                        sbc.set_brightness(min(100, cur_val + 15))
                    elif "down" in cmd or "decrease" in cmd or "dim" in cmd:
                        sbc.set_brightness(max(0, cur_val - 15))
                    return True
                except Exception as be:
                    print(f"[Automation] Brightness control error: {be}")

            def _send_vk(vk_code: int, times: int = 1):
                if self.os_type == "Windows":
                    import ctypes
                    for _ in range(times):
                        ctypes.windll.user32.keybd_event(vk_code, 0, 0, 0)
                        ctypes.windll.user32.keybd_event(vk_code, 0, 2, 0)
                else:
                    import pyautogui
                    vk_map = {0xAD: "volumemute", 0xAE: "volumedown", 0xAF: "volumeup"}
                    for _ in range(times):
                        pyautogui.press(vk_map.get(vk_code, "volumemute"))

            vol_match = re.search(r"\bvolume\s*(?:to|at|=)?\s*(\d{1,3})\b", cmd)
            if vol_match:
                pct = max(0, min(100, int(vol_match.group(1))))
                if self.os_type == "Windows" and _set_windows_volume_exact(pct):
                    return True
                _send_vk(0xAE, 50)
                _send_vk(0xAF, round(pct / 2))
                return True
            if "unmute" in cmd:
                _send_vk(0xAD, 1)
            elif "mute" in cmd:
                _send_vk(0xAD, 1)
            elif "volume up" in cmd or "up" in cmd:
                _send_vk(0xAF, 5)
            elif "volume down" in cmd or "down" in cmd:
                _send_vk(0xAE, 5)
            return True
        except Exception as e:
            print(f"[Automation] System control error: {e}")
            return False

    def Content(self, topic: str):
        topic_clean = str(topic).replace("content", "").strip()
        print(f"[Automation] Writing content for: {topic_clean}")

        content_body = ""
        try:
            from backend.services.model import generate_sync
            sys_prompt = f"Hello, I am {self.username}. You are an expert writer for {self.assistant_name}. Write high quality, well formatted content as requested."
            messages = [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": f"Write complete content for: {topic_clean}"}
            ]
            content_body, _, _ = generate_sync(messages, temperature=0.7)
        except Exception as e:
            print(f"[Automation] Local Ollama writer error: {e}")

        if not content_body:
            content_body = f"Subject: {topic_clean.title()}\n\nRespected Sir/Madam,\n\nI am writing to formally request regarding {topic_clean}.\n\nSincerely,\n{self.username}"

        os.makedirs("Data", exist_ok=True)
        safe_name = "".join(c for c in topic_clean if c.isalnum() or c in (" ", "_")).strip().replace(" ", "_")
        filename = f"Data/{safe_name[:30] or 'document'}.txt"
        with open(filename, "w", encoding="utf-8") as f:
            f.write(content_body)

        try:
            if self.os_type == "Windows":
                os.startfile(filename)
            elif self.os_type == "Darwin":
                subprocess.run(["open", filename])
            else:
                subprocess.run(["xdg-open", filename])
        except Exception as e:
            print(f"[Automation] Error opening notepad file: {e}")

        return True

    def ScreenCapture(self):
        try:
            from core.SystemPermissions import CaptureScreen
            path = CaptureScreen(open_after=True)
            print(f"[Automation] Screen captured: {path}")
            return path
        except Exception as e:
            print(f"[Automation] Screen capture error: {e}")
            return ""

    def TaskCommand(self, cmd: str):
        try:
            from core.SystemPermissions import CreateProjectTask
            clean_cmd = cmd.replace("create task", "").replace("task", "").strip()
            parts = clean_cmd.split(maxsplit=1)
            tool = parts[0] if parts and parts[0] in ["notion", "linear", "asana", "todoist", "trello"] else "notion"
            task_title = parts[1] if len(parts) > 1 and parts[0] in ["notion", "linear", "asana", "todoist", "trello"] else clean_cmd
            return CreateProjectTask(tool, task_title)
        except Exception as e:
            print(f"[Automation] Task error: {e}")
            return ""

    def SummarizeCommand(self, cmd: str):
        try:
            from core.SystemPermissions import SummarizeCommunication
            text = cmd.replace("summarize", "", 1).strip()
            return SummarizeCommunication(text)
        except Exception as e:
            print(f"[Automation] Summarize error: {e}")
            return ""

    def SearchFileCommand(self, cmd: str):
        try:
            from core.SystemPermissions import SearchLocalFiles
            query = cmd.replace("find file", "").replace("search file", "").strip()
            matches = SearchLocalFiles(query)
            if matches:
                print(f"[Automation] Found files: {matches[:3]}")
                try:
                    os.startfile(os.path.dirname(matches[0]))
                except Exception:
                    pass
            return matches
        except Exception as e:
            print(f"[Automation] Search file error: {e}")
            return []

    async def TranslateAndExecute(self, commands):
        if isinstance(commands, str):
            commands = [cmd.strip() for cmd in commands.split("and")]

        tasks = []
        for command in commands:
            cmd = command.strip()
            if not cmd:
                continue
            if cmd.startswith("open"):
                target = cmd.replace("open", "", 1).strip()
                tasks.append(asyncio.to_thread(self.OpenApp, target))
            elif cmd.startswith("close"):
                target = cmd.replace("close", "", 1).strip()
                tasks.append(asyncio.to_thread(self.CloseApp, target))
            elif cmd.startswith("play"):
                target = cmd.replace("play", "", 1).strip()
                tasks.append(asyncio.to_thread(self.PlayYoutube, target))
            elif cmd.startswith("content"):
                target = cmd.replace("content", "", 1).strip()
                tasks.append(asyncio.to_thread(self.Content, target))
            elif cmd.startswith("google search"):
                target = cmd.replace("google search", "", 1).strip()
                tasks.append(asyncio.to_thread(self.GoogleSearch, target))
            elif cmd.startswith("youtube search"):
                target = cmd.replace("youtube search", "", 1).strip()
                tasks.append(asyncio.to_thread(self.YoutubeSearch, target))
            elif cmd.startswith("system"):
                target = cmd.replace("system", "", 1).strip()
                tasks.append(asyncio.to_thread(self.System, target))
            elif cmd.startswith("screenshot") or cmd.startswith("capture screen"):
                tasks.append(asyncio.to_thread(self.ScreenCapture))
            elif cmd.startswith("task") or cmd.startswith("create task"):
                tasks.append(asyncio.to_thread(self.TaskCommand, cmd))
            elif cmd.startswith("summarize"):
                tasks.append(asyncio.to_thread(self.SummarizeCommand, cmd))
            elif cmd.startswith("find file") or cmd.startswith("search file"):
                tasks.append(asyncio.to_thread(self.SearchFileCommand, cmd))
            elif cmd.startswith("github") or cmd == "check github":
                from core.SystemPermissions import GetGitHubSummary
                tasks.append(asyncio.to_thread(GetGitHubSummary))
            elif cmd.startswith("pulls") or cmd.startswith("open pulls"):
                from core.SystemPermissions import GetGitHubPullRequests
                tasks.append(asyncio.to_thread(GetGitHubPullRequests))
            elif cmd.startswith("desktop"):
                from core.DesktopController import GetDesktopController
                c = cmd.replace("desktop", "", 1).strip()
                tasks.append(asyncio.to_thread(GetDesktopController().ExecuteDesktopCommand, c))

        if tasks:
            results = await asyncio.gather(*tasks, return_exceptions=True)
            text_results = [str(r) for r in results if isinstance(r, str) and r.strip() and not str(r).startswith("True") and not str(r).startswith("False")]
            if text_results:
                return " ".join(text_results)
            return "Tasks executed successfully, Sir."
        return "No tasks to execute, Sir."

# Functional wrapper for backward-compatibility
_auto_instance = Automation()

def automation(task_command):
    if isinstance(task_command, list):
        asyncio.run(_auto_instance.TranslateAndExecute(task_command))
    else:
        commands = [cmd.strip() for cmd in str(task_command).split("and")]
        asyncio.run(_auto_instance.TranslateAndExecute(commands))

if __name__ == "__main__":
    print("Testing Automation: Opening notepad...")
    _auto_instance.OpenApp("notepad")
