import os
import sys
import time
import json
import asyncio
import threading
from pathlib import Path
from dotenv import dotenv_values, load_dotenv

# Ensure root directory is on sys.path
ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

# Register aliases for backwards compatibility
import frontend
import core
from backend.config import settings

load_dotenv()
env_vars = dotenv_values(".env")

Username = settings.user_name
AssistantName = settings.assistant_name

from frontend.GUI import (
    GraphicalUserInterface,
    SetAssistantStatus,
    GetAssistantStatus,
    SetMicrophoneStatus,
    GetMicrophoneStatus,
    ShowTextToScreen,
    TempDirectoryPath,
    AnswerModifier,
    QueryModifier,
    SendUserInput,
    GetPendingUserInput,
    HasPendingUserInput,
)

from backend.services.decision import decide_intent as FirstLayerDMM
from core.RealtimeSearchEngine import RealtimeSearchEngine
from core.Automation import Automation
from core.SpeechToText import SpeechRecognition
from core.Chatbot import ChatBot
from core.TextToSpeech import TextToSpeech, was_interrupted, clear_interrupted
from core.ImageGeneration import GenerateImages
from core.SystemPermissions import InitGlobalShortcuts, CaptureScreen
import core.FileFolderOps as FileFolderOps
import core.SocialIntegrations as SocialIntegrations
import core.TaskManager as TaskManager
import core.Memory as Memory
import core.BrainRouter as BrainRouter
from core.WakeWord import start_wake_word_listener, WAKE_EVENT

automation_instance = Automation()

Functions = [
    "open", "close", "play", "system", "content", "google search", "youtube search",
    "screenshot", "capture screen", "task", "create task", "summarize", "find file", "search file",
    "github", "pulls", "desktop",
    "weather", "news", "reminder", "set alarm", "timer", "stopwatch", "calendar",
    "send email", "read email", "whatsapp", "send message", "note", "take note",
    "volume", "brightness", "wifi", "bluetooth", "battery", "screenshot", "record screen",
    "shutdown", "restart", "sleep", "lock screen", "terminal", "run script", "speedtest",
    "wikipedia", "define", "translate", "calculate", "clipboard", "download"
]



def ShowDefaultChatIfNoChats():
    os.makedirs('data', exist_ok=True)
    chatlog_path = 'data/ChatLog.json'
    default_message = (
        f"{Username} : Hello {AssistantName}, How are you?\n"
        f"{AssistantName} : Welcome Sir {Username}. All local neural systems and administrative permissions are operational. "
        f"Powered by Ollama ({settings.ollama_model} / {settings.ollama_fallback_model}). How may I assist you today, Sir?"
    )

    try:
        if not os.path.exists(chatlog_path) or os.path.getsize(chatlog_path) < 5:
            with open(chatlog_path, 'w', encoding='utf-8') as f:
                json.dump([], f)
            with open(TempDirectoryPath('Responses.data'), 'w', encoding='utf-8') as resp_file:
                resp_file.write(default_message)
    except Exception as e:
        print(f"[Init] ChatLog init: {e}")


def ReadChatLogJson():
    try:
        with open('data/ChatLog.json', 'r', encoding='utf-8') as file:
            return json.load(file)
    except Exception:
        return []


def ChatLogIntegration():
    json_data = ReadChatLogJson()
    formatted = ""
    for entry in json_data:
        role = Username if entry.get("role") == "user" else AssistantName
        formatted += f"{role} : {entry.get('content', '')}\n"

    with open(TempDirectoryPath('Database.data'), 'w', encoding='utf-8') as file:
        file.write(AnswerModifier(formatted))


def ShowChatsOnGUI():
    try:
        with open(TempDirectoryPath('Database.data'), "r", encoding='utf-8') as file:
            data = file.read()
        if data.strip():
            with open(TempDirectoryPath('Responses.data'), "w", encoding='utf-8') as file:
                file.write(data)
    except Exception:
        pass


def InitialExecution():
    os.makedirs("data", exist_ok=True)
    os.makedirs("data/Screenshots", exist_ok=True)
    os.makedirs(TempDirectoryPath(""), exist_ok=True)

    try:
        from backend.services.model import ensure_ollama_running
        ensure_ollama_running()
    except Exception as e:
        print(f"[Init] Ollama auto-start check: {e}")

    SetMicrophoneStatus("True")
    SetAssistantStatus("Available")
    ShowTextToScreen("")
    ShowDefaultChatIfNoChats()
    ChatLogIntegration()
    ShowChatsOnGUI()
    try:
        InitGlobalShortcuts()
    except Exception as e:
        print(f"[Init] Global shortcuts: {e}")

    # Proactive Autonomous Hardware Guardian, Remote Bridge, Clipboard Sentinel, & Presence Sentinel
    try:
        from core.SystemGuardian import start_guardian_thread
        start_guardian_thread(
            alert_callback=lambda msg: (ShowTextToScreen(f"{AssistantName} : {msg}"), TextToSpeech(msg))
        )
        from core.RemoteBridge import start_remote_bridge
        start_remote_bridge()

        from core.ClipboardSentinel import start_clipboard_sentinel
        start_clipboard_sentinel(
            show_callback=lambda msg: ShowTextToScreen(f"{AssistantName} : {msg}")
        )

        from core.PresenceSentinel import start_presence_sentinel
        start_presence_sentinel(
            alert_callback=lambda msg: (ShowTextToScreen(f"{AssistantName} : {msg}"), TextToSpeech(msg)),
            auto_lock=False
        )
    except Exception as e:
        print(f"[Init] Sentinels startup notice: {e}")

    # ── Wake-Word / Clap Detector ─────────────────────────────────────────────
    try:
        def _on_wake_greeting(reason):
            greeting = f"Hello Sir, I am {AssistantName}, made by Ambarish."
            ShowTextToScreen(f"{AssistantName} : {greeting}")
            TextToSpeech(greeting)

        start_wake_word_listener(on_wake=_on_wake_greeting)
        print("[Init] Wake-word listener started (Hey/Hello JARVIS + double-clap).")
    except Exception as e:
        print(f"[Init] Wake-word listener could not start: {e}")

    # ── Optional Face Recognition & Gesture Control Background Services ──────
    if os.getenv("FACE_RECOGNITION_ENABLED", "0").strip().lower() in ["1", "true"]:
        try:
            from core.FaceRecognition import start_face_recognition_thread
            start_face_recognition_thread(
                alert_callback=lambda msg: (ShowTextToScreen(f"{AssistantName} : {msg}"), TextToSpeech(msg))
            )
            print("[Init] Face recognition background thread active.")
        except Exception as e:
            print(f"[Init] Face recognition notice: {e}")

    if os.getenv("GESTURE_CONTROL_ENABLED", "0").strip().lower() in ["1", "true"]:
        try:
            from core.GestureControl import start_gesture_listener
            start_gesture_listener(
                action_callback=lambda name: ShowTextToScreen(f"{AssistantName} [Gesture]: Detected {name}")
            )
            print("[Init] Gesture control background thread active.")
        except Exception as e:
            print(f"[Init] Gesture control notice: {e}")


def MainExecution():
    # 1. Check for written / typed text input first
    query = GetPendingUserInput()

    # 2. If no written input, check microphone voice input
    if not query:
        mic_status = GetMicrophoneStatus()
        if mic_status == "False":
            SetAssistantStatus("Microphone Muted")
            time.sleep(0.3)
            return

        SetAssistantStatus("Listening ... ")
        query = SpeechRecognition()

    if not query or len(query.strip()) < 2:
        SetAssistantStatus("Available")
        time.sleep(0.15)
        return

    print(f"\n[{Username}]: {query}")
    ShowTextToScreen(f"{Username} : {query}")
    Memory.log_turn("user", query)

    # 0a. Resolve a pending sensitive-action approval ("yes"/"no") first
    if TaskManager.has_pending_approval():
        SetAssistantStatus("Confirming ... ")
        reply = TaskManager.resolve_pending(query)
        ShowTextToScreen(f"{AssistantName} : {reply}")
        Memory.log_turn("assistant", reply)
        SetAssistantStatus("Speaking ... ")
        TextToSpeech(reply)
        SetAssistantStatus("Available")
        return

    # 0b. Long-term memory commands ("remember that my ... is ...")
    mem_reply = Memory.try_handle_memory_command(query)
    if mem_reply:
        ShowTextToScreen(f"{AssistantName} : {mem_reply}")
        Memory.log_turn("assistant", mem_reply)
        SetAssistantStatus("Speaking ... ")
        TextToSpeech(mem_reply)
        SetAssistantStatus("Available")
        return

    # 0c. File / folder open-open files in folders-edit file commands
    ff_handled, ff_sensitive, ff_action, ff_prompt = FileFolderOps.handle_command(query)
    if ff_handled:
        SetAssistantStatus("Executing Tasks ... ")
        if ff_sensitive:
            reply = TaskManager.queue_for_approval(query, ff_action, TaskManager.make_plan(query))
        else:
            reply = TaskManager.run(query, ff_action)
        ShowTextToScreen(f"{AssistantName} : {reply}")
        Memory.log_turn("assistant", reply)
        SetAssistantStatus("Speaking ... ")
        TextToSpeech(reply)
        SetAssistantStatus("Available")
        return

    # 0d. Social / productivity integrations (WhatsApp, GitHub issue, Notion task)
    si_handled, si_sensitive, si_action = SocialIntegrations.handle_command(query)
    if si_handled:
        SetAssistantStatus("Executing Tasks ... ")
        reply = TaskManager.run(query, si_action)
        ShowTextToScreen(f"{AssistantName} : {reply}")
        Memory.log_turn("assistant", reply)
        SetAssistantStatus("Speaking ... ")
        TextToSpeech(reply)
        SetAssistantStatus("Available")
        return

    # 0e. Fast-Path Autonomous Desktop Control (Click, Type, Copy, Paste, Select All, Scroll, Hotkeys)
    try:
        import core.ComputerUseAgent as ComputerUseAgent
        cua_handled, cua_reply = ComputerUseAgent.handle_computer_use_query(query)
        if cua_handled:
            SetAssistantStatus("Controlling Desktop ... ")
            ShowTextToScreen(f"{AssistantName} : {cua_reply}")
            Memory.log_turn("assistant", cua_reply)
            SetAssistantStatus("Speaking ... ")
            TextToSpeech(cua_reply)
            SetAssistantStatus("Available")
            return
    except Exception as e:
        print(f"[Main] ComputerUseAgent notice: {e}")

    # 0f. Autonomous Multi-Step Compound Tasks (Agentic ReAct Planner-Critic Loop)
    try:
        import core.AgenticReAct as AgenticReAct
        if AgenticReAct.is_compound_task(query):
            SetAssistantStatus("Planning Actions ... ")
            react_res = AgenticReAct.run_react_pipeline(query)
            reply = react_res.get("reply", "Executed compound operations, Sir.")
            ShowTextToScreen(f"{AssistantName} : {reply}")
            Memory.log_turn("assistant", reply)
            SetAssistantStatus("Speaking ... ")
            TextToSpeech(reply)
            SetAssistantStatus("Available")
            return
    except Exception as e:
        print(f"[Main] AgenticReAct notice: {e}")

    SetAssistantStatus("Thinking ... ")
    decisions = FirstLayerDMM(query)
    print(f"[{AssistantName} Decisions]: {decisions}\n")

    handled = False

    # 1. Exit command
    for d in decisions:
        if d.strip().lower() == "exit" or d.strip().lower().startswith("exit"):
            farewell = f"Goodbye {Username}, shutting down auxiliary systems. Have a wonderful day, Sir."
            ShowTextToScreen(f"{AssistantName} : {farewell}")
            SetAssistantStatus("Shutting Down ... ")
            TextToSpeech(farewell)
            os._exit(0)

    # 2. Image Generation
    for d in decisions:
        if "generate image" in d:
            prompt = d.replace("generate image", "").strip()
            SetAssistantStatus("Generating Image ... ")
            msg = f"Generating image for {prompt}, Sir."
            ShowTextToScreen(f"{AssistantName} : {msg}")
            TextToSpeech(msg)
            GenerateImages(prompt)
            handled = True

    # 3. Direct GitHub Query
    github_tasks = [d for d in decisions if d.startswith("github") or d.startswith("pulls") or "github" in d]
    if github_tasks:
        from core.SystemPermissions import GetGitHubSummary, GetGitHubPullRequests
        SetAssistantStatus("Checking GitHub ... ")
        is_pr = any("pull" in d or "pr" in d for d in github_tasks)
        reply = GetGitHubPullRequests() if is_pr else GetGitHubSummary()
        print(f"[{AssistantName} GitHub Report]: {reply}\n")
        ShowTextToScreen(f"{AssistantName} : {reply}")
        SetAssistantStatus("Speaking ... ")
        TextToSpeech(reply)
        SetAssistantStatus("Available")
        return

    # 4. Screenshot capture
    screenshot_tasks = [d for d in decisions if "screenshot" in d or "capture screen" in d]
    if screenshot_tasks:
        from core.SystemPermissions import CaptureScreen
        SetAssistantStatus("Capturing Screen ... ")
        path = CaptureScreen(open_after=True)
        reply = f"Screen captured successfully, Sir."
        print(f"[{AssistantName} Screen]: {reply}\n")
        ShowTextToScreen(f"{AssistantName} : {reply}")
        SetAssistantStatus("Speaking ... ")
        TextToSpeech(reply)
        SetAssistantStatus("Available")
        return

    # 4b. Vision / Screen QA Analysis
    vision_tasks = [d for d in decisions if d.startswith("vision")]
    if vision_tasks:
        from core.Vision import DescribeScreen
        SetAssistantStatus("Analyzing Screen ... ")
        reply = DescribeScreen(query)
        print(f"[{AssistantName} Vision Report]: {reply}\n")
        ShowTextToScreen(f"{AssistantName} : {reply}")
        Memory.log_turn("assistant", reply)
        SetAssistantStatus("Speaking ... ")
        TextToSpeech(reply)
        SetAssistantStatus("Available")
        return

    # 4c. System Health & Hardware Diagnostics
    health_tasks = [d for d in decisions if d.startswith("system_health")]
    if health_tasks:
        from core.SystemGuardian import get_system_health_report
        SetAssistantStatus("Checking Diagnostics ... ")
        reply = get_system_health_report()
        print(f"[{AssistantName} Health Report]: {reply}\n")
        ShowTextToScreen(f"{AssistantName} : {reply}")
        Memory.log_turn("assistant", reply)
        SetAssistantStatus("Speaking ... ")
        TextToSpeech(reply)
        SetAssistantStatus("Available")
        return

    # 4d. Daily Briefing Protocol
    briefing_tasks = [d for d in decisions if d.startswith("daily_briefing")]
    if briefing_tasks:
        from core.SystemGuardian import get_daily_briefing
        SetAssistantStatus("Preparing Briefing ... ")
        reply = get_daily_briefing()
        print(f"[{AssistantName} Briefing]: {reply}\n")
        ShowTextToScreen(f"{AssistantName} : {reply}")
        Memory.log_turn("assistant", reply)
        SetAssistantStatus("Speaking ... ")
        TextToSpeech(reply)
        SetAssistantStatus("Available")
        return

    # 4e. Knowledge Vault Save & Ask
    vault_save = [d for d in decisions if d.startswith("save_note")]
    if vault_save:
        from core.KnowledgeVault import save_note
        note_body = vault_save[0].replace("save_note", "", 1).replace("remember that", "", 1).strip()
        reply = save_note("Quick Note", note_body)
        print(f"[{AssistantName} Vault]: {reply}\n")
        ShowTextToScreen(f"{AssistantName} : {reply}")
        Memory.log_turn("assistant", reply)
        SetAssistantStatus("Speaking ... ")
        TextToSpeech(reply)
        SetAssistantStatus("Available")
        return

    vault_ask = [d for d in decisions if d.startswith("ask_vault")]
    if vault_ask:
        from core.KnowledgeVault import ask_vault
        q_body = vault_ask[0].replace("ask_vault", "", 1).replace("search vault", "", 1).strip()
        SetAssistantStatus("Searching Vault ... ")
        reply = ask_vault(q_body)
        print(f"[{AssistantName} Vault Query]: {reply}\n")
        ShowTextToScreen(f"{AssistantName} : {reply}")
        Memory.log_turn("assistant", reply)
        SetAssistantStatus("Speaking ... ")
        TextToSpeech(reply)
        SetAssistantStatus("Available")
        return

    # 4f. Multi-App Smart Scenario Presets (Coding, Gaming, Study/Focus)

    smart_mode_tasks = [d for d in decisions if d.startswith("smart_mode")]
    if smart_mode_tasks:
        from core.SmartModes import handle_smart_mode_query
        reply = handle_smart_mode_query(query)
        ShowTextToScreen(f"{AssistantName} : {reply}")
        Memory.log_turn("assistant", reply)
        SetAssistantStatus("Speaking ... "); TextToSpeech(reply); SetAssistantStatus("Available")
        return

    smart_home_tasks = [d for d in decisions if d.startswith("smart_home")]
    if smart_home_tasks:
        from core.SmartHome import handle_smart_home_query
        reply = handle_smart_home_query(query)
        ShowTextToScreen(f"{AssistantName} : {reply}")
        Memory.log_turn("assistant", reply)
        SetAssistantStatus("Speaking ... "); TextToSpeech(reply); SetAssistantStatus("Available")
        return

    face_tasks = [d for d in decisions if d.startswith("face_recognition")]
    if face_tasks:
        from core.FaceRecognition import handle_face_query
        reply = handle_face_query(query)
        print(f"\n[{AssistantName}]: {reply}\n")
        ShowTextToScreen(f"{AssistantName} : {reply}")
        Memory.log_turn("assistant", reply)
        SetAssistantStatus("Speaking ... "); TextToSpeech(reply); SetAssistantStatus("Available")
        return

    gesture_tasks = [d for d in decisions if d.startswith("gesture_control")]
    if gesture_tasks:
        from core.GestureControl import handle_gesture_query
        reply = handle_gesture_query(query)
        print(f"\n[{AssistantName}]: {reply}\n")
        ShowTextToScreen(f"{AssistantName} : {reply}")
        Memory.log_turn("assistant", reply)
        SetAssistantStatus("Speaking ... "); TextToSpeech(reply); SetAssistantStatus("Available")
        return

    presence_tasks = [d for d in decisions if d.startswith("presence_sentinel")]
    if presence_tasks:
        from core.PresenceSentinel import handle_presence_query
        reply = handle_presence_query(query)
        print(f"\n[{AssistantName}]: {reply}\n")
        ShowTextToScreen(f"{AssistantName} : {reply}")
        Memory.log_turn("assistant", reply)
        SetAssistantStatus("Speaking ... "); TextToSpeech(reply); SetAssistantStatus("Available")
        return

    web_tasks = [d for d in decisions if d.startswith("web_agent")]
    if web_tasks:
        from core.WebAgent import handle_web_query
        SetAssistantStatus("Searching Web ... ")
        reply = handle_web_query(query)
        print(f"\n[{AssistantName}]: {reply}\n")
        ShowTextToScreen(f"{AssistantName} : {reply}")
        Memory.log_turn("assistant", reply)
        SetAssistantStatus("Speaking ... "); TextToSpeech(reply); SetAssistantStatus("Available")
        return

    coding_tasks = [d for d in decisions if d.startswith("coding_agent")]
    if coding_tasks:
        from core.CodingAgent import handle_coding_query
        SetAssistantStatus("Working on Code ... ")
        reply = handle_coding_query(query)
        print(f"\n[{AssistantName}]: {reply}\n")
        ShowTextToScreen(f"{AssistantName} : {reply}")
        Memory.log_turn("assistant", reply)
        SetAssistantStatus("Speaking ... "); TextToSpeech(reply); SetAssistantStatus("Available")
        return

    # Direct desktop/application commands are dispatched through the existing automation layer.
    # NOTE: these verbs must also match when they arrive with NO target at all
    # (e.g. just "open" instead of "open notepad") -- a bare directive like
    # that used to fall straight through the filter below (because it checked
    # for a trailing space) and land on the generic chatbot, which then
    # wrongly claimed JARVIS has no control over the computer. Matching on the
    # first word fixes that: bare verbs are now routed to automation and
    # handled explicitly (see the clarification block right after).
    automation_verbs = (
        "open", "close", "play", "system", "content", "google search",
        "youtube search", "screenshot", "capture screen", "task", "create task",
        "summarize", "find file", "search file", "github", "pulls", "desktop"
    )
    def _matches_automation_verb(d):
        dl = d.lower()
        return any(dl == v or dl.startswith(v + " ") for v in automation_verbs)

    automation_tasks = [d for d in decisions if _matches_automation_verb(d)]
    if automation_tasks:
        # If a task is a bare verb with no target (e.g. "open" with nothing
        # after it), don't hand an empty string to the automation layer --
        # ask what to open/close/play instead of silently failing or denying
        # capability.
        needs_target = {"open", "close", "play", "find file", "search file"}
        bare = [d for d in automation_tasks if d.lower().strip() in needs_target]
        if bare and len(automation_tasks) == len(bare):
            verb = bare[0].lower().strip()
            prompts = {
                "open": "Which file, folder, or application would you like me to open, Sir?",
                "close": "Which application or window would you like me to close, Sir?",
                "play": "What would you like me to play, Sir?",
                "find file": "What is the name of the file you would like me to find, Sir?",
                "search file": "What is the name of the file you would like me to find, Sir?",
            }
            reply = prompts.get(verb, "Could you tell me what you would like me to do, Sir?")
            print(f"\n[{AssistantName}]: {reply}\n")
            ShowTextToScreen(f"{AssistantName} : {reply}")
            Memory.log_turn("assistant", reply)
            SetAssistantStatus("Speaking ... "); TextToSpeech(reply); SetAssistantStatus("Available")
            return

        SetAssistantStatus("Executing Tasks ... ")
        try:
            reply = asyncio.run(automation_instance.TranslateAndExecute(automation_tasks))
        except Exception as exc:
            reply = f"I could not complete that desktop task: {type(exc).__name__}."
        print(f"\n[{AssistantName}]: {reply}\n")
        ShowTextToScreen(f"{AssistantName} : {reply}")
        Memory.log_turn("assistant", reply)
        SetAssistantStatus("Speaking ... "); TextToSpeech(reply); SetAssistantStatus("Available")
        return

    if handled:
        SetAssistantStatus("Available")
        return

    # Current-information and conversational queries use the dedicated search/brain router.
    realtime_tasks = [d for d in decisions if d.startswith("realtime")]
    if realtime_tasks:
        SetAssistantStatus("Searching ... ")
        try:
            reply = RealtimeSearchEngine(query)
        except Exception:
            reply = "I could not retrieve current information just now, Sir."
    else:
        SetAssistantStatus("Thinking ... ")
        try:
            routed = BrainRouter.route_and_answer(query)
            reply = routed.get("answer") or ChatBot(query)
        except Exception:
            reply = ChatBot(query)

    reply = AnswerModifier(reply)
    print(f"[{AssistantName}]: {reply}\n")
    ShowTextToScreen(f"{AssistantName} : {reply}")
    Memory.log_turn("assistant", reply)
    SetAssistantStatus("Speaking ... ")
    TextToSpeech(reply)
    SetAssistantStatus("Available")


_shutdown_event = threading.Event()


def _assistant_worker():
    try:
        InitialExecution()
    except Exception as exc:
        print(f"[Main] Startup warning: {type(exc).__name__}: {exc}")
    while not _shutdown_event.is_set():
        try:
            MainExecution()
            if was_interrupted():
                clear_interrupted()
                SetAssistantStatus("Listening ... ")
        except Exception as exc:
            print(f"[Main] Execution warning: {type(exc).__name__}: {exc}")
            SetAssistantStatus("Recovering ... ")
            time.sleep(0.5)


def main():
    worker = threading.Thread(target=_assistant_worker, daemon=True, name="JarvisAssistantWorker")
    worker.start()
    try:
        GraphicalUserInterface()
    finally:
        _shutdown_event.set()
        try:
            from core.WakeWord import stop_wake_word_listener
            stop_wake_word_listener()
        except Exception:
            pass
        try:
            from core.PresenceSentinel import stop_presence_sentinel
            stop_presence_sentinel()
        except Exception:
            pass
        try:
            from core.FaceRecognition import stop_face_recognition_thread
            stop_face_recognition_thread()
        except Exception:
            pass
        try:
            from core.GestureControl import stop_gesture_listener
            stop_gesture_listener()
        except Exception:
            pass


if __name__ == "__main__":
    main()
