"""
core/WakeWord.py  –  JARVIS Wake-Word & Clap Detector
======================================================
Runs as a lightweight background thread and sets a threading.Event
when it hears any of:
  • "Hey JARVIS"   (spoken)
  • "Hello JARVIS" (spoken)
  • Two quick claps (audio amplitude burst pattern)

Usage
-----
    from core.WakeWord import start_wake_word_listener, WAKE_EVENT

    start_wake_word_listener()   # call once at startup

    while True:
        WAKE_EVENT.wait()        # blocks until wake-word / clap detected
        WAKE_EVENT.clear()       # reset for next cycle
        # → unmute mic / start main loop here
"""

import os
import time
import threading
import collections
import warnings
import numpy as np

warnings.filterwarnings(
    "ignore",
    message=r"Setting the shape on a NumPy array has been deprecated.*",
    category=DeprecationWarning,
)

# ──────────────────────────────────────────────────────────────────────────────
# Public event that fires when a wake-word or clap pattern is heard
# ──────────────────────────────────────────────────────────────────────────────
WAKE_EVENT = threading.Event()

# ──────────────────────────────────────────────────────────────────────────────
# Config  (all tuneable via .env or environment variables)
# ──────────────────────────────────────────────────────────────────────────────
SAMPLE_RATE        = 16_000           # Hz
CHUNK_DURATION     = 0.08             # seconds per read chunk  (80 ms)
CHUNK_SIZE         = int(SAMPLE_RATE * CHUNK_DURATION)

# Wake-word phrases (lowercase for comparison)
WAKE_PHRASES = [
    "hey jarvis",
    "hello jarvis",
    "hi jarvis",
    "hey javis",    # common mis-hear / mis-transcription variants
    "hello javis",
]

# Clap detection parameters
CLAP_THRESHOLD_MULTIPLIER = float(os.getenv("CLAP_THRESHOLD_MULT", "5.0"))
CLAP_MIN_INTERVAL          = float(os.getenv("CLAP_MIN_INTERVAL",   "0.1"))   # s between two claps
CLAP_MAX_INTERVAL          = float(os.getenv("CLAP_MAX_INTERVAL",   "0.9"))   # s between two claps
CLAP_WINDOW                = int(os.getenv("CLAP_WINDOW",           "2"))     # number of claps needed

# How long (seconds) to try STT recognition after a potential wake sound
STT_WINDOW         = float(os.getenv("WAKE_STT_WINDOW", "2.5"))

# Suppress duplicate triggers for N seconds after a wake event fires
COOLDOWN_SECONDS   = float(os.getenv("WAKE_COOLDOWN", "3.0"))

# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

def _rms(chunk: np.ndarray) -> float:
    return float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2)))


def _calibrate_ambient(stream, n_chunks: int = 5) -> float:
    """Read a few silent chunks to get the ambient noise floor."""
    samples = []
    for _ in range(n_chunks):
        data, _ = stream.read(CHUNK_SIZE)
        samples.append(_rms(data))
    return max(float(np.mean(samples)), 30.0)


def _try_recognize_phrase(audio_frames: list) -> str:
    """Run Google STT on accumulated numpy frames; return lowercase text."""
    try:
        import speech_recognition as sr
        full = np.concatenate(audio_frames, axis=0)
        audio_data = sr.AudioData(full.tobytes(), SAMPLE_RATE, 2)
        r = sr.Recognizer()
        text = r.recognize_google(audio_data, language="en-US")
        return text.strip().lower()
    except Exception:
        return ""


# ──────────────────────────────────────────────────────────────────────────────
# Main detector loop
# ──────────────────────────────────────────────────────────────────────────────

class _WakeWordDetector:
    """
    Single-pass detector that listens continuously and fires WAKE_EVENT when:
      1. A spoken wake-phrase is recognised, OR
      2. A double-clap pattern is detected.
    """

    def __init__(self, device_index=None, on_wake=None):
        self.device_index = device_index
        self.on_wake = on_wake
        self._last_wake_time = 0.0
        self._clap_times: collections.deque = collections.deque(maxlen=CLAP_WINDOW)

    # ── internal helpers ──────────────────────────────────────────────────────

    def _fire(self, reason: str):
        now = time.time()
        if now - self._last_wake_time < COOLDOWN_SECONDS:
            return
        self._last_wake_time = now
        self._clap_times.clear()
        print(f"[WakeWord] ★ Wake event fired — {reason}")
        WAKE_EVENT.set()
        if self.on_wake:
            try:
                self.on_wake(reason)
            except Exception as e:
                print(f"[WakeWord] on_wake callback error: {e}")

    def _check_clap(self, rms: float, ambient: float) -> bool:
        threshold = max(ambient * CLAP_THRESHOLD_MULTIPLIER, 400.0)
        if rms >= threshold:
            now = time.time()
            self._clap_times.append(now)
            # Keep only recent entries within the max window
            while self._clap_times and now - self._clap_times[0] > CLAP_MAX_INTERVAL * CLAP_WINDOW:
                self._clap_times.popleft()

            # Need CLAP_WINDOW claps, each separated by [MIN, MAX] interval
            if len(self._clap_times) >= CLAP_WINDOW:
                intervals = [
                    self._clap_times[i] - self._clap_times[i - 1]
                    for i in range(1, len(self._clap_times))
                ]
                if all(CLAP_MIN_INTERVAL <= iv <= CLAP_MAX_INTERVAL for iv in intervals):
                    return True
        return False

    # ── main run loop ─────────────────────────────────────────────────────────

    def run(self):
        """Blocking loop — run this in a daemon thread."""
        import sounddevice as sd

        print("[WakeWord] Listening for 'Hey JARVIS', 'Hello JARVIS' or double-clap …")

        while True:
            try:
                self._listen_cycle()
            except Exception as e:
                print(f"[WakeWord] Stream error: {e} — restarting in 2s …")
                time.sleep(2)

    def _listen_cycle(self):
        import sounddevice as sd

        with sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="int16",
            device=self.device_index,
        ) as stream:
            ambient = _calibrate_ambient(stream)
            voice_trigger = max(ambient * 1.8 + 60.0, 180.0)  # same as STT module
            print(f"[WakeWord] Ambient RMS={ambient:.1f}  voice_trigger={voice_trigger:.1f}  "
                  f"clap_trigger={max(ambient * CLAP_THRESHOLD_MULTIPLIER, 400.0):.1f}")

            # Ring-buffer for pre-speech audio (so we capture beginning of phrase)
            PRE_BUF_LEN = int(0.3 / CHUNK_DURATION)
            pre_buf: collections.deque = collections.deque(maxlen=PRE_BUF_LEN)

            while True:
                chunk, _ = stream.read(CHUNK_SIZE)
                try:
                    from core.NativeEngine import compute_audio_rms
                    rms = compute_audio_rms(chunk)
                except Exception:
                    rms = _rms(chunk)

                # ── Clap check (sharp transient, well above voice level) ──────
                if self._check_clap(rms, ambient):
                    self._fire("double-clap detected")
                    # Reset pre-buffer and continue
                    pre_buf.clear()
                    time.sleep(COOLDOWN_SECONDS)
                    ambient = _calibrate_ambient(stream)
                    voice_trigger = max(ambient * 1.8 + 60.0, 180.0)
                    continue

                # ── Voice-level trigger: collect audio for STT ────────────────
                if rms >= voice_trigger:
                    stt_frames = list(pre_buf)
                    stt_frames.append(chunk.copy())
                    deadline = time.time() + STT_WINDOW

                    # Collect audio until silence or time window expires
                    silence_chunks = 0
                    silence_threshold = max(ambient * 1.25 + 30.0, 120.0)
                    while time.time() < deadline:
                        c, _ = stream.read(CHUNK_SIZE)
                        try:
                            from core.NativeEngine import compute_audio_rms
                            r2 = compute_audio_rms(c)
                        except Exception:
                            r2 = _rms(c)
                        stt_frames.append(c.copy())
                        if r2 < silence_threshold:
                            silence_chunks += 1
                        else:
                            silence_chunks = 0
                        if silence_chunks >= 6:   # ~0.5 s of silence
                            break

                    # Run STT on collected audio
                    phrase = _try_recognize_phrase(stt_frames)
                    print(f"[WakeWord] Heard: '{phrase}'")
                    if any(wp in phrase for wp in WAKE_PHRASES):
                        self._fire(f"phrase='{phrase}'")
                        pre_buf.clear()
                        time.sleep(COOLDOWN_SECONDS)
                        ambient = _calibrate_ambient(stream)
                        voice_trigger = max(ambient * 1.8 + 60.0, 180.0)
                        continue

                pre_buf.append(chunk.copy())


# ──────────────────────────────────────────────────────────────────────────────
# Public API
# ──────────────────────────────────────────────────────────────────────────────

_detector_threads: list[threading.Thread] = []


def start_wake_word_listener(daemon: bool = True, on_wake=None) -> threading.Thread:
    """
    Start wake-word background thread(s) across all active/configured microphones.
    Safe to call multiple times — only starts if no detector thread is alive.

    on_wake : callable(reason: str), optional
        Called every time a wake event fires (spoken phrase or double-clap).
        Use this to speak a greeting, show a UI message, etc.
    """
    global _detector_threads
    alive = [t for t in _detector_threads if t.is_alive()]
    if alive:
        return alive[0]

    from core.MicUtils import get_mic_device_indices
    devices = get_mic_device_indices()
    _detector_threads = []
    for dev in devices:
        detector = _WakeWordDetector(device_index=dev, on_wake=on_wake)
        t = threading.Thread(
            target=detector.run,
            name=f"WakeWordDetector-{dev}",
            daemon=daemon,
        )
        t.start()
        _detector_threads.append(t)
    return _detector_threads[0]


def wait_for_wake(timeout: float | None = None) -> bool:
    """
    Block until a wake event fires (or timeout expires).
    Returns True if woken, False if timed out.
    Automatically clears the event before returning True.
    """
    fired = WAKE_EVENT.wait(timeout=timeout)
    if fired:
        WAKE_EVENT.clear()
    return fired


# ──────────────────────────────────────────────────────────────────────────────
# Standalone test
# ──────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=== WakeWord Standalone Test ===")
    print("Say 'Hey JARVIS' or 'Hello JARVIS', or give two quick claps.")
    print("Press Ctrl+C to exit.\n")

    start_wake_word_listener(daemon=False)

    try:
        while True:
            if wait_for_wake(timeout=1.0):
                print(">>> WAKE EVENT received!  JARVIS is now listening …\n")
    except KeyboardInterrupt:
        print("\n[WakeWord] Test ended.")
