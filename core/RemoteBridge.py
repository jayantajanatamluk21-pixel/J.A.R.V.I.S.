"""
RemoteBridge.py
---------------
Mobile Remote Control Gateway for J.A.R.V.I.S via Telegram.
Allows the user to control their PC, check health, capture screenshots,
and execute commands from their smartphone.
"""

import os
import time
import threading
import requests
from dotenv import dotenv_values, load_dotenv

load_dotenv()
env_vars = dotenv_values(".env")

BOT_TOKEN = env_vars.get("TELEGRAM_BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN")
ALLOWED_CHAT_ID = env_vars.get("TELEGRAM_CHAT_ID") or os.getenv("TELEGRAM_CHAT_ID")

BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}" if BOT_TOKEN else ""


def send_message(text: str, chat_id: str = ""):
    if not BOT_TOKEN:
        return
    cid = chat_id or ALLOWED_CHAT_ID
    if not cid:
        return
    try:
        requests.post(f"{BASE_URL}/sendMessage", json={"chat_id": cid, "text": text}, timeout=5)
    except Exception as e:
        print(f"[RemoteBridge] Send error: {e}")


def send_photo(photo_path: str, caption: str = "", chat_id: str = ""):
    if not BOT_TOKEN or not os.path.exists(photo_path):
        return
    cid = chat_id or ALLOWED_CHAT_ID
    if not cid:
        return
    try:
        with open(photo_path, "rb") as f:
            requests.post(
                f"{BASE_URL}/sendPhoto",
                data={"chat_id": cid, "caption": caption},
                files={"photo": f},
                timeout=10
            )
    except Exception as e:
        print(f"[RemoteBridge] Photo send error: {e}")


def handle_remote_command(command_text: str) -> str:
    """Dispatches a command received from mobile phone."""
    cmd = command_text.strip()
    cmd_lower = cmd.lower()

    if cmd_lower in ("/start", "/help"):
        return (
            "🤖 J.A.R.V.I.S Mobile Uplink Active, Sir.\n\n"
            "Commands:\n"
            "• /status - Live CPU, RAM, & Battery diagnostics\n"
            "• /lock - Lock workstation immediately\n"
            "• /screenshot - Capture & receive live desktop screenshot\n"
            "• /cmd <query> - Execute any JARVIS command on your PC\n"
        )

    if cmd_lower == "/status":
        from core.SystemGuardian import get_system_health_report
        return get_system_health_report()

    if cmd_lower == "/lock":
        import ctypes
        ctypes.windll.user32.LockWorkStation()
        return "Workstation locked successfully, Sir."

    if cmd_lower == "/screenshot":
        from core.Vision import capture_current_screen
        path = capture_current_screen()
        send_photo(path, caption="Live Desktop Capture, Sir.")
        return "Screenshot dispatched to your device."

    if cmd_lower.startswith("/cmd "):
        sub_query = cmd[5:].strip()
        from core.Chatbot import ChatBot
        return ChatBot(sub_query)

    return f"Received: '{cmd}'. Send /help for available remote protocols."


def start_remote_bridge():
    """Starts polling loop if TELEGRAM_BOT_TOKEN is configured."""
    if not BOT_TOKEN or "your_" in BOT_TOKEN:
        return None

    def _poll_loop():
        print("[RemoteBridge] Telegram mobile companion gateway active.")
        last_update_id = 0
        while True:
            try:
                url = f"{BASE_URL}/getUpdates?offset={last_update_id + 1}&timeout=15"
                r = requests.get(url, timeout=20)
                if r.status_code == 200:
                    data = r.json()
                    for update in data.get("result", []):
                        last_update_id = update["update_id"]
                        msg = update.get("message", {})
                        chat_id = str(msg.get("chat", {}).get("id", ""))
                        text = msg.get("text", "")

                        # Security check: if ALLOWED_CHAT_ID is set, reject unauthorized senders
                        if ALLOWED_CHAT_ID and chat_id != str(ALLOWED_CHAT_ID):
                            continue

                        if text:
                            reply = handle_remote_command(text)
                            if reply:
                                send_message(reply, chat_id=chat_id)
            except Exception:
                time.sleep(3)
            time.sleep(1)

    t = threading.Thread(target=_poll_loop, daemon=True)
    t.start()
    return t


if __name__ == "__main__":
    print("Remote bridge helper ready.")
