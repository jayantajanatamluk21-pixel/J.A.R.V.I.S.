"""
core/CallAutoResponder.py — J.A.R.V.I.S Live Call & Google Meet Auto-Responder
==============================================================================
Captures system playback audio (Google Meet, Zoom, Teams, Discord, WhatsApp calls)
via Stereo Mix using non-blocking callback mode, transcribes incoming speech,
and generates + speaks context-aware replies automatically.
"""

import collections
import os
import queue
import threading
import time
from typing import List, Optional, Tuple

import numpy as np

from backend.services.model import generate_sync

_stop_event = threading.Event()
_worker_thread: Optional[threading.Thread] = None
_is_speaking = threading.Event()
_transcript_history: List[dict] = []
_show_callback = None
_speak_callback = None


def _find_loopback_device() -> Optional[Tuple[int, int, int, str]]:
    """Find Stereo Mix or configured loopback device -> (index, samplerate, channels, name)."""
    try:
        import sounddevice as sd
        env_idx = os.getenv("CALL_AUDIO_DEVICE_INDEX", "").strip()
        devices = sd.query_devices()
        if env_idx.isdigit():
            idx = int(env_idx)
            d = devices[idx]
            return idx, int(d.get("default_samplerate", 48000)), min(int(d.get("max_input_channels", 2)), 2), d["name"]

        for idx, d in enumerate(devices):
            if d.get("max_input_channels", 0) <= 0:
                continue
            name = d.get("name", "")
            if "stereo mix" in name.lower():
                sr = int(d.get("default_samplerate", 48000))
                ch = min(int(d.get("max_input_channels", 2)), 2)
                return idx, sr, ch, name
    except Exception:
        pass
    return None


def _to_16k_mono(pcm: np.ndarray, src_sr: int) -> np.ndarray:
    """Convert multi-channel PCM int16 at src_sr to 16kHz mono int16."""
    if pcm.ndim > 1 and pcm.shape[1] > 1:
        mono = pcm.mean(axis=1).astype(np.int16)
    else:
        mono = pcm.reshape(-1).astype(np.int16)
    step = max(1, int(round(src_sr / 16000)))
    return mono[::step]


def _generate_call_reply(heard_text: str) -> str:
    """Generate a concise, natural spoken response for a live meeting or call."""
    sys_prompt = (
        "You are J.A.R.V.I.S, representing Sir in a live voice/video call (such as Google Meet). "
        "Respond naturally, politely, and concisely in 1 to 2 plain spoken sentences. "
        "Do not use markdown, asterisks, or bullet points. "
        "If someone asks for Sir personally or a decision you cannot make, politely say Sir will follow up shortly."
    )
    messages = [{"role": "system", "content": sys_prompt}]
    messages.extend(_transcript_history[-6:])
    messages.append({"role": "user", "content": heard_text})
    try:
        reply, _, _ = generate_sync(messages, temperature=0.35)
        return reply.strip()
    except Exception:
        return "I heard you, thank you. Sir will follow up on that shortly."


def _transcribe_16k(frames_16k: List[np.ndarray]) -> str:
    try:
        import speech_recognition as sr
        full = np.concatenate(frames_16k, axis=0)
        audio_data = sr.AudioData(full.tobytes(), 16000, 2)
        r = sr.Recognizer()
        return r.recognize_google(audio_data, language="en-US").strip()
    except Exception:
        return ""


def _call_loop():
    info = _find_loopback_device()
    if not info:
        msg = "No Stereo Mix / loopback audio device was found for call listening, Sir."
        print(f"[CallAutoResponder] {msg}")
        if _show_callback:
            _show_callback(msg)
        return

    dev_idx, src_sr, src_ch, dev_name = info
    print(f"[CallAutoResponder] Listening to call audio via '{dev_name}' (device={dev_idx}, sr={src_sr})")

    audio_q: queue.Queue = queue.Queue(maxsize=200)

    def _cb(indata, frames, time_info, status):
        if _stop_event.is_set() or _is_speaking.is_set():
            return
        try:
            audio_q.put_nowait(_to_16k_mono(indata, src_sr))
        except queue.Full:
            pass

    import sounddevice as sd
    pre_buf = collections.deque(maxlen=6)
    speech_frames: List[np.ndarray] = []
    speaking = False
    silence_chunks = 0
    trigger_rms = 220.0
    silence_rms = 140.0

    try:
        with sd.InputStream(samplerate=src_sr, channels=src_ch, dtype="int16", device=dev_idx, callback=_cb):
            while not _stop_event.is_set():
                try:
                    chunk = audio_q.get(timeout=0.2)
                except queue.Empty:
                    continue

                if _is_speaking.is_set():
                    speech_frames.clear()
                    speaking = False
                    silence_chunks = 0
                    continue

                rms = float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2)))
                if not speaking:
                    pre_buf.append(chunk)
                    if rms >= trigger_rms:
                        speaking = True
                        silence_chunks = 0
                        speech_frames = list(pre_buf) + [chunk]
                else:
                    speech_frames.append(chunk)
                    if rms < silence_rms:
                        silence_chunks += 1
                    else:
                        silence_chunks = 0

                    if silence_chunks >= 10 or len(speech_frames) >= 120:
                        captured = speech_frames
                        speech_frames = []
                        speaking = False
                        silence_chunks = 0

                        if len(captured) >= 6:
                            text = _transcribe_16k(captured)
                            if text and len(text) >= 3:
                                print(f"\n[Call Heard]: {text}")
                                if _show_callback:
                                    _show_callback(f"[Call Heard] : {text}")
                                reply = _generate_call_reply(text)
                                _transcript_history.append({"role": "user", "content": text})
                                _transcript_history.append({"role": "assistant", "content": reply})
                                print(f"[J.A.R.V.I.S Call Reply]: {reply}\n")
                                if _show_callback:
                                    _show_callback(f"JARVIS (Call) : {reply}")
                                if _speak_callback:
                                    _is_speaking.set()
                                    try:
                                        _speak_callback(reply)
                                    finally:
                                        time.sleep(0.25)
                                        _is_speaking.clear()
    except Exception as e:
        print(f"[CallAutoResponder] Stream notice: {e}")


def start_call_auto_responder(show_callback=None, speak_callback=None) -> str:
    global _worker_thread, _show_callback, _speak_callback
    if show_callback is not None:
        _show_callback = show_callback
    if speak_callback is not None:
        _speak_callback = speak_callback

    if _worker_thread is not None and _worker_thread.is_alive():
        return "Call and Google Meet auto-responder is already active, Sir."

    info = _find_loopback_device()
    if not info:
        return "Stereo Mix loopback device was not found on this PC, Sir."

    _stop_event.clear()
    _worker_thread = threading.Thread(target=_call_loop, daemon=True, name="CallAutoResponder")
    _worker_thread.start()
    return f"Call and Google Meet auto-responder is now active on {info[3]}, Sir."


def stop_call_auto_responder() -> str:
    _stop_event.set()
    if _worker_thread is not None and _worker_thread.is_alive():
        _worker_thread.join(timeout=1.5)
    return "Call and Google Meet auto-responder stopped, Sir."


def is_call_responder_active() -> bool:
    return _worker_thread is not None and _worker_thread.is_alive() and not _stop_event.is_set()


def handle_call_query(query: str) -> str:
    q = str(query or "").lower().strip()
    if "whatsapp" in q:
        from core.CallSentinel import answer_whatsapp_call_now, set_auto_answer
        if any(w in q for w in ("stop", "disable", "turn off")):
            return set_auto_answer(False)
        if any(w in q for w in ("start", "enable", "turn on", "auto")):
            return set_auto_answer(True)
        return answer_whatsapp_call_now()
    if any(w in q for w in ("stop", "disable", "turn off", "end", "leave")):
        return stop_call_auto_responder()
    if any(w in q for w in ("summary", "what did they say", "transcript")):
        if not _transcript_history:
            return "No call audio has been transcribed yet, Sir."
        recent = " | ".join(f"{m['role']}: {m['content']}" for m in _transcript_history[-6:])
        return f"Recent call transcript, Sir: {recent}"
    if "status" in q:
        state = "active" if is_call_responder_active() else "inactive"
        return f"Call and Google Meet auto-responder is currently {state}, Sir."
    return start_call_auto_responder(show_callback=_show_callback, speak_callback=_speak_callback)
