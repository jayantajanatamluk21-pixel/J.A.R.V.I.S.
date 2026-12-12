import asyncio
import os
import re
import random
import threading
import wave
import numpy as np
try:
    import pygame
except ImportError:  # allow headless tests and Windows SAPI fallback without pygame
    pygame = None
from dotenv import dotenv_values, load_dotenv

load_dotenv()
env_vars = dotenv_values(".env")

# Authentic MCU British Paul Bettany style voice: en-GB-RyanNeural
AssistantVoice = env_vars.get("AssistantVoice") or env_vars.get("ASSISTANT_VOICE") or "en-GB-RyanNeural"
TTS_ENGINE = env_vars.get("TTS_ENGINE", "auto").strip().lower()  # auto, kokoro, piper, edge, sapi
PIPER_EXE_PATH = env_vars.get("PIPER_EXE_PATH", "piper")
PIPER_MODEL_PATH = env_vars.get("PIPER_MODEL_PATH", "")
KOKORO_LANG_CODE = os.getenv("KOKORO_LANG_CODE", "a")
KOKORO_VOICE = os.getenv("KOKORO_VOICE", "af_heart")
SPEECH_FILE = "data/speech.mp3"
_kokoro_pipeline = None

RESPONSES = [
    "The rest of the result has been printed to the chat screen, kindly check it out sir.",
    "The rest of the text is now on the chat screen, sir, please check it.",
    "You can see the rest of the text on the chat screen, sir.",
    "The remaining part of the text is now on the chat screen, sir.",
    "Sir, you'll find more text on the chat screen for you to see.",
    "The rest of the answer is now on the chat screen, sir.",
    "Sir, please look at the chat screen, the rest of the answer is there.",
    "You'll find the complete answer on the chat screen, sir.",
    "Sir, please check the chat screen for more information.",
    "Sir, take a look at the chat screen for additional text."
]

_speech_index = 0
_stop_requested = False
_barge_in_triggered = False
BARGE_IN_ENABLED = env_vars.get("BARGE_IN_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}


def was_interrupted() -> bool:
    """Returns True if the last TTS playback was interrupted by user voice or typed input."""
    return _barge_in_triggered


def clear_interrupted():
    """Resets the barge-in flag."""
    global _barge_in_triggered
    _barge_in_triggered = False


def _ensure_mixer_init():
    if pygame is None:
        raise RuntimeError("pygame is not installed; using the native speech fallback")
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init()
    except Exception as e:
        print(f"[TTS] Mixer init error: {e}")


def stop_speaking():
    """Immediately stops current TTS playback (Barge-in)."""
    global _stop_requested
    _stop_requested = True
    try:
        if pygame is not None and pygame.mixer.get_init():
            pygame.mixer.music.stop()
    except Exception:
        pass


def _should_continue_playback(custom_func=None) -> bool:
    """Returns False if user spoke (barge-in), typed input, or clicked stop, halting speech."""
    global _stop_requested, _barge_in_triggered
    if _stop_requested:
        return False

    try:
        from frontend.GUI import HasPendingUserInput
        if HasPendingUserInput():
            _barge_in_triggered = True
            return False
    except Exception:
        pass

    if custom_func and custom_func() is False:
        return False

    return True


def _barge_in_monitor(stop_event: threading.Event):
    """Monitors the microphone during TTS playback and triggers barge-in when the user speaks."""
    global _barge_in_triggered
    try:
        try:
            from frontend.GUI import GetMicrophoneStatus
            if GetMicrophoneStatus() == "False":
                return
        except Exception:
            pass

        import contextlib
        import sounddevice as sd
        from core.MicUtils import get_mic_device_indices

        sample_rate = 16000
        chunk_size = int(sample_rate * 0.08)  # 80ms chunks
        mic_devices = get_mic_device_indices()

        with contextlib.ExitStack() as stack:
            monitors = []
            for dev in mic_devices:
                try:
                    s = stack.enter_context(
                        sd.InputStream(samplerate=sample_rate, channels=1, dtype="int16", device=dev)
                    )
                    calib_rms = []
                    for _ in range(4):
                        if stop_event.is_set():
                            return
                        data, _ = s.read(chunk_size)
                        calib_rms.append(float(np.sqrt(np.mean(data.astype(np.float32) ** 2))))
                    floor_rms = max(float(np.mean(calib_rms)), 80.0)
                    monitors.append({
                        "stream": s,
                        "threshold": max(floor_rms * 2.2 + 150.0, 950.0),
                        "hits": 0,
                    })
                except Exception:
                    continue

            if not monitors:
                return

            while not stop_event.is_set():
                for m in monitors:
                    data, _ = m["stream"].read(chunk_size)
                    if stop_event.is_set():
                        return
                    rms = float(np.sqrt(np.mean(data.astype(np.float32) ** 2)))
                    if rms >= m["threshold"]:
                        m["hits"] += 1
                        if m["hits"] >= 2:
                            _barge_in_triggered = True
                            print("\n[TTS] Live barge-in detected — interrupting speech to listen...")
                            stop_speaking()
                            return
                    else:
                        m["hits"] = 0
    except Exception:
        pass


async def _generate_audio_edge(text: str) -> str:
    global _speech_index
    import time
    import edge_tts
    os.makedirs("data", exist_ok=True)
    _speech_index = 1 - _speech_index
    file_path = f"data/speech_{_speech_index}.mp3"
    if os.path.exists(file_path):
        try:
            os.remove(file_path)
        except PermissionError:
            file_path = f"data/speech_{os.getpid()}_{int(time.time() * 1000)}.mp3"
        except Exception:
            pass

    # Paul Bettany British Butler inflection: dignified, slightly lowered pitch, crisp rate
    communicate = edge_tts.Communicate(text, voice=AssistantVoice, rate="+5%", pitch="-2Hz")
    await communicate.save(file_path)
    return file_path


def _play_speech_file(file_path: str, func=lambda: True):
    global _stop_requested, _barge_in_triggered
    _stop_requested = False
    _barge_in_triggered = False

    if pygame is None:
        raise RuntimeError("pygame is not installed; using the native speech fallback")
    if not os.path.exists(file_path):
        return

    barge_stop = threading.Event()
    barge_thread = None
    if BARGE_IN_ENABLED:
        barge_thread = threading.Thread(target=_barge_in_monitor, args=(barge_stop,), daemon=True)
        barge_thread.start()

    try:
        _ensure_mixer_init()
        pygame.mixer.music.load(file_path)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            if not _should_continue_playback(func):
                pygame.mixer.music.stop()
                break
            pygame.time.Clock().tick(20)
    except Exception as e:
        print(f"[TTS] Playback error: {e}")
    finally:
        barge_stop.set()
        if barge_thread is not None:
            barge_thread.join(timeout=0.3)
        try:
            if pygame.mixer.get_init():
                pygame.mixer.music.stop()
                if hasattr(pygame.mixer.music, "unload"):
                    pygame.mixer.music.unload()
        except Exception:
            pass


def _generate_audio_piper(text: str) -> str:
    """Offline neural TTS generation using local Piper engine."""
    import subprocess
    import shutil
    piper_cmd = PIPER_EXE_PATH
    if not shutil.which(piper_cmd) and not os.path.exists(piper_cmd):
        raise FileNotFoundError("Piper TTS binary not located on system")

    os.makedirs("data", exist_ok=True)
    out_file = os.path.abspath("data/piper_speech.wav")
    args = [piper_cmd, "--output_file", out_file]
    if PIPER_MODEL_PATH and os.path.exists(PIPER_MODEL_PATH):
        args.extend(["--model", PIPER_MODEL_PATH])

    proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    _, err = proc.communicate(input=text, timeout=10)
    if proc.returncode != 0:
        raise RuntimeError(f"Piper error: {err}")
    return out_file


def _generate_audio_kokoro(text: str) -> str:
    """Generates speech with the optional local Kokoro-82M neural TTS package."""
    global _kokoro_pipeline
    from kokoro import KPipeline

    if _kokoro_pipeline is None:
        _kokoro_pipeline = KPipeline(lang_code=KOKORO_LANG_CODE)

    audio_chunks = []
    for _, _, audio in _kokoro_pipeline(text, voice=KOKORO_VOICE):
        if hasattr(audio, "detach"):
            audio = audio.detach().cpu().numpy()
        chunk = np.asarray(audio, dtype=np.float32).reshape(-1)
        if chunk.size:
            audio_chunks.append(chunk)

    if not audio_chunks:
        raise RuntimeError("Kokoro returned no audio")

    samples = np.concatenate(audio_chunks)
    samples = np.clip(samples, -1.0, 1.0)
    pcm = (samples * 32767).astype("<i2")
    sample_rate = int(getattr(_kokoro_pipeline, "sample_rate", 24000))
    os.makedirs("data", exist_ok=True)
    out_file = os.path.abspath("data/kokoro_speech.wav")
    with wave.open(out_file, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm.tobytes())
    return out_file


def _fallback_sapi_windows(text: str):
    """Zero-cloud, zero-dependency offline TTS fallback using native Windows SAPI5."""
    clean_text = text.replace("'", " ").replace('"', ' ').replace("\n", " ")
    # Try SAPI.SpVoice directly via PowerShell (guaranteed on all Windows versions)
    try:
        import subprocess
        ps_cmd = f"(New-Object -ComObject SAPI.SpVoice).Speak('{clean_text}')"
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd], timeout=15)
        return
    except Exception as e:
        print(f"[TTS] SAPI fallback notice: {e}")

    # Fallback to pyttsx3 if PowerShell is restricted
    try:
        import pyttsx3
        engine = pyttsx3.init()
        engine.say(clean_text)
        engine.runAndWait()
    except Exception:
        pass


def clean_for_speech(text: str) -> str:
    """
    Transforms raw text, code, or markdown into natural, human-like spoken dialogue.
    Eliminates symbols (*, -, +, /, #, `, etc.) so the TTS voice speaks like a human
    butler instead of reading out punctuation marks, and keeps lists sounding like a
    sequence of short sentences with real pauses instead of one mashed-together run-on.
    """
    s = str(text)
    # Remove code blocks ``` ... ``` entirely (not meant to be spoken)
    s = re.sub(r'```[\s\S]*?```', '', s)
    # Remove inline backticks `code`
    s = re.sub(r'`([^`]+)`', r'\1', s)
    # Remove markdown links [text](url) -> text
    s = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', s)
    # Remove raw URLs
    s = re.sub(r'https?://\S+', '', s)
    # Remove markdown headers (#, ##, ###) at the start of a line
    s = re.sub(r'^\s*#{1,6}\s*', '', s, flags=re.MULTILINE)

    # Well-known symbol-heavy terms that should be spoken as words, not dropped
    s = re.sub(r'\bC\+\+(?!\w)', 'C plus plus', s)
    s = re.sub(r'\bC#(?!\w)', 'C sharp', s)
    s = re.sub(r'\.NET\b', 'dot net', s, flags=re.I)

    # Convert common slash phrases into spoken words
    s = re.sub(r'\band/or\b', 'and or', s, flags=re.I)
    s = re.sub(r'\bhe/she\b', 'he or she', s, flags=re.I)
    s = re.sub(r'\bhis/her\b', 'his or her', s, flags=re.I)
    s = re.sub(r'\bw/o\b', 'without', s, flags=re.I)
    s = re.sub(r'\bw/\b', 'with', s, flags=re.I)
    s = re.sub(r'(\w+)/(\w+)', r'\1 or \2', s)
    s = s.replace('/', ' ')

    # Remove bold & italic asterisks / underscores but keep the wrapped word
    s = re.sub(r'\*{1,3}([^*]+)\*{1,3}', r'\1', s)
    s = re.sub(r'_{1,3}([^_]+)_{1,3}', r'\1', s)

    # --- List handling -----------------------------------------------------
    # Every bullet (*, -, +, •) or numbered ("1.", "2)") line becomes its own
    # spoken sentence ending in a period, so JARVIS pauses naturally between
    # items instead of running them together with no breath between them.
    # This must happen before the generic symbol stripper below, while
    # newlines still mark where each list item starts.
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

    # A "+" between two numbers reads as "plus"; between two words it reads
    # as "and" (e.g. "fast + reliable" -> "fast and reliable")
    s = re.sub(r'(?<=\d)\s*\+\s*(?=\d)', ' plus ', s)
    s = re.sub(r'(?<=\w)\s*\+\s*(?=\w)', ' and ', s)

    # A hyphen with spaces around it becomes a comma pause ("this - that" ->
    # "this, that"); a hyphen joining two words (e.g. "well-known") becomes a
    # space so it reads as two plain words instead of saying "dash"
    s = re.sub(r'\s+-\s+', ', ', s)
    s = re.sub(r'(?<=[a-zA-Z])-(?=[a-zA-Z])', ' ', s)
    s = re.sub(r'^-+\s*', '', s)
    s = re.sub(r'\s*-+$', '', s)

    # Remove all remaining isolated symbols (*, +, /, #, |, ~, `, @, $, %, ^, &, _)
    s = re.sub(r'[\*\+\/\#\|~`@\$\%\^\&\_]', ' ', s)
    # Remove emojis and other special unicode symbols
    s = re.sub(r'[\U00010000-\U0010ffff]', '', s)
    s = re.sub(r'[•►▶✓✔✗✘★☆→←↑↓]', ' ', s)

    # Collapse whitespace and clean up punctuation
    s = re.sub(r'\s+', ' ', s).strip()
    s = re.sub(r'\s+([,\.!\?])', r'\1', s)
    s = re.sub(r'([,\.!\?]){2,}', r'\1', s)
    s = re.sub(r'(,\s*){2,}', ', ', s)

    # If the text has no alphanumeric characters (was only symbols), return empty
    if not re.search(r'[a-zA-Z0-9]', s):
        return ""

    return s


def TextToSpeech(Text: str, func=lambda: True):
    raw_str = str(Text).strip()
    if not raw_str:
        return

    # Clean symbols and markdown into natural human dialogue
    text_str = clean_for_speech(raw_str)
    if not text_str:
        return

    # Check for long responses
    sentences = [s.strip() for s in text_str.split(".") if s.strip()]
    if len(sentences) > 4 and len(text_str) > 250:
        spoken_text = ". ".join(sentences[:2]) + ". " + random.choice(RESPONSES)
    else:
        spoken_text = text_str

    # "auto" prefers local neural voices before attempting a network service.
    if TTS_ENGINE in {"auto", "local", "kokoro"}:
        try:
            kokoro_file = _generate_audio_kokoro(spoken_text)
            _play_speech_file(kokoro_file, func)
            return
        except Exception as ke:
            print(f"[TTS] Kokoro notice, trying the next voice backend: {ke}")

    if TTS_ENGINE in {"auto", "local", "piper"}:
        try:
            piper_file = _generate_audio_piper(spoken_text)
            _play_speech_file(piper_file, func)
            return
        except Exception as pe:
            print(f"[TTS] Piper notice, trying the next voice backend: {pe}")

    # Edge-TTS remains an optional fallback for machines without local voices.
    if TTS_ENGINE != "sapi":
        try:
            audio_file = asyncio.run(_generate_audio_edge(spoken_text))
            _play_speech_file(audio_file, func)
            return
        except Exception as e:
            print(f"[TTS] Edge-TTS notice, using offline fallback: {e}")

    # Final offline fallback: Windows native SAPI5 TTS.
    _fallback_sapi_windows(spoken_text)


# Compatibility aliases
text_to_speech = TextToSpeech

if __name__ == "__main__":
    TextToSpeech("Good morning, Sir. J.A.R.V.I.S neural voice clone is standing by.")
