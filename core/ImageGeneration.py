import asyncio
import os
import re
from time import sleep
from PIL import Image, ImageDraw
import requests
from dotenv import dotenv_values, load_dotenv

load_dotenv()

IMAGE_FOLDER = "Data/Images"
os.makedirs(IMAGE_FOLDER, exist_ok=True)

def _get_hf_key():
    env_vars = dotenv_values(".env")
    return env_vars.get("HUGGING_FACE_API_KEY") or env_vars.get("HuggingFaceAPIKey") or os.getenv("HUGGING_FACE_API_KEY")

def _create_placeholder_image(prompt: str, dest_path: str):
    img = Image.new("RGB", (800, 600), color=(15, 23, 42))
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, 780, 580], outline=(56, 189, 248), width=3)
    text = f"JARVIS AI - Generated Image\nPrompt: {prompt}\n(Add Hugging Face API key in .env for full SDXL synthesis)"
    draw.text((50, 260), text, fill=(241, 245, 249))
    img.save(dest_path)

def open_images(image_paths: list):
    for path in image_paths:
        try:
            if os.path.exists(path):
                img = Image.open(path)
                img.show()
                sleep(0.5)
        except Exception as e:
            print(f"[ImageGen] Error opening image {path}: {e}")

def GenerateImages(prompt: str):
    prompt_clean = str(prompt).strip()
    if not prompt_clean:
        return

    safe_prompt = re.sub(r'[^a-zA-Z0-9_]', '_', prompt_clean.replace(" ", "_"))[:30]
    generated_paths = []
    hf_key = _get_hf_key()

    print(f"[ImageGen] Generating images for: '{prompt_clean}'")

    if hf_key and hf_key != "your_hugging_face_api_key_here":
        api_url = "https://api-inference.huggingface.co/models/stabilityai/stable-diffusion-xl-base-1.0"
        headers = {"Authorization": f"Bearer {hf_key}"}
        try:
            for i in range(1, 3):
                payload = {"inputs": prompt_clean, "options": {"wait_for_model": True}}
                resp = requests.post(api_url, headers=headers, json=payload, timeout=60)
                if resp.status_code == 200:
                    out_path = os.path.join(IMAGE_FOLDER, f"{safe_prompt}_{i}.jpg")
                    with open(out_path, "wb") as f:
                        f.write(resp.content)
                    generated_paths.append(out_path)
        except Exception as e:
            print(f"[ImageGen] Hugging Face inference error: {e}")

    if not generated_paths:
        out_path = os.path.join(IMAGE_FOLDER, f"{safe_prompt}_1.jpg")
        _create_placeholder_image(prompt_clean, out_path)
        generated_paths.append(out_path)

    open_images(generated_paths)
    print(f"[ImageGen] Successfully generated {len(generated_paths)} images.")

# Compatibility aliases
generate_images = GenerateImages

if __name__ == "__main__":
    GenerateImages("Iron Man flying over futuristic New York")
