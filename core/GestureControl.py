"""
core/GestureControl.py — J.A.R.V.I.S Gesture Control Module
=============================================================
Real-time hand gesture recognition via MediaPipe Hands (webcam).
Maps six gestures to JARVIS actions without conflicting with PresenceSentinel.

Supported gestures:
  👍  Thumbs Up      → gesture_confirm    (resolve pending TaskManager approval as "yes")
  🤚  Open Palm      → gesture_stop       (set global stop flag / cancel current task)
  ✌️  Peace / Victory→ gesture_screenshot (trigger CaptureScreen)
  ✊  Fist           → gesture_mute       (toggle mic mute)
  👆  Point Up       → gesture_wake       (set WakeWord.WAKE_EVENT)
  🤙  Shaka / Call Me→ gesture_volume_up  (increase system volume)

Environment variables
---------------------
  GESTURE_CONTROL_ENABLED  : "true" / "1" to activate (default False for safety)

Usage
-----
  from core.GestureControl import start_gesture_listener, stop_gesture_listener

  def on_gesture(name):
      print(f"Gesture fired: {name}")

  start_gesture_listener(action_callback=on_gesture)
  ...
  stop_gesture_listener()
"""

import os
import sys
import time
import threading
from pathlib import Path

# ── project root on sys.path ────────────────────────────────────────────────
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

# ── optional heavy imports (all inside try/except) ───────────────────────────
try:
    import mediapipe as mp
    _MP_AVAILABLE = True
except ImportError:
    _MP_AVAILABLE = False

try:
    import cv2
    _CV2_AVAILABLE = True
except ImportError:
    _CV2_AVAILABLE = False

# ── module-level state ───────────────────────────────────────────────────────
_gesture_thread: threading.Thread | None = None
_gesture_stop   = threading.Event()
_gesture_lifecycle_lock = threading.Lock()
_gesture_state  = {
    "active":                False,
    "last_gesture":          None,
    "gestures_detected_count": 0,
    "status":                "Idle",
}

# Global stop flag that other modules can inspect
GESTURE_STOP_FLAG = threading.Event()

# ── MediaPipe landmark indices ───────────────────────────────────────────────
# (see https://developers.google.com/mediapipe/solutions/vision/hand_landmarker)
WRIST        = 0
THUMB_CMC    = 1; THUMB_MCP = 2; THUMB_IP = 3; THUMB_TIP = 4
INDEX_MCP    = 5; INDEX_PIP = 6; INDEX_DIP = 7;  INDEX_TIP = 8
MIDDLE_MCP   = 9; MIDDLE_PIP = 10; MIDDLE_DIP = 11; MIDDLE_TIP = 12
RING_MCP     = 13; RING_PIP = 14; RING_DIP = 15; RING_TIP = 16
PINKY_MCP    = 17; PINKY_PIP = 18; PINKY_DIP = 19; PINKY_TIP = 20


# ── gesture geometry helpers ─────────────────────────────────────────────────

def _finger_extended(lm, tip: int, pip: int) -> bool:
    """True when a non-thumb finger tip is above its PIP joint (y decreases upward)."""
    return lm[tip].y < lm[pip].y


def _thumb_extended(lm, hand_label: str = "Right") -> bool:
    """
    True when thumb tip is extended sideways from the IP joint.
    For a right hand the tip x should be greater than ip x.
    For a left hand it's the opposite (mirrored image).
    MediaPipe returns landmark coords in image space (0..1).
    When the camera image is NOT flipped, 'Right' hand appears on the LEFT side.
    We handle both by checking direction against hand_label.
    """
    tip_x = lm[THUMB_TIP].x
    ip_x  = lm[THUMB_IP].x
    if hand_label == "Right":
        return tip_x < ip_x   # in image space (un-flipped) right hand thumb goes left
    else:
        return tip_x > ip_x


def _classify_gesture(lm, hand_label: str = "Right") -> str | None:
    """
    Classify hand landmarks into one of six gesture names, or None.
    Returns the gesture string key or None if unrecognised.
    """
    thumb  = _thumb_extended(lm, hand_label)
    index  = _finger_extended(lm, INDEX_TIP,  INDEX_PIP)
    middle = _finger_extended(lm, MIDDLE_TIP, MIDDLE_PIP)
    ring   = _finger_extended(lm, RING_TIP,   RING_PIP)
    pinky  = _finger_extended(lm, PINKY_TIP,  PINKY_PIP)

    # ✊ Fist — all fingers closed (thumb may or may not wrap)
    if not index and not middle and not ring and not pinky:
        return "gesture_mute"

    # 🤚 Open Palm — all five extended
    if thumb and index and middle and ring and pinky:
        return "gesture_stop"

    # 👍 Thumbs Up — only thumb extended, all fingers closed
    if thumb and not index and not middle and not ring and not pinky:
        return "gesture_confirm"

    # 👆 Pointing Up — only index finger extended
    if not thumb and index and not middle and not ring and not pinky:
        return "gesture_wake"

    # ✌️ Peace/Victory — index + middle up, others down
    if not thumb and index and middle and not ring and not pinky:
        return "gesture_screenshot"

    # 🤙 Shaka / Call Me — thumb + pinky up, rest down
    if thumb and not index and not middle and not ring and pinky:
        return "gesture_volume_up"

    return None


# ── default callback (integrates with JARVIS subsystems) ────────────────────

def _default_action_callback(gesture_name: str):
    """
    Built-in handler that connects gestures to live JARVIS subsystems.
    Wrapped in individual try/except so one missing module never breaks others.
    """
    print(f"[GestureControl] Gesture fired → {gesture_name}")

    if gesture_name == "gesture_confirm":
        try:
            from core.TaskManager import has_pending_approval, resolve_pending
            if has_pending_approval():
                result = resolve_pending("yes")
                print(f"[GestureControl] TaskManager resolved: {result}")
        except Exception as e:
            print(f"[GestureControl] gesture_confirm integration error: {e}")

    elif gesture_name == "gesture_stop":
        GESTURE_STOP_FLAG.set()
        print("[GestureControl] GESTURE_STOP_FLAG set — tasks should cancel.")

    elif gesture_name == "gesture_screenshot":
        try:
            # Try Vision.CaptureScreen, then DesktopController, then pyautogui fallback
            captured = False
            try:
                from core.Vision import CaptureScreen
                CaptureScreen()
                captured = True
            except Exception:
                pass
            if not captured:
                try:
                    import pyautogui, datetime
                    fname = f"screenshot_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                    pyautogui.screenshot(fname)
                    print(f"[GestureControl] Screenshot saved: {fname}")
                    captured = True
                except Exception:
                    pass
            if not captured:
                print("[GestureControl] No screenshot backend available.")
        except Exception as e:
            print(f"[GestureControl] gesture_screenshot error: {e}")

    elif gesture_name == "gesture_mute":
        try:
            # Toggle mute via pycaw (Windows Core Audio API)
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
            from ctypes import cast, POINTER
            from comtypes import CLSCTX_ALL
            devices = AudioUtilities.GetSpeakers()
            iface  = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            volume = cast(iface, POINTER(IAudioEndpointVolume))
            current_mute = volume.GetMute()
            volume.SetMute(not current_mute, None)
            state = "muted" if not current_mute else "unmuted"
            print(f"[GestureControl] Microphone {state} via gesture.")
        except Exception as e:
            print(f"[GestureControl] gesture_mute fallback: {e}")

    elif gesture_name == "gesture_wake":
        try:
            from core.WakeWord import WAKE_EVENT
            WAKE_EVENT.set()
            print("[GestureControl] WakeWord.WAKE_EVENT set via gesture.")
        except Exception as e:
            print(f"[GestureControl] gesture_wake error: {e}")

    elif gesture_name == "gesture_volume_up":
        try:
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
            from ctypes import cast, POINTER
            from comtypes import CLSCTX_ALL
            devices = AudioUtilities.GetSpeakers()
            iface  = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            volume = cast(iface, POINTER(IAudioEndpointVolume))
            current = volume.GetMasterVolumeLevelScalar()
            volume.SetMasterVolumeLevelScalar(min(1.0, current + 0.10), None)
            print(f"[GestureControl] Volume increased to {min(100, int((current + 0.10) * 100))}%")
        except Exception as e:
            # Fallback: Windows nircmd or os-level
            try:
                import subprocess
                subprocess.run(
                    ["powershell", "-c",
                     "(New-Object -ComObject WScript.Shell).SendKeys([char]175)"],
                    capture_output=True
                )
            except Exception:
                pass
            print(f"[GestureControl] gesture_volume_up fallback: {e}")


# ── background listener loop ─────────────────────────────────────────────────

def _gesture_loop(action_callback=None):
    """
    Main loop: captures webcam frames, runs MediaPipe Hands, classifies gesture,
    applies debounce (0.5 s hold) and cooldown (2 s between triggers).
    """
    global _gesture_state

    if not _MP_AVAILABLE:
        _gesture_state["status"] = "MediaPipe not installed"
        print("[GestureControl] mediapipe not installed — gesture control unavailable.")
        return
    if not _CV2_AVAILABLE:
        _gesture_state["status"] = "OpenCV (cv2) not installed"
        print("[GestureControl] cv2 not installed — gesture control unavailable.")
        return

    callback = action_callback or _default_action_callback

    # ── MediaPipe setup ──────────────────────────────────────────────────────
    mp_hands    = mp.solutions.hands
    hands_model = mp_hands.Hands(
        static_image_mode=False,
        max_num_hands=1,
        min_detection_confidence=0.65,
        min_tracking_confidence=0.55,
    )

    # ── Camera open ──────────────────────────────────────────────────────────
    # Acquires a reference to the shared camera (see core/CameraUtils.py) so
    # this can run alongside PresenceSentinel / FaceRecognition without two
    # independent handles fighting over the same physical device.
    import core.CameraUtils as CameraUtils
    cam_idx = CameraUtils.acquire(label="GestureControl", width=320, height=240)

    if cam_idx == -1:
        _gesture_state["status"] = "No webcam available"
        print("[GestureControl] Could not open webcam — gesture control disabled.")
        hands_model.close()
        return

    CameraUtils.set_prop(cv2.CAP_PROP_FPS, 15)

    _gesture_state["active"] = True
    _gesture_state["status"] = "Active"
    print("[GestureControl] Webcam open. Gesture listener online.")

    # ── debounce / cooldown state ────────────────────────────────────────────
    DEBOUNCE_SECS = 0.5    # gesture must be held this long before firing
    COOLDOWN_SECS = 2.0    # minimum gap between any two triggers
    _candidate_gesture   = None
    _candidate_start     = 0.0
    _last_trigger_time   = 0.0

    try:
        while not _gesture_stop.is_set():
            ret, frame = CameraUtils.read_frame()
            if not ret or frame is None:
                time.sleep(0.05)
                continue

            # Convert to RGB for MediaPipe (no flip needed — we handle handedness)
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            rgb.flags.writeable = False
            results = hands_model.process(rgb)

            now = time.time()
            detected = None

            if results.multi_hand_landmarks and results.multi_handedness:
                for hand_landmarks, handedness in zip(
                    results.multi_hand_landmarks, results.multi_handedness
                ):
                    label = handedness.classification[0].label   # "Left" or "Right"
                    lm    = hand_landmarks.landmark
                    detected = _classify_gesture(lm, hand_label=label)
                    break   # first hand only

            # ── debounce logic ───────────────────────────────────────────────
            if detected is None:
                _candidate_gesture = None
                _candidate_start   = 0.0
            else:
                if detected != _candidate_gesture:
                    _candidate_gesture = detected
                    _candidate_start   = now
                else:
                    # Same gesture held — check if debounce threshold met
                    held_for = now - _candidate_start
                    if held_for >= DEBOUNCE_SECS:
                        # Check cooldown
                        if now - _last_trigger_time >= COOLDOWN_SECS:
                            _last_trigger_time = now
                            _candidate_gesture = None   # reset so it must be re-held
                            _candidate_start   = 0.0

                            # Update state
                            _gesture_state["last_gesture"] = detected
                            _gesture_state["gestures_detected_count"] += 1

                            # Fire callback (in this thread — callback should be fast)
                            try:
                                callback(detected)
                            except Exception as cb_err:
                                print(f"[GestureControl] callback error: {cb_err}")

            # ~15 fps without busy-wait
            time.sleep(0.065)

    except Exception as e:
        print(f"[GestureControl] Loop error: {e}")
    finally:
        CameraUtils.release(label="GestureControl")
        hands_model.close()
        _gesture_state["active"] = False
        _gesture_state["status"] = "Stopped"
        print("[GestureControl] Camera released. Gesture listener offline.")


# ── public API ───────────────────────────────────────────────────────────────

def start_gesture_listener(action_callback=None) -> bool:
    """Start the opt-in gesture worker exactly once."""
    global _gesture_thread

    enabled = os.environ.get("GESTURE_CONTROL_ENABLED", "false").strip().lower()
    if enabled not in ("1", "true", "yes"):
        print(
            "[GestureControl] Gesture control is disabled. "
            "Set GESTURE_CONTROL_ENABLED=true in your .env to enable."
        )
        return False

    with _gesture_lifecycle_lock:
        if _gesture_thread and _gesture_thread.is_alive():
            print("[GestureControl] Listener already running or still stopping.")
            return True
        _gesture_stop.clear()
        GESTURE_STOP_FLAG.clear()
        _gesture_thread = threading.Thread(
            target=_gesture_loop,
            args=(action_callback,),
            daemon=True,
            name="GestureControlThread",
        )
        _gesture_thread.start()
    return True



def stop_gesture_listener(timeout: float = 5.0) -> bool:
    """Stop the camera worker and wait for it to release its shared camera handle."""
    _gesture_stop.set()
    GESTURE_STOP_FLAG.set()
    thread = _gesture_thread
    if thread and thread.is_alive() and thread is not threading.current_thread():
        thread.join(timeout=max(0.0, float(timeout)))
    return not bool(thread and thread.is_alive())


def get_gesture_status() -> dict:
    return dict(_gesture_state)


def handle_gesture_query(query: str) -> str:
    q = str(query or "").lower()
    if "status" in q:
        return f"Gesture control status: {get_gesture_status()}"
    if "stop" in q or "disable" in q:
        return "Gesture listener stopped, Sir." if stop_gesture_listener() else "Gesture listener is still stopping, Sir."
    if "start" in q or "enable" in q:
        return "Gesture listener started, Sir." if start_gesture_listener() else "Gesture control is disabled. Set GESTURE_CONTROL_ENABLED=true in .env first, Sir."
    return "Gesture control can be enabled, disabled, or checked for status, Sir."
