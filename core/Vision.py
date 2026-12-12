"""
Vision.py
---------
Multimodal visual intelligence for J.A.R.V.I.S:
1. Screen Capture & QA: Analyzes what is currently on the user's screen.
2. Error & Code Inspection: Diagnoses code, compiler errors, or terminal outputs.
"""

import os
import base64
import datetime
from PIL import Image
import pyautogui
from dotenv import dotenv_values, load_dotenv

from backend.config import settings
from backend.services.model import generate_sync, ensure_ollama_running

load_dotenv()
env_vars = dotenv_values(".env")

Username = settings.user_name
AssistantName = settings.assistant_name


def capture_current_screen() -> str:
    """Takes a screenshot of the display using robust PyQt5 / PIL grab."""
    try:
        from core.SystemPermissions import CaptureScreen
        path = CaptureScreen(open_after=False)
        if path and os.path.exists(path):
            return path
    except Exception as e:
        print(f"[Vision] Capture exception: {e}")

    # Fallback placeholder if headless
    os.makedirs("data/Screenshots", exist_ok=True)
    fallback_path = os.path.abspath("data/Screenshots/screen_active.png")
    if not os.path.exists(fallback_path):
        from PIL import Image
        img = Image.new("RGB", (800, 600), color=(30, 30, 30))
        img.save(fallback_path)
    return fallback_path


def analyze_screen_with_groq(image_path: str, prompt: str = "Explain what is on my screen") -> str:
    """Analyze screenshot using Groq Vision API if key available."""
    groq_key = os.getenv("GROQ_API_KEY")
    if not groq_key or "your_" in groq_key:
        return ""

    try:
        from groq import Groq
        client = Groq(api_key=groq_key)

        with open(image_path, "rb") as img_file:
            base64_image = base64.b64encode(img_file.read()).decode('utf-8')

        # Use Groq's multimodal model
        messages = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": f"You are {AssistantName}, an intelligent desktop AI assistant. Address the user as 'Sir'. {prompt}"
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{base64_image}"
                        }
                    }
                ]
            }
        ]
        # Try modern Groq multimodal vision models
        vision_model = "llama-3.2-11b-vision-preview"
        completion = client.chat.completions.create(
            model=vision_model,
            messages=messages,
            max_tokens=300
        )
        return completion.choices[0].message.content.strip()
    except Exception as e:
        try:
            # Fallback vision model on Groq
            completion = client.chat.completions.create(
                model="llama-3.2-90b-vision-preview",
                messages=messages,
                max_tokens=300
            )
            return completion.choices[0].message.content.strip()
        except Exception:
            pass
        print(f"[Vision] Groq vision notice: {e}")
        return ""


def analyze_screen_with_ollama(image_path: str, prompt: str = "Explain what is on my screen") -> str:
    """Analyzes the freshly captured screen with a local Ollama vision model."""
    model = os.getenv("OLLAMA_VISION_MODEL", "qwen2.5vl:3b").strip()
    if not model or not ensure_ollama_running():
        return ""

    try:
        import ollama

        client = ollama.Client(host=settings.ollama_base_url)
        response = client.chat(
            model=model,
            messages=[{
                "role": "user",
                "content": (
                    f"You are {AssistantName}, an on-device desktop vision assistant. "
                    f"Describe only what is visible and follow this request: {prompt}"
                ),
                "images": [image_path],
            }],
        )
        message = response.get("message") if isinstance(response, dict) else response.message
        content = message.get("content", "") if isinstance(message, dict) else getattr(message, "content", "")
        return (content or "").strip()
    except Exception as e:
        print(f"[Vision] Local Ollama vision notice ({model}): {e}")
        return ""


def DescribeScreen(user_prompt: str = "") -> str:
    """Captures the active screen and provides an intelligent summary."""
    img_path = capture_current_screen()
    print(f"[Vision] Screenshot captured at: {img_path}")

    # 1. Keep screen analysis on-device when a local vision model is available.
    desc = analyze_screen_with_ollama(
        img_path,
        user_prompt or "Describe what you see on my screen concisely.",
    )
    if desc:
        return desc

    # 2. Optional cloud vision fallback.
    desc = analyze_screen_with_groq(img_path, user_prompt or "Describe what you see on my screen concisely.")
    if desc:
        return desc

    # 3. Informative local fallback.
    try:
        import pygetwindow as gw
        active_win = gw.getActiveWindow()
        win_title = active_win.title if active_win else "Desktop"
        return (
            f"Sir, I have captured your current screen and saved it to {os.path.basename(img_path)}. "
            f"Your active foreground application appears to be '{win_title}'."
        )
    except Exception:
        return f"Sir, I have captured your screen and saved it to {os.path.basename(img_path)}."


if __name__ == "__main__":
    print("Testing Screen Analysis...")
    print(DescribeScreen("What application is open?"))
