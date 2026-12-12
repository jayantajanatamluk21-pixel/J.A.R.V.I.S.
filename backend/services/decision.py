import re
from typing import List
from backend.services.model import generate_sync

DECISION_PROMPT = """You are the intent-classification engine for J.A.R.V.I.S.
Classify the user's request into one or more supported directives.
Return ONLY comma-separated directives. Do not answer the user and do not invent actions.
Use the exact directive names listed below.

SUPPORTED DIRECTIVES:
- general (query): conversation, explanations, science, history, coding concepts, math, greetings.
- realtime (query): current news, weather, stock prices, live scores, or other time-sensitive facts.
- open (target): open an application, file, or website.
- close (target): close an application, window, or tab.
- play (target): play a song, audio, or video.
- system (command): volume, mute, shutdown, restart, or sleep controls.
- screenshot: capture the desktop screen.
- coding_agent (task): write, debug, execute, or repair code; developer and CLI tasks.
- smart_mode (mode): coding, developer, gaming, focus, study, or pomodoro modes.
- presence_sentinel (query): workstation presence, webcam presence monitoring, and auto-lock security.
- web_agent (query): Amazon product search, flight search, or browser-based web extraction.
- face_recognition (query): webcam face detection/recognition, identify who is in front of the camera, train/register a face, save/capture a face photo or selfie as an image file, and face-recognition status. This is the correct directive for requests such as "save my face", "save my face as a JPG", "take a selfie", "who is there", and "train my face". Never classify these as general.
- gesture_control (query): enable, disable, configure, or check hand-gesture controls.
- smart_home (query): control or check smart lights, plugs, fans, air conditioning, or temperature.
- vision (query): inspect or describe the user's desktop screen.
- system_health: system diagnostics, hardware status, battery, CPU, RAM, or disk health.
- daily_briefing: daily or morning system briefing.
- save_note (text): store a user note or memory when explicitly requested.
- ask_vault (query): search the user's private knowledge vault.
- content (topic): generate a document, application, letter, or essay.
- google search (topic): explicit Google search request.
- youtube search (topic): explicit YouTube search request.
- find file (name): locate a file on the computer.
- call_responder (query): listen to Google Meet or call audio, auto-reply in calls/meetings, stop call auto-reply, or answer WhatsApp calls.
- exit: close or shut down J.A.R.V.I.S itself.

disambiguation rules:
- "Who is Albert Einstein?" is general; "Who is in front of the camera?" is face_recognition.
- A request to save/capture the user's face or photo is face_recognition, not save_note or general.
- A request to lock the workstation is presence_sentinel; shutting down the PC is system.
- If a request contains multiple independent actions, return one directive for each action in the order requested.
- Do not claim that a camera image, file, or action has been saved or completed. Classification only chooses the handler.

EXAMPLES:
Query: "open chrome and play starboy" -> open chrome, play starboy
Query: "YouTube, open an app named YouTube" -> open youtube
Query: "can you open notepad for me" -> open notepad
Query: "launch calculator" -> open calculator
Query: "who is albert einstein" -> general who is albert einstein
Query: "what is today's stock price of apple" -> realtime what is today's stock price of apple
Query: "write a python script to sort files and run it" -> coding_agent write a python script to sort files and run it
Query: "jarvis gaming mode" -> smart_mode gaming mode
Query: "search amazon for wireless mouse under 1000" -> web_agent search amazon for wireless mouse under 1000
Query: "enable auto lock" -> presence_sentinel enable auto lock
Query: "who is in front of you" -> face_recognition who is in front of you
Query: "save my face" -> face_recognition save my face
Query: "save my face as a jpg" -> face_recognition save my face as a jpg
Query: "take a selfie" -> face_recognition take a selfie
Query: "goodbye jarvis" -> exit

DIRECTIVES:"""


def _rule_based_fallback(prompt: str) -> str:
    p = prompt.strip().lower()
    # Normalize prefixes like "jarvis, ...", "hey jarvis, ...", "can you ...", "could you ...", "please ..."
    p_clean = re.sub(r"^(?:hey |hello )?(?:jarvis|assistant)[,\s]*", "", p).strip()
    p_clean = re.sub(r"^(?:can you|could you|would you|will you|please)[,\s]*", "", p_clean).strip()
    p_clean = re.sub(r"[,\s]+(?:for me|please)[.!?]*$", "", p_clean).strip()
    p_clean_nopunct = p_clean.rstrip(".,!?;:").strip()

    # Application shutdown / exit
    if any(p_clean == w or p_clean.startswith(w) for w in ["exit jarvis", "close jarvis", "quit jarvis", "goodbye", "bye", "shutdown jarvis"]):
        return "exit"
    if p_clean in ["exit", "quit", "close your application", "close the application", "jarvis close"]:
        return "exit"
    if p_clean == "close":
        return "exit"

    # PC Power Controls
    if any(w in p_clean for w in ["shutdown my pc", "shutdown pc", "shut down my pc", "shut down pc", "shutdown computer", "shut down computer", "turn off pc", "turn off my pc", "turn off computer", "shutdown my computer", "power off"]):
        return "system shutdown"
    if any(w in p_clean for w in ["restart my pc", "restart pc", "reboot pc", "restart computer", "reboot computer"]):
        return "system restart"
    if any(w in p_clean for w in ["sleep my pc", "sleep pc", "sleep computer", "hibernate pc"]):
        return "system sleep"

    # Vision & Screen QA (must run BEFORE face_phrases because "what can you see"
    # is a substring of "what can you see on my screen")
    if any(w in p_clean for w in [
        "what is on my screen", "what's on my screen", "what can you see on my screen",
        "what do you see on my screen", "explain my screen", "look at my screen",
        "describe my screen", "analyze my screen", "analyse my screen", "see on my screen",
    ]):
        return "vision " + prompt

    # Face Recognition & camera capture. Keep this ahead of generic open/close,
    # save-note and question-word handling so short phrases never fall through.
    face_phrases = (
        "who is in front", "who's in front", "who is there", "who's there",
        "who do you see", "who can you see", "who is looking at", "can you see me",
        "enable face recognition", "start face recognition", "activate face recognition",
        "turn on face recognition", "disable face recognition", "stop face recognition",
        "deactivate face recognition", "turn off face recognition", "face recognition status",
        "facial recognition status", "recognize face", "recognise face", "recognize me",
        "recognise me", "train my face", "train face", "learn my face", "remember my face",
        "register my face", "face status", "camera status", "detect faces", "detect face",
        "detect objects", "what can you see", "capture my face", "save my face",
        "save face", "save my photo", "save a photo of my face",
        "save a picture of me", "save my picture", "take a photo of my face",
        "take my photo", "take a selfie", "capture a selfie", "take a picture of me",
        "save my face as a jpg", "save my face in jpg", "save my face as jpg",
        "save my face as jpeg", "save my face in jpeg", "take a picture of my face",
    )
    if any(phrase in p_clean for phrase in face_phrases):
        return "face_recognition " + prompt
    if p_clean in {"face recognition", "facial recognition", "object detection"}:
        return "general " + prompt

    # Additional natural-language patterns where the verb and subject may be reversed.
    if re.search(r"\b(?:save|store|capture|take|snap|photograph)\b.*\b(?:my face|my photo|a selfie|a picture of me)\b", p_clean):
        return "face_recognition " + prompt
    if re.search(r"\b(?:photo|picture|selfie)\b.*\b(?:of me|of my face)\b", p_clean):
        return "face_recognition " + prompt

    # Desktop & Tab Controls
    if any(p_clean == w or p_clean.startswith(w) for w in ["maximize window", "maximize active window", "maximize"]):
        return "desktop maximize window"
    if any(p_clean == w or p_clean.startswith(w) for w in ["minimize window", "minimize active window"]):
        return "desktop minimize window"
    if any(p_clean == w or p_clean.startswith(w) for w in ["restore window", "unmaximize"]):
        return "desktop restore window"
    if any(p_clean == w or p_clean.startswith(w) for w in ["snap left", "snap window left", "tile left"]):
        return "desktop snap left"
    if any(p_clean == w or p_clean.startswith(w) for w in ["snap right", "snap window right", "tile right"]):
        return "desktop snap right"
    if any(p_clean == w or p_clean.startswith(w) for w in ["empty recycle bin", "clean recycle bin", "clear recycle bin"]):
        return "desktop empty recycle bin"
    if any(p_clean == w or p_clean.startswith(w) for w in ["close tab", "close the tab", "close current tab"]):
        return "desktop close tab"
    if any(p_clean == w or p_clean.startswith(w) for w in ["new tab", "open new tab"]):
        return "desktop new tab"
    if any(p_clean == w or p_clean.startswith(w) for w in ["list windows", "list open windows", "open windows"]):
        return "desktop list windows"
    if re.search(r"\b(brightness)\b", p_clean):
        return "system " + p_clean

    # Smart Close commands (e.g. "only close the youtube", "close idle", "close notepad", "close file test.py")
    if p_clean.startswith("only close ") or p_clean.startswith("close only ") or p_clean.startswith("close "):
        target = re.sub(r"^(?:only close|close only|close)(?: the)?\s*", "", p_clean).strip()
        if target:
            return f"close {target}"

    # Smart Open commands (e.g. "open test.py in notepad", "open main.py in idle", "open chrome")
    if p_clean_nopunct.startswith("open ") and not re.search(r"\b(?:and|then)\b", p_clean_nopunct):
        return p_clean_nopunct

    # Smart Modes
    if any(w in p for w in ["coding mode", "developer mode", "dev mode", "gaming mode", "game mode", "focus mode", "study mode", "pomodoro", "stop mode", "deactivate mode"]):
        return "smart_mode " + prompt

    # Presence Sentinel & Workstation Lock
    if any(w in p for w in ["auto lock", "lock workstation", "lock computer", "lock pc", "lock screen", "presence status", "presence detection"]):
        return "presence_sentinel " + prompt

    # Autonomous Web Agent & Data Gathering
    if any(w in p for w in [
        "search amazon", "find on amazon", "amazon for",
        "flights from", "flight from", "flights to", "cheapest flight",
        "gather data", "collect data", "fetch data", "extract data", "scrape ",
        "find data", "get data", "http://", "https://",
    ]) or p_clean.startswith("research "):
        return "web_agent " + prompt

    # Smart Home / IoT Control
    if any(w in p for w in ["turn on lights", "turn off lights", "dim lights", "turn on the lights", "turn off the lights", "smart home", "desk lamp", "set lights", "home status", "smart plugs", "smart plug", "turn on fan", "turn off fan", "turn on ac", "turn off ac", "set temperature"]):
        return "smart_home " + prompt

    # Gesture Control
    if any(w in p for w in ["gesture control", "enable gestures", "disable gestures", "gesture status", "what gestures"]):
        return "gesture_control " + prompt

    # Autonomous Coding Agent & CLI Co-Pilot
    if any(w in p for w in ["write script", "write code", "generate script", "generate code", "organize downloads", "organize my downloads", "undo my last commit", "what git command", "what command to", "run script"]):
        return "coding_agent " + prompt

    # Google Meet & Live Call Auto-Responder + WhatsApp Call Answer
    if any(w in p_clean for w in [
        "google meet", "listen to my call", "listen to call", "listen call",
        "call auto reply", "auto reply in call", "answer call", "answer my call",
        "answer whatsapp call", "stop listening to call", "stop call", "call status",
        "meeting summary", "join meeting audio"
    ]):
        return "call_responder " + prompt

    # Vision & Screen QA
    if any(w in p for w in ["what is on my screen", "explain my screen", "look at my screen", "describe my screen", "what's on my screen", "analyze my screen"]):
        return "vision " + prompt

    # System Health & Briefing
    if any(w in p for w in ["system health", "system diagnostics", "pc health", "hardware status", "battery status", "battery state", "battery level", "battery percentage", "battery"]):
        return "system_health"
    if any(w in p for w in ["daily briefing", "morning briefing", "give me a briefing", "briefing"]):
        return "daily_briefing"

    # Vault Notes
    if p.startswith("remember that ") or p.startswith("save note "):
        return "save_note " + prompt
    if any(p.startswith(w) for w in ["search vault ", "search notes for ", "ask vault ", "check notes for "]):
        return "ask_vault " + prompt

    # System Controls & Media
    if any(w in p for w in ["screenshot", "capture screen", "take screenshot"]):
        return "screenshot"
    if p.startswith("open "):
        return p
    if p.startswith("close "):
        return p
    if p.startswith("play "):
        return p
    if any(p.startswith(w) for w in ["mute", "unmute", "volume up", "volume down"]) or re.search(r"\bvolume\s+(?:to\s+)?\d+\b", p):
        return "system " + p

    # Content & Search
    if any(w in p for w in ["write application", "write an application", "write email", "write essay", "write a letter"]):
        return "content " + prompt
    if any(w in p for w in ["google search", "search google for"]):
        return "google search " + re.sub(r"^(google search for|google search|search google for)\s*", "", p)
    if any(w in p for w in ["youtube search", "search youtube for"]):
        return "youtube search " + re.sub(r"^(youtube search for|youtube search|search youtube for)\s*", "", p)
    if any(p.startswith(w) for w in ["find file", "search file", "locate file"]):
        return "find file " + re.sub(r"^(find file|search file|locate file)\s*", "", p)
    if any(w in p for w in ["today's news", "stock price", "current weather", "live score", "latest news"]):
        return "realtime " + prompt
    if re.match(r"^(?:search for|look up|find info(?:rmation)? (?:on|about)|search the web for)\s+", p_clean):
        return "realtime " + prompt

    # Common question words & greetings are always general questions
    question_triggers = [
        "who ", "what ", "where ", "when ", "why ", "which ", "how ",
        "is ", "are ", "tell me ", "explain ",
        "hello", "hi ", "hey "
    ]
    if any(p_clean.startswith(w) or p_clean == w.strip() for w in question_triggers):
        return "general " + prompt

    return "general " + prompt


def _clean_directive(directive: str) -> str:
    d = directive.strip().strip("`*\"'")
    if d.startswith("(") and d.endswith(")"):
        d = d[1:-1].strip()

    multi_words = [
        "google search", "youtube search", "generate image",
        "find file", "search file", "create task", "capture screen"
    ]
    for mw in multi_words:
        if d.lower().startswith(mw):
            arg = d[len(mw):].strip().strip("()")
            return f"{mw} {arg}".strip()

    parts = d.split(maxsplit=1)
    if not parts:
        return ""
    cmd = parts[0].lower().strip()
    arg = parts[1].strip().strip("()") if len(parts) > 1 else ""
    return f"{cmd} {arg}".strip()


def decide_intent(prompt: str) -> List[str]:
    """
    Classify incoming user query using fast rules and Ollama/Groq fallback.
    Returns normalized list of directives, e.g. ['open chrome', 'play afsanay']
    """
    clean_p = prompt.strip()
    if not clean_p:
        return ["general "]

    # 1. Quick heuristic bypass for common exact matches (0ms latency)
    heuristic = _rule_based_fallback(clean_p)
    if heuristic != f"general {clean_p}":
        return [_clean_directive(heuristic)]

    # If it's recognized as a general question by rule
    p_lower = clean_p.lower()
    if any(p_lower.startswith(w) for w in ["who ", "what ", "where ", "when ", "why ", "which ", "how ", "is ", "are ", "tell me ", "explain ", "hello", "hi"]):
        return [f"general {clean_p}"]

    # 2. Use local Ollama / Groq model
    try:
        messages = [
            {"role": "system", "content": DECISION_PROMPT},
            {"role": "user", "content": clean_p}
        ]
        raw_output, _, _ = generate_sync(messages, temperature=0.1)
        raw_output = raw_output.split("\n")[0].strip()
    except Exception:
        raw_output = heuristic

    valid_verbs = [
        "open", "close", "play", "system", "content", "realtime", "screenshot",
        "google search", "youtube search", "find file", "search file", "exit",
        "general", "task", "generate image", "github", "pulls",
        "vision", "system_health", "daily_briefing", "save_note", "ask_vault",
        "coding_agent", "smart_mode", "presence_sentinel", "web_agent",
        "smart_home", "face_recognition", "gesture_control", "call_responder"
    ]

    raw_items = [i.strip() for i in raw_output.split(",") if i.strip()]
    normalized = []
    for item in raw_items:
        clean = _clean_directive(item)
        if clean:
            if any(clean.lower().startswith(v) for v in valid_verbs):
                if clean == "general":
                    clean = f"general {clean_p}"
                elif clean == "realtime":
                    clean = f"realtime {clean_p}"
                elif clean == "system":
                    clean = f"system {clean_p}"
                normalized.append(clean)

    return normalized if normalized else [f"general {clean_p}"]


# Backward compatibility alias
FirstLayerDMM = decide_intent
FirstlayerDMM = decide_intent
