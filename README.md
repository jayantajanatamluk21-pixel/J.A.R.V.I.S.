# J.A.R.V.I.S 🤖

A personal, local-first AI desktop assistant — PyQt5 HUD on the front end, local
Ollama models + optional cloud APIs on the back end. Voice in, voice out, vision,
automation, and a FastAPI server you can hit from anywhere on your LAN.

> Patch history / past fixes: see [PATCH_NOTES.md](PATCH_NOTES.md).
> Pushing this to GitHub? Read [GIT_GUIDE.md](GIT_GUIDE.md) first — it explains
> exactly what **not** to upload.

---

## Table of contents

1. [What you need before you start](#1-what-you-need-before-you-start)
2. [Install Ollama](#2-install-ollama)
3. [Pull the models](#3-pull-the-models)
4. [Install JARVIS itself](#4-install-jarvis-itself)
5. [Set up your .env (API keys)](#5-set-up-your-env-api-keys)
6. [Run it](#6-run-it)
7. [All APIs used by JARVIS](#7-all-apis-used-by-jarvis)
8. [Direct links (quick reference)](#8-direct-links-quick-reference)
9. [Project layout](#9-project-layout)
10. [Troubleshooting](#10-troubleshooting)

---

## 1. What you need before you start

| Requirement | Why | Get it |
|---|---|---|
| Windows 10/11 | Scripts in `scripts/` are PowerShell; some modules (`pywhatkit`, `pygetwindow`, camera utils) are Windows-oriented | — |
| Python 3.11 or 3.12 | Runs JARVIS | [python.org/downloads](https://www.python.org/downloads/) |
| Ollama | Runs the local AI models for free, offline | see step 2 |
| A microphone + speakers | Voice in/out | — |
| (Optional) a webcam | Face recognition / gesture control / "explain my screen" | — |

**New to all of this?** You don't need every optional piece below — the core
assistant (chat + voice) works with just Python + Ollama. Everything in
section 7 (Groq, GitHub, Notion, etc.) is opt-in: leave those blank in `.env`
and JARVIS simply skips that feature.

---

## 2. Install Ollama

Ollama runs the AI models **locally on your PC**, for free, with no API key and
no internet required once the models are downloaded.

1. Download the installer for your OS: **https://ollama.com/download**
2. Run it (Windows: just click through the installer).
3. Confirm it worked by opening a terminal (PowerShell) and running:
   ```powershell
   ollama --version
   ```
4. Ollama runs in the background automatically after install and listens on
   `http://127.0.0.1:11434` — that's the address JARVIS talks to
   (see `OLLAMA_BASE_URL` in `.env`).

---

## 3. Pull the models

JARVIS is configured (in `.env`) to use these Ollama models by default:

| Purpose | Model | Notes |
|---|---|---|
| Fast / everyday replies | `gemma3:270m` | Tiny, very fast, runs well on CPU-only PCs |
| Reasoning | `qwen3:0.8b` | Used for harder requests |
| Fallback | `qwen3:0.6b` | Used if the primary model fails or times out |
| Vision (screen/image analysis) | `moondream` | See note below |

Pull them one at a time:

```powershell
ollama pull gemma3:270m
ollama pull qwen3:0.8b
ollama pull qwen3:0.6b
ollama pull moondream
```

Or just run the provided script, which pulls the primary + fallback text models:

```powershell
./scripts/setup_models.ps1
```

> **Vision model note:** `.env` currently points at `moondream` for
> `OLLAMA_VISION_MODEL`. If you have no dedicated GPU, `smolvlm` (under 1B
> parameters) is a lighter, CPU-friendlier alternative for the screen-analysis
> feature — pull it with `ollama pull smolvlm` and swap the value in `.env` if
> you want to try it.

Check everything downloaded correctly:

```powershell
ollama list
```

---

## 4. Install JARVIS itself

```powershell
# 1. Clone your repo (after you've pushed it — see GIT_GUIDE.md)
git clone https://github.com/<your-username>/<your-repo>.git
cd <your-repo>

# 2. Create a virtual environment (keeps dependencies isolated)
python -m venv .venv
.venv\Scripts\activate

# 3. Install the core dependencies
pip install -r requirements.txt

# 4. (Optional) install extra feature sets
pip install -r requirements-voice.txt    # local speech-to-text (faster-whisper) + better TTS
pip install -r requirements-vector.txt   # ChromaDB, for the Knowledge Vault's semantic search

# 5. (Optional) gesture control needs MediaPipe, installed separately:
python -m pip install mediapipe
```

---

## 5. Set up your `.env` (API keys)

1. Copy the template:
   ```powershell
   copy .env.example .env
   ```
2. Open `.env` in any text editor and fill in **only the services you
   actually want to use** — every one of them is optional and JARVIS checks
   for a blank value and just skips that feature if it's missing.
3. See the full API table in [section 7](#7-all-apis-used-by-jarvis) below for
   where to get each key.

**⚠️ Never commit your filled-in `.env` to GitHub.** The `.gitignore` in this
repo already excludes it — see [GIT_GUIDE.md](GIT_GUIDE.md).

---

## 6. Run it

**Desktop app (PyQt5 HUD + voice):**
```powershell
./scripts/run_jarvis.ps1
```
or directly:
```powershell
python Main.py
```

**API server only** (FastAPI, useful for hitting JARVIS from another device on
your network, or building your own front end):
```powershell
./scripts/run_api_server.ps1
```
Then open the interactive API docs at **http://127.0.0.1:8000/docs**.

---

## 7. All APIs used by JARVIS

All of these are **optional**. Fill in only what you want to use in `.env`.

| Service | Used for | Env variable(s) | Free tier? |
|---|---|---|---|
| **Groq** | Fast cloud LLM (used as a high-speed fallback alongside local Ollama) | `GROQ_API_KEY` | Yes |
| **Hugging Face** | Cloud image generation (Stable Diffusion XL) in `ImageGeneration.py` | `HUGGING_FACE_API_KEY` | Yes |
| **Cohere** | Alternate cloud LLM option | `COHERE_API_KEY` | Yes |
| **GitHub** | Lets JARVIS create issues/repos etc. on your behalf via the GitHub REST API | `GITHUB_TOKEN` | Free (personal access token) |
| **Notion** | Lets JARVIS append notes to a Notion database | `NOTION_TOKEN`, `NotionDatabaseId` | Free |
| **X (Twitter)** | Posting tweets via `SocialIntegrations.py` | `X_API_KEY`, `X_API_SECRET`, `X_ACCESS_TOKEN`, `X_ACCESS_SECRET` | Free developer tier (posting works) |
| **Telegram** | Mobile companion / remote control (`RemoteBridge.py`) | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Free |
| **Sarvam AI** | Indian-language speech/translation support | `SARVAM_API_KEY` | Check current tier |
| **Home Assistant** | Smart home control (`SmartHome.py`) | `HA_TOKEN` | Self-hosted, free |
| **Philips Hue** | Smart lighting control | `HUE_USERNAME` | Free (local bridge) |

### How to get each key

- **Groq** → sign in at console.groq.com → API Keys → Create API Key.
- **Hugging Face** → Settings → Access Tokens → New token (read access is enough).
- **Cohere** → Dashboard → API Keys.
- **GitHub** → Settings → Developer settings → Personal access tokens → Fine-grained token (give it only the scopes you need, e.g. `repo`).
- **Notion** → notion.so/my-integrations → New integration → copy the "Internal Integration Token"; then share your target database with that integration.
- **X / Twitter**:
  1. Sign up for a developer account at developer.x.com (free tier works for posting).
  2. Create a Project → App.
  3. In the app's "User authentication settings," turn on OAuth 1.0a with **Read and write** permissions (required to post).
  4. Open "Keys and tokens" and generate all four values. If you change permissions *after* generating the Access Token/Secret, regenerate them — old ones keep the old permission level.
- **Telegram** → message **@BotFather** on Telegram → `/newbot` → follow the prompts to get your bot token. To get your chat ID, message your new bot once, then visit `https://api.telegram.org/bot<token>/getUpdates`.
- **Sarvam** → sign up at sarvam.ai → dashboard → API Keys.
- **Home Assistant** → your HA profile page (bottom) → Long-Lived Access Tokens → Create Token.

---

## 8. Direct links (quick reference)

- Ollama download: **https://ollama.com/download**
- Ollama model library (browse all available models): **https://ollama.com/library**
- Python downloads: **https://www.python.org/downloads/**
- Groq console: **https://console.groq.com/keys**
- Hugging Face tokens: **https://huggingface.co/settings/tokens**
- Cohere dashboard: **https://dashboard.cohere.com/api-keys**
- GitHub personal access tokens: **https://github.com/settings/tokens**
- Notion integrations: **https://www.notion.so/my-integrations**
- X / Twitter developer portal: **https://developer.x.com**
- Telegram BotFather: **https://t.me/BotFather**
- Sarvam AI: **https://www.sarvam.ai**
- Home Assistant long-lived tokens: your HA instance → profile page (bottom of page)

---

## 9. Project layout

```
Main.py                 # Entry point for the desktop HUD app
core/                    # All the "skills" / modules (chatbot, vision, automation, memory, ...)
backend/                 # FastAPI server + its own service layer
frontend/                # PyQt5 GUI + reactor HUD widget
scripts/                 # One-click PowerShell launchers
data/                    # Runtime data — NOT committed to GitHub (see .gitignore)
c_modules/               # Optional C extension for speed-critical native code
tests/                   # Pytest test suite
```

---

## 10. Troubleshooting

- **"Ollama is not available" / connection refused** → make sure the Ollama
  app/service is actually running (`ollama list` should work in a terminal).
- **Face recognition says "OpenCV is not available"** → `pip install
  opencv-contrib-python` (plain `opencv-python` is missing the `cv2.face`
  module JARVIS needs).
- **A cloud feature silently does nothing** → that's by design: if its API key
  in `.env` is blank, JARVIS skips it instead of crashing. Fill in the key to
  enable it.
- **Speech-to-text cuts you off / mis-hears you** → see `WHISPER_MODEL` and
  the silence-timeout settings in `core/SpeechToText.py`; a larger Whisper
  model and a longer `phrase_time_limit` usually helps.
