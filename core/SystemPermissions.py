import os
import sys
import glob
import json
import datetime
import subprocess
import webbrowser
from dotenv import dotenv_values, load_dotenv

load_dotenv()
env_vars = dotenv_values(".env")

Username = env_vars.get("Username") or "Ambarish"
AssistantName = env_vars.get("AssistantName") or "JARVIS"
GroqAPIKey = env_vars.get("GroqAPIKey") or os.getenv("GROQ_API_KEY")

SCREENSHOT_DIR = "Data/Screenshots"
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

# ---------------------------------------------------------------------------
# 1. SCREEN-CAPTURE / RECORDING & VISUAL CONTEXT
# ---------------------------------------------------------------------------
def CaptureScreen(open_after: bool = True) -> str:
    """
    Captures the primary monitor screen cleanly via PyQt5 or PIL fallback.
    Saves to Data/Screenshots/ with timestamp.
    """
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = os.path.join(SCREENSHOT_DIR, f"screenshot_{timestamp}.png")
    os.makedirs(SCREENSHOT_DIR, exist_ok=True)

    captured = False

    # 1. Try PyQt5 screen grab
    try:
        from PyQt5.QtWidgets import QApplication
        app = QApplication.instance()
        if not app:
            app = QApplication(sys.argv)
        screen = QApplication.primaryScreen()
        if screen:
            pix = screen.grabWindow(0)
            pix.save(out_path, "png")
            captured = True
    except Exception as e:
        print(f"[Permissions] PyQt5 screen capture exception: {e}")

    # 2. Try PIL / ImageGrab fallback
    if not captured or not os.path.exists(out_path):
        try:
            from PIL import ImageGrab
            shot = ImageGrab.grab()
            shot.save(out_path)
            captured = True
        except Exception as e:
            print(f"[Permissions] PIL screen capture exception: {e}")

    if captured and os.path.exists(out_path):
        print(f"[Permissions] Screen context captured: {out_path}")
        if open_after:
            try:
                os.startfile(out_path)
            except Exception:
                pass
        return out_path
    return ""

# ---------------------------------------------------------------------------
# 2. ACCESSIBILITY & GLOBAL KEYBOARD HOOKS
# ---------------------------------------------------------------------------
_shortcuts_initialized = False

def InitGlobalShortcuts(on_trigger_callback=None):
    """
    Registers global hotkeys:
    - ctrl+/ : Trigger JARVIS Voice / Bring window to front
    - ctrl+shift+s : Instant Screen Capture
    - ctrl+shift+m : Toggle Microphone Mute
    """
    global _shortcuts_initialized
    if _shortcuts_initialized:
        return

    try:
        try:
            import keyboard
        except ImportError:
            # Fallback: optional keyboard package not installed; skip global hook silently
            return

        def _hotkey_trigger():
            print("[Permissions] Global shortcut (Ctrl+/) triggered!")
            try:
                from frontend.GUI import SetMicrophoneStatus, GetMicrophoneStatus, SetAssistantStatus
                current = GetMicrophoneStatus()
                new_status = "False" if current == "True" else "True"
                SetMicrophoneStatus(new_status)
                if new_status == "True":
                    SetAssistantStatus("Listening ... ")
                else:
                    SetAssistantStatus("Microphone Muted")
            except Exception:
                pass
            if on_trigger_callback:
                on_trigger_callback()

        def _hotkey_screen():
            print("[Permissions] Global shortcut (Ctrl+Shift+S) screen capture!")
            CaptureScreen(open_after=True)

        keyboard.add_hotkey("ctrl+/", _hotkey_trigger)
        keyboard.add_hotkey("ctrl+shift+s", _hotkey_screen)
        _shortcuts_initialized = True
        print("[Permissions] Global accessibility shortcuts (Ctrl+/, Ctrl+Shift+S) armed.")
    except Exception as e:
        print(f"[Permissions] Keyboard hook error: {e}")

# ---------------------------------------------------------------------------
# 3. FILE SYSTEM ACCESS & LOCAL DOCUMENT READING
# ---------------------------------------------------------------------------
def ReadDocument(file_path: str, max_chars: int = 8000) -> str:
    """
    Reads local PDF, TXT, MD, CSV, PY, or JSON files.
    """
    if not os.path.exists(file_path):
        return f"File '{file_path}' not found on disk."

    ext = os.path.splitext(file_path)[1].lower()

    try:
        # PDF reading via pypdf / PyPDF2
        if ext == ".pdf":
            try:
                import pypdf
            except ImportError:
                try:
                    import PyPDF2 as pypdf
                except ImportError:
                    return "PDF support requires pypdf or PyPDF2 to be installed."
            reader = pypdf.PdfReader(file_path)
            extracted = []
            for i, page in enumerate(reader.pages[:20]):
                text = page.extract_text()
                if text:
                    extracted.append(f"--- Page {i+1} ---\n{text}")
            content = "\n\n".join(extracted)
            return content[:max_chars] if content else "PDF contains no extractable text."

        # Text / Code / JSON / Markdown
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()[:max_chars]
    except Exception as e:
        return f"Error reading document: {e}"

def SearchLocalFiles(query: str, search_roots=None, limit: int = 10) -> list:
    """
    Scans local Desktop, Documents, Downloads, or active workspace for matching files.
    """
    if not search_roots:
        home = os.path.expanduser("~")
        search_roots = [
            os.path.join(home, "Desktop"),
            os.path.join(home, "Documents"),
            os.path.join(home, "Downloads"),
            os.getcwd()
        ]

    matches = []
    clean_q = query.lower().strip()

    for root_dir in search_roots:
        if not os.path.exists(root_dir):
            continue
        try:
            for root, dirs, files in os.walk(root_dir):
                # Skip heavy build/system directories
                dirs[:] = [d for d in dirs if d not in [".git", "node_modules", "__pycache__", "venv", "AppData"]]
                for f in files:
                    if clean_q in f.lower():
                        matches.append(os.path.join(root, f))
                        if len(matches) >= limit:
                            return matches
        except Exception:
            pass

    return matches

# ---------------------------------------------------------------------------
# 4. CROSS-TOOL TRACKING & PROJECT MANAGEMENT (Linear, Notion, Trello, GitHub, Slack)
# ---------------------------------------------------------------------------
TOOL_URLS = {
    "linear": "https://linear.app",
    "notion": "https://www.notion.so",
    "asana": "https://app.asana.com",
    "todoist": "https://todoist.com/app/today",
    "trello": "https://trello.com",
    "github": "https://github.com",
    "github pulls": "https://github.com/pulls",
    "github issues": "https://github.com/issues",
    "slack": "https://app.slack.com/client",
    "discord": "https://discord.com/app",
    "gmail": "https://mail.google.com",
    "outlook": "https://outlook.live.com/mail/"
}

def OpenProjectTool(tool_name: str) -> bool:
    """Opens project tools (Linear, Notion, Asana, Todoist, Trello, GitHub)."""
    t = tool_name.lower().strip()
    target = TOOL_URLS.get(t, TOOL_URLS.get(t.split()[0], f"https://www.{t.replace(' ', '')}.com"))
    webbrowser.open(target)
    print(f"[Permissions] Opened project tool: {t} -> {target}")
    return True

def GetGitHubSummary() -> str:
    """
    Connects to GitHub REST API using the configured GITHUB_TOKEN in .env.
    Fetches authenticated user profile, repository statistics, and recent projects.
    """
    env = dotenv_values(".env")
    token = env.get("GITHUB_TOKEN") or os.getenv("GITHUB_TOKEN")
    if not token:
        webbrowser.open("https://github.com")
        return "Sir, GITHUB_TOKEN is not configured yet. Opening GitHub in your browser."

    import requests
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "JARVIS-AI"
    }
    try:
        user_res = requests.get("https://api.github.com/user", headers=headers, timeout=8)
        if user_res.status_code != 200:
            webbrowser.open("https://github.com")
            return f"GitHub authentication failed (HTTP {user_res.status_code}). Opening GitHub in your browser, Sir."

        user_data = user_res.json()
        login = user_data.get("login")
        name = user_data.get("name") or login
        public_repos = user_data.get("public_repos", 0)

        # Get top recent repositories
        repos_res = requests.get("https://api.github.com/user/repos?sort=updated&per_page=4", headers=headers, timeout=8)
        repo_names = []
        if repos_res.status_code == 200:
            repo_names = [r.get("name") for r in repos_res.json()]

        repo_list_str = ", ".join(repo_names[:3]) if repo_names else "no active repositories"

        summary = (
            f"Sir, connected to your GitHub account @{login} ({name}). "
            f"You have {public_repos} repositories. Your most recent projects include: {repo_list_str}."
        )
        webbrowser.open(f"https://github.com/{login}")
        return summary
    except Exception as e:
        webbrowser.open("https://github.com")
        return f"Sir, encountered an issue querying GitHub API: {e}. Opening GitHub in browser."

def GetGitHubPullRequests() -> str:
    """Fetches user open pull requests via GitHub REST API."""
    env = dotenv_values(".env")
    token = env.get("GITHUB_TOKEN") or os.getenv("GITHUB_TOKEN")
    if not token:
        webbrowser.open("https://github.com/pulls")
        return "Opening GitHub Pull Requests dashboard, Sir."

    import requests
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "JARVIS-AI"
    }
    try:
        user_res = requests.get("https://api.github.com/user", headers=headers, timeout=8)
        if user_res.status_code == 200:
            login = user_res.json().get("login")
            prs_res = requests.get(f"https://api.github.com/search/issues?q=is:pr+author:{login}+state:open", headers=headers, timeout=8)
            count = prs_res.json().get("total_count", 0) if prs_res.status_code == 200 else 0
            webbrowser.open("https://github.com/pulls")
            return f"Sir, you currently have {count} open pull requests on GitHub. Opening your Pull Requests dashboard."
    except Exception:
        pass
    webbrowser.open("https://github.com/pulls")
    return "Opening your GitHub Pull Requests dashboard, Sir."

def GetNotionSummary() -> str:
    """
    Connects to Notion REST API using the configured NOTION_TOKEN in .env.
    Fetches real-time workspace pages, databases, and project tasks.
    """
    env = dotenv_values(".env")
    token = env.get("NOTION_TOKEN") or os.getenv("NOTION_TOKEN")

    if not token or token.strip() == "":
        webbrowser.open("https://www.notion.so")
        return (
            "Sir, opening Notion in your browser. "
            "To enable live Notion page and database synchronization directly inside JARVIS, "
            "add your NOTION_TOKEN to your .env file."
        )

    import requests
    headers = {
        "Authorization": f"Bearer {token.strip()}",
        "Notion-Version": "2022-06-28",
        "Content-Type": "application/json"
    }
    try:
        res = requests.post("https://api.notion.com/v1/search", headers=headers, json={"page_size": 10}, timeout=8)
        if res.status_code == 200:
            results = res.json().get("results", [])
            named_pages = []
            for item in results:
                props = item.get("properties", {})
                for p in props.values():
                    if isinstance(p, dict) and p.get("type") == "title" and p.get("title"):
                        name = p.get("title")[0].get("plain_text", "").strip()
                        if name and name not in named_pages:
                            named_pages.append(name)
                            break
                if item.get("object") == "database":
                    db_title = item.get("title", [])
                    if db_title and isinstance(db_title, list):
                        name = db_title[0].get("plain_text", "").strip()
                        if name and name not in named_pages:
                            named_pages.append(name)

            pages_str = ", ".join(named_pages[:4]) if named_pages else "workspace pages"
            webbrowser.open("https://www.notion.so")
            return f"Sir, connected to your Notion workspace. Found {len(results)} items, including: {pages_str}. Opening your workspace."
        else:
            webbrowser.open("https://www.notion.so")
            return f"Sir, Notion returned status {res.status_code}. Opening your Notion workspace in browser."
    except Exception as e:
        webbrowser.open("https://www.notion.so")
        return f"Sir, opening your Notion workspace in browser."

def SummarizeCommunication(thread_text: str, source: str = "communication") -> str:
    """
    Condenses massive Slack threads, Discord chats, and Gmail threads into
    actionable next steps using Groq LLM.
    """
    if not thread_text.strip():
        return "No communication text provided to summarize, Sir."

    if GroqAPIKey and GroqAPIKey != "your_groq_api_key_here":
        try:
            from groq import Groq
            client = Groq(api_key=GroqAPIKey)
            prompt = (
                f"You are {AssistantName}, AI assistant to {Username}. "
                f"Summarize the following {source} thread into clear, high-priority actionable next steps, "
                f"key decisions, and action items. Keep it crisp and structured:\n\n{thread_text[:4000]}"
            )
            chat = client.chat.completions.create(
                model="qwen/qwen3.8-27b",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=600,
                temperature=0.3
            )
            return chat.choices[0].message.content.strip()
        except Exception as e:
            print(f"[Permissions] Summarization error: {e}")

    # Fallback basic summarization
    lines = [l.strip() for l in thread_text.splitlines() if l.strip()]
    return f"Sir, I have recorded the {source} thread ({len(lines)} lines). Ready for further directives."

def CreateProjectTask(tool: str, task_title: str) -> str:
    """
    Converts conversations into tasks inside project tools or writes a local task record.
    """
    os.makedirs("Data/Tasks", exist_ok=True)
    task_file = "Data/Tasks/pending_tasks.txt"
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with open(task_file, "a", encoding="utf-8") as f:
        f.write(f"[{timestamp}] [{tool.upper()}] {task_title}\n")

    # Open the target project tool
    OpenProjectTool(tool)
    return f"Task '{task_title}' queued for {tool.title()} and opened on your workspace, Sir."
