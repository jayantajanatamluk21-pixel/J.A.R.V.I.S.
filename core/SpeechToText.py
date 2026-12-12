import os
import time
import io
import collections
import warnings
import numpy as np
from dotenv import dotenv_values, load_dotenv

warnings.filterwarnings(
    "ignore",
    message=r"Setting the shape on a NumPy array has been deprecated.*",
    category=DeprecationWarning,
)

load_dotenv()
env_vars = dotenv_values(".env")

InputLanguage = env_vars.get("InputLanguage") or env_vars.get("INPUT_LANGUAGE") or "en-in"
STT_ENGINE = env_vars.get("STT_ENGINE", "faster-whisper").strip().lower()
WHISPER_MODEL_NAME = env_vars.get("WHISPER_MODEL", "tiny.en").strip()

current_dir = os.getcwd()
TempDirPath = os.path.join(current_dir, "Frontend", "Files")
os.makedirs(TempDirPath, exist_ok=True)

_whisper_model = None
_whisper_loaded = False
_faster_whisper_model = None
_faster_whisper_loaded = False
_silero_vad = None
_silero_torch = None
_silero_vad_loaded = False


def _get_faster_whisper_model():
    """Lazily loads the local Faster-Whisper model when its optional package exists."""
    global _faster_whisper_model, _faster_whisper_loaded
    if _faster_whisper_loaded:
        return _faster_whisper_model

    try:
        from faster_whisper import WhisperModel

        device = os.getenv("WHISPER_DEVICE", "cpu").strip().lower()
        compute_type = os.getenv("WHISPER_COMPUTE_TYPE", "int8").strip().lower()
        print(f"[STT] Loading Faster-Whisper model '{WHISPER_MODEL_NAME}' on {device}...")
        _faster_whisper_model = WhisperModel(
            WHISPER_MODEL_NAME,
            device=device,
            compute_type=compute_type,
        )
        print("[STT] Faster-Whisper is ready.")
    except Exception as e:
        print(f"[STT] Faster-Whisper unavailable; using the Whisper fallback: {e}")
    finally:
        _faster_whisper_loaded = True
    return _faster_whisper_model


def _get_silero_vad():
    """Lazily loads Silero VAD; microphone RMS detection remains the fallback."""
    global _silero_vad, _silero_torch, _silero_vad_loaded
    if _silero_vad_loaded:
        return _silero_vad, _silero_torch

    try:
        import torch
        from silero_vad import load_silero_vad

        _silero_vad = load_silero_vad()
        _silero_torch = torch
        print("[STT] Silero VAD is ready.")
    except Exception as e:
        print(f"[STT] Silero VAD unavailable; using RMS voice detection: {e}")
    finally:
        _silero_vad_loaded = True
    return _silero_vad, _silero_torch


def _transcribe_local(audio: np.ndarray) -> str:
    """Transcribes audio locally, preferring Faster-Whisper over Whisper."""
    language = "en" if "en" in InputLanguage.lower() else None
    faster_model = _get_faster_whisper_model()
    if faster_model is not None:
        try:
            segments, _ = faster_model.transcribe(
                audio,
                language=language,
                beam_size=1,
                condition_on_previous_text=False,
                vad_filter=False,
            )
            text = " ".join(segment.text.strip() for segment in segments).strip()
            if text:
                return text
        except Exception as e:
            print(f"[STT] Faster-Whisper transcription failed: {e}")

    whisper_model = _get_whisper_model()
    if whisper_model is not None:
        try:
            result = whisper_model.transcribe(
                audio,
                fp16=False,
                language=language,
                temperature=0.0,
            )
            return result.get("text", "").strip()
        except Exception as e:
            print(f"[STT] Whisper transcription failed: {e}")
    return ""


def _get_whisper_model():
    """Lazily loads and caches the local Whisper speech recognition model."""
    global _whisper_model, _whisper_loaded
    if _whisper_loaded:
        return _whisper_model
    try:
        import whisper
        print(f"[STT] Loading local offline Whisper model ('{WHISPER_MODEL_NAME}')...")
        _whisper_model = whisper.load_model(WHISPER_MODEL_NAME)
        _whisper_loaded = True
        print(f"[STT] Local Whisper model '{WHISPER_MODEL_NAME}' online and ready.")
    except Exception as e:
        print(f"[STT] Local Whisper initialization notice: {e}")
        _whisper_model = None
        _whisper_loaded = True
    return _whisper_model


def SetAssistantStatus(Status: str):
    try:
        with open(os.path.join(TempDirPath, 'Status.data'), "w", encoding="utf-8") as f:
            f.write(Status)
    except Exception:
        pass


def _check_has_user_input() -> bool:
    try:
        from Frontend.GUI import HasPendingUserInput
        return HasPendingUserInput()
    except Exception:
        try:
            path = os.path.join(TempDirPath, 'UserInput.data')
            if os.path.exists(path):
                with open(path, 'r', encoding='utf-8') as f:
                    return bool(f.read().strip())
        except Exception:
            pass
    return False


def QueryModifier(Query: str) -> str:
    new_query = str(Query).lower().strip()
    if not new_query:
        return ""
    query_words = new_query.split()
    question_words = ["how", "what", "who", "where", "when", "why", "which", "whose", "whom", "can you", "what's", "where's", "how's"]

    if any(word + " " in new_query for word in question_words):
        if query_words[-1][-1] in ['.', '?', '!']:
            new_query = new_query[:-1] + "?"
        else:
            new_query += "?"
    else:
        if query_words[-1][-1] in ['.', '?', '!']:
            new_query = new_query[:-1] + "."
        else:
            new_query += "."
    return new_query.capitalize()


class SpeechRecognitionSystem:
    def __init__(self):
        self.sample_rate = 16000
        self.channels = 1
        self.driver = None
        self.link = f"file:///{os.path.abspath('Data/Voice.html').replace(os.sep, '/')}"

    def listen_mic(self, timeout=4.0, phrase_time_limit=8.0) -> str:
        """
        High-precision microphone capture with local Voice Activity Detection (VAD)
        and local Faster-Whisper transcription, with Whisper fallback.
        Preserves opening syllables via pre-speech ring buffer.
        """
        try:
            import sounddevice as sd

            chunk_size = 512  # Silero VAD's 16 kHz frame size (32 ms)
            chunk_duration = chunk_size / self.sample_rate
            vad_model, vad_torch = _get_silero_vad()

            # Pre-buffer holds last ~320ms of audio before speech was detected
            pre_buffer_len = int(0.32 / chunk_duration)
            pre_buffer = collections.deque(maxlen=pre_buffer_len)

            import contextlib
            from core.MicUtils import get_mic_device_indices

            mic_devices = get_mic_device_indices()
            audio_frames = []
            speech_started = False
            silence_counter = 0

            with contextlib.ExitStack() as stack:
                streams = []
                for dev in mic_devices:
                    try:
                        s = stack.enter_context(
                            sd.InputStream(samplerate=self.sample_rate, channels=self.channels, dtype='int16', device=dev)
                        )
                        calib_chunks = [s.read(chunk_size)[0] for _ in range(3)]
                        calib_data = np.concatenate(calib_chunks, axis=0)
                        ambient_rms = max(float(np.sqrt(np.mean(calib_data.astype(np.float32)**2))), 25.0)
                        streams.append({
                            "dev": dev,
                            "stream": s,
                            "pre_buffer": collections.deque(maxlen=pre_buffer_len),
                            "trigger": max(ambient_rms * 1.75 + 50.0, 160.0),
                            "silence": max(ambient_rms * 1.2 + 25.0, 110.0),
                        })
                    except Exception:
                        continue

                if not streams:
                    return ""

                active = None
                start_time = time.time()
                speech_start_time = None

                while True:
                    if _check_has_user_input():
                        return ""

                    if not speech_started:
                        for entry in streams:
                            data, _ = entry["stream"].read(chunk_size)
                            try:
                                from core.NativeEngine import compute_audio_rms
                                rms = compute_audio_rms(data)
                            except Exception:
                                rms = float(np.sqrt(np.mean(data.astype(np.float32)**2)))

                            vad_probability = None
                            if vad_model is not None:
                                try:
                                    normalized = data.reshape(-1).astype(np.float32) / 32768.0
                                    tensor = vad_torch.from_numpy(normalized)
                                    vad_probability = float(vad_model(tensor, self.sample_rate).item())
                                except Exception as e:
                                    print(f"[STT] Silero VAD inference failed; switching to RMS detection: {e}")
                                    vad_model = None

                            entry["pre_buffer"].append(data.copy())
                            speech_detected = (
                                vad_probability >= 0.5
                                if vad_probability is not None
                                else rms >= entry["trigger"]
                            )
                            if speech_detected:
                                speech_started = True
                                active = entry
                                speech_start_time = time.time()
                                silence_counter = 0
                                audio_frames.extend(list(entry["pre_buffer"]))
                                audio_frames.append(data.copy())
                                break
                        if not speech_started and time.time() - start_time > timeout:
                            break
                    else:
                        data, _ = active["stream"].read(chunk_size)
                        try:
                            from core.NativeEngine import compute_audio_rms
                            rms = compute_audio_rms(data)
                        except Exception:
                            rms = float(np.sqrt(np.mean(data.astype(np.float32)**2)))

                        vad_probability = None
                        if vad_model is not None:
                            try:
                                normalized = data.reshape(-1).astype(np.float32) / 32768.0
                                tensor = vad_torch.from_numpy(normalized)
                                vad_probability = float(vad_model(tensor, self.sample_rate).item())
                            except Exception as e:
                                print(f"[STT] Silero VAD inference failed; switching to RMS detection: {e}")
                                vad_model = None

                        audio_frames.append(data.copy())
                        is_silence = (
                            vad_probability < 0.35
                            if vad_probability is not None
                            else rms < active["silence"]
                        )
                        if is_silence:
                            silence_counter += 1
                        else:
                            silence_counter = 0

                        # Stop after ~0.72s of silence (9 chunks) or max phrase limit reached
                        if silence_counter >= 9:
                            break
                        if time.time() - speech_start_time > phrase_time_limit:
                            break

            if not speech_started or len(audio_frames) < 5:
                return ""

            full_audio = np.concatenate(audio_frames, axis=0)
            SetAssistantStatus("Recognizing ... ")

            # ── 1. PRIMARY LOCAL OFFLINE FASTER-WHISPER / WHISPER ────────────
            if STT_ENGINE != "google":
                audio_float = full_audio.flatten().astype(np.float32) / 32768.0
                transcript = _transcribe_local(audio_float)
                if transcript and len(transcript) > 1:
                    return QueryModifier(transcript)

            # ── 2. FALLBACK: GOOGLE SPEECH API ───────────────────────────────
            try:
                import speech_recognition as sr
                r = sr.Recognizer()
                audio_bytes = full_audio.tobytes()
                audio_data = sr.AudioData(audio_bytes, self.sample_rate, 2)
                LANG_MAP = {"hi": "hi-IN", "bn": "bn-IN", "en-in": "en-IN", "in": "en-IN"}
                il = InputLanguage.lower()
                lang = next((v for k, v in LANG_MAP.items() if k in il), "en-US")
                transcript = r.recognize_google(audio_data, language=lang)
                if transcript and len(transcript.strip()) > 0:
                    return QueryModifier(transcript)
            except Exception as e:
                err_str = str(e)
                if "getaddrinfo failed" in err_str or "11001" in err_str:
                    print("[STT] Speech API offline (use typed input or verify connection).")
                else:
                    print(f"[STT] Google recognition fallback: {e}")
                return ""

        except Exception as e:
            print(f"[STT] Microphone capture error: {e}")
            return ""

        return ""

    def recognize(self) -> str:
        SetAssistantStatus("Listening ... ")
        text = self.listen_mic()
        return text


_stt_system = SpeechRecognitionSystem()


def SpeechRecognition() -> str:
    return _stt_system.recognize()


def speech_to_text() -> str:
    return _stt_system.recognize()


if __name__ == "__main__":
    print("Testing Speech Recognition (speak now)...")
    res = SpeechRecognition()
    print("Result:", res)
