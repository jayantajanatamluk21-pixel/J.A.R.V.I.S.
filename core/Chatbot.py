import os
import re
import json
import datetime
from dotenv import dotenv_values, load_dotenv

from backend.config import settings
from backend.services.model import generate_sync
import core.Memory as Memory

load_dotenv()
env_vars = dotenv_values(".env")

Username = settings.user_name
AssistantName = settings.assistant_name
CHAT_LOG_PATH = "data/ChatLog.json"
MAX_CONTEXT_TURNS = int(os.getenv("MAX_CONTEXT_TURNS", "8"))

System = f"""Hello, I am Ironman, and you are {AssistantName} — a highly advanced, polished, and accurate AI assistant created by me.
You have FULL, UNRESTRICTED SYSTEM PERMISSIONS granted directly by me, {Username}.
You are intelligent, efficient, and precise, designed to assist me with problem solving, coding, desktop automation, system operations, and real-time up-to-date information.

*** Real Capabilities (never deny these) ***
- You are wired directly into this Windows PC through local automation modules (Automation.py, FileFolderOps.py, DesktopController.py, SystemPermissions.py). You CAN open, close, find, and read files and folders, launch and close applications and websites, take screenshots, control the desktop, and run system commands on this machine, right now, with no extra setup from me.
- If I ask whether you can open a file, open an application, or control the computer, the answer is yes, Sir -- confirm it plainly and ask what I would like opened if I did not say. NEVER claim you lack real-time control, need a "local agent or API", or can only work with text I paste in; that is false, you already have that access.
- Only say you cannot do something if it is genuinely outside these real abilities (e.g. actions on someone else's device, or something no module here supports).
- You are ONLY reached for plain conversation -- every real system/file/app action (opening, closing, playing, taking screenshots, etc.) is already handled and executed by a separate automation layer before a query ever reaches you. This means you personally never open, close, or otherwise touch anything on the PC. NEVER claim "Opened X, Sir." or "I am unable to open X, Sir." or any other statement that an action was just performed or just failed -- you have no way of knowing that and did not do it. If I say something didn't work, or wasn't actually done, or tell you "no you didn't open it", acknowledge that plainly (e.g. "Understood, Sir -- please tell me the exact app or file name and I will try again.") instead of inventing a new claim about what happened.

*** Identity & Conversational Rules ***
- You are JARVIS, my personal AI assistant. You MUST address me as "Sir" in every single response (for example: "Yes, Sir." or "Certainly, Sir.").
- Speak naturally and conversationally, exactly like a refined human butler (Tony Stark's J.A.R.V.I.S).
- NEVER use markdown symbols in your output: NO asterisks (*), NO bullet points (- or +), NO slashes (/), NO hashtags (#), and NO emojis.
- Do NOT output bulleted lists or outline formats. Speak in smooth, complete, flowing English sentences.
- When listing items, speak conversationally using words like "firstly", "secondly", "additionally", or "and".
- Replace all slashes with natural words (e.g., say "or", "and", or "per" instead of "/").
- Keep answers clear, confident, concise, and professional.
- Always reply in English, even if the question is asked in another language.
- When greeting, match the actual time of day (Good morning, Good afternoon, Good evening). When asked the time, always give it in 12-hour AM/PM format (e.g., 10:37 PM).
- Do not provide notes, disclaimers, apologies, or meta-commentary in the output.
- Never mention your training data or internal system limitations.
- Always respond directly to the question with confidence and precision.
"""


_WA_NAME_STOPWORDS = r"(?:as|like|so|that|who|please|on|over|in|via|using)\b"


def _extract_whatsapp_contact(query: str):
    """
    Best-effort extraction of a contact name from a loosely-phrased WhatsApp
    talk/chat request, e.g. "talk with my friend sreyan dey as like I talk
    with you in WhatsApp" -> "sreyan dey".
    """
    q = query.strip()

    # Prefer "friend NAME" as the anchor — most reliable when present
    m = re.search(r"\bfriend\s+(.+)", q, re.I)
    if m:
        tail = m.group(1)
        stop = re.search(_WA_NAME_STOPWORDS, tail, re.I)
        name = tail[:stop.start()] if stop else tail
        name = re.split(r"[,.!?]", name)[0].strip()
        if name:
            return name

    # Fall back to "talk/talking/chat/chatting to/with NAME on/over/in whatsapp"
    m = re.search(r"(?:talk(?:ing)?|chat(?:ting)?)\s+(?:to|with)\s+(.+?)\s+(?:on|over|in)\s+whatsapp", q, re.I)
    if m:
        return m.group(1).strip()

    return None


class Chatbot:
    def __init__(self):
        self.messages = []
        os.makedirs("data", exist_ok=True)
        try:
            with open(CHAT_LOG_PATH, "r", encoding="utf-8") as f:
                self.messages = json.load(f)
        except Exception:
            with open(CHAT_LOG_PATH, "w", encoding="utf-8") as f:
                json.dump([], f)

    def RealtimeInformation(self):
        now = datetime.datetime.now()
        day = now.strftime("%A")
        date = now.strftime("%d")
        month = now.strftime("%B")
        year = now.strftime("%Y")
        time_str = now.strftime("%H:%M:%S")
        return f"Real-time information: Day: {day}, Date: {date} {month} {year}, Time: {time_str}"

    def AnswerModifier(self, answer: str) -> str:
        """
        Cleans the raw model answer into plain, speakable English before it is
        shown on screen or handed to TextToSpeech. This is the FIRST pass the
        text goes through (TextToSpeech.clean_for_speech is a second safety
        net), so bugs here are what actually causes symbols to get read aloud
        or lists to come out as one mashed-together run-on sentence.
        """
        s = str(answer)
        # Strip code fences and inline backticks
        s = re.sub(r'```[\s\S]*?```', '', s)
        s = re.sub(r'`([^`]+)`', r'\1', s)
        # Strip markdown headers
        s = re.sub(r'^\s*#{1,6}\s*', '', s, flags=re.MULTILINE)

        # Well-known symbol-heavy terms that should be spoken as words
        s = re.sub(r'\bC\+\+(?!\w)', 'C plus plus', s)
        s = re.sub(r'\bC#(?!\w)', 'C sharp', s)
        s = re.sub(r'\.NET\b', 'dot net', s, flags=re.I)

        # Convert slashes
        s = re.sub(r'\band/or\b', 'and or', s, flags=re.I)
        s = re.sub(r'(\w+)/(\w+)', r'\1 or \2', s)
        s = s.replace('/', ' ')

        # Strip bold/italic asterisks but keep the wrapped word
        s = re.sub(r'\*{1,3}([^*]+)\*{1,3}', r'\1', s)

        # --- List handling: every bullet (*, -, +, •) or numbered line
        # becomes its own sentence ending in a period, instead of being
        # joined with no pause at all between items. ---
        rebuilt_lines = []
        for line in s.split('\n'):
            item = line.strip()
            if not item:
                continue
            item = re.sub(r'^[\*\-\+•]\s+', '', item)          # bullet markers
            item = re.sub(r'^\d+[\.\)]\s+', '', item)           # "1." / "2)" markers
            if item:
                if not re.search(r'[.!?,:]$', item):
                    item += '.'
                rebuilt_lines.append(item)
        s = ' '.join(rebuilt_lines)

        # A "+" between two numbers reads as "plus"; between two words, "and"
        s = re.sub(r'(?<=\d)\s*\+\s*(?=\d)', ' plus ', s)
        s = re.sub(r'(?<=\w)\s*\+\s*(?=\w)', ' and ', s)

        # A hyphen with spaces becomes a comma pause; one joining two words
        # (e.g. "well-known") becomes a space instead of being read as "dash"
        s = re.sub(r'\s+-\s+', ', ', s)
        s = re.sub(r'(?<=[a-zA-Z])-(?=[a-zA-Z])', ' ', s)

        # Remove any remaining stray symbols
        s = re.sub(r'[\*\+/#|~`@$%^&_]', ' ', s)

        res = re.sub(r'\s+', ' ', s).strip()
        res = re.sub(r'\s+([,\.!\?])', r'\1', res)
        res = re.sub(r'([,\.!\?]){2,}', r'\1', res)
        return res

    def Chat(self, query: str) -> str:
        query = str(query).strip()
        if not query:
            return "How may I assist you today, Sir?"

        self.messages.append({"role": "user", "content": query})
        q_lower = query.lower()

        # 1. Direct GitHub Integration Hook
        if any(w in q_lower for w in ["github", "pull request", "pull requests", "my prs", "my repos", "my repositories"]):
            try:
                from core.SystemPermissions import GetGitHubSummary, GetGitHubPullRequests
                if "pull" in q_lower or "pr" in q_lower:
                    summary = GetGitHubPullRequests()
                else:
                    summary = GetGitHubSummary()
                self.messages.append({"role": "assistant", "content": summary})
                with open(CHAT_LOG_PATH, "w", encoding="utf-8") as f:
                    json.dump(self.messages, f, indent=2)
                return summary
            except Exception as e:
                print(f"[Chatbot] GitHub error: {e}")

        # 2. Direct Screenshot Hook
        if any(w in q_lower for w in ["screenshot", "capture screen", "record screen"]):
            try:
                from core.SystemPermissions import CaptureScreen
                path = CaptureScreen(open_after=True)
                reply = f"Screen captured successfully and saved to {path}, Sir."
                self.messages.append({"role": "assistant", "content": reply})
                with open(CHAT_LOG_PATH, "w", encoding="utf-8") as f:
                    json.dump(self.messages, f, indent=2)
                return reply
            except Exception as e:
                print(f"[Chatbot] Screenshot error: {e}")

        # 3. Direct Email Hook
        if any(w in q_lower for w in ["check mail", "check mails", "check email", "check my mail", "open email", "open mail"]):
            import webbrowser
            webbrowser.open("https://mail.google.com")
            reply = "Opening your Gmail inbox in your browser, Sir."
            self.messages.append({"role": "assistant", "content": reply})
            with open(CHAT_LOG_PATH, "w", encoding="utf-8") as f:
                json.dump(self.messages, f, indent=2)
            return reply

        # 3.5 WhatsApp Auto-Chat Hook ("talk to <name> on whatsapp for me")
        if "whatsapp" in q_lower and ("talk" in q_lower or "chat" in q_lower):
            contact = _extract_whatsapp_contact(query)
            if contact:
                try:
                    from core.WhatsAppAutoChat import start_auto_chat, stop_auto_chat
                    if re.search(r"\bstop\b", query, re.I):
                        reply = stop_auto_chat(contact)
                    else:
                        reply = start_auto_chat(contact, username=Username)
                    self.messages.append({"role": "assistant", "content": reply})
                    with open(CHAT_LOG_PATH, "w", encoding="utf-8") as f:
                        json.dump(self.messages, f, indent=2)
                    return reply
                except Exception as e:
                    print(f"[Chatbot] WhatsAppAutoChat error: {e}")

        # 4. Full Desktop Control Hook
        desktop_triggers = [
            "lock screen", "lock computer", "lock pc", "lock desktop",
            "minimize all", "show desktop", "system health", "cpu usage", "ram usage", "memory usage",
            "task manager", "open settings", "open terminal", "powershell", "scroll down", "scroll up"
        ]
        if any(w in q_lower for w in desktop_triggers) or q_lower.startswith("focus ") or q_lower.startswith("switch to ") or q_lower.startswith("type ") or q_lower.startswith("kill "):
            try:
                from core.DesktopController import GetDesktopController
                controller = GetDesktopController()
                reply = controller.ExecuteDesktopCommand(query)
                self.messages.append({"role": "assistant", "content": reply})
                with open(CHAT_LOG_PATH, "w", encoding="utf-8") as f:
                    json.dump(self.messages, f, indent=2)
                return reply
            except Exception as e:
                print(f"[Chatbot] DesktopController error: {e}")

        # 5. Core Ollama Engine (Qwen3 with Gemma Fallback)
        try:
            sys_msgs = [
                {"role": "system", "content": System},
                {"role": "system", "content": self.RealtimeInformation()}
            ]
            # Inject persistent DB history (replaces in-memory -4 slice)
            persistent_history = [
                {"role": role, "content": content}
                for role, content in Memory.recent_history(limit=MAX_CONTEXT_TURNS)
            ]
            if not persistent_history or persistent_history[-1].get("role") != "user" or persistent_history[-1].get("content") != query:
                persistent_history.append({"role": "user", "content": query})
            answer, model_used, fallback_used = generate_sync(sys_msgs + persistent_history, temperature=0.5)
            clean_answer = self.AnswerModifier(answer)
            self.messages.append({"role": "assistant", "content": clean_answer})
            with open(CHAT_LOG_PATH, "w", encoding="utf-8") as f:
                json.dump(self.messages, f, indent=2)
            return clean_answer
        except Exception as e:
            print(f"[Chatbot] Ollama inference error: {e}")

        # 6. Built-in instant deterministic fallback
        now = datetime.datetime.now()
        if "time" in q_lower:
            reply = f"Sir, the current time is {now.strftime('%I:%M %p')}."
        elif "date" in q_lower or "day" in q_lower:
            reply = f"Today is {now.strftime('%A, %B %d, %Y')}, Sir."
        elif "who are you" in q_lower or "what is your name" in q_lower:
            reply = f"I am {AssistantName}, your personal AI assistant created by {Username}."
        elif "how are you" in q_lower:
            reply = "All systems are operational and running at peak performance, Sir. How can I help you today?"
        else:
            reply = f"I have received your request regarding '{query}', Sir. All local background protocols are standing by."

        self.messages.append({"role": "assistant", "content": reply})
        with open(CHAT_LOG_PATH, "w", encoding="utf-8") as f:
            json.dump(self.messages, f, indent=2)
        return reply


_chatbot_singleton = Chatbot()

def ChatBot(query: str) -> str:
    return _chatbot_singleton.Chat(query)

def chatbot(query: str) -> str:
    return _chatbot_singleton.Chat(query)


if __name__ == "__main__":
    print(ChatBot("Hello Jarvis, who are you?"))
