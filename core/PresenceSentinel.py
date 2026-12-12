"""
core/PresenceSentinel.py — J.A.R.V.I.S Presence Detection & Auto-Lock
Monitors user presence via webcam using lightweight OpenCV Haar Cascades (1% CPU).
Features:
- Walk-Away Auto-Lock: Locks workstation when face is absent for lock_timeout seconds.
- Welcome Back Protocol: Welcomes the user when returning to their workstation.
- Posture & Ergonomics Reminder: Advises a stretch after continuous sitting >90 min.
- Graceful Hardware Fallback: Disables cleanly if no camera is available.
"""

import os
import sys
import time
import ctypes
import threading
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

_sentinel_thread = None
_sentinel_stop = threading.Event()
_sentinel_lifecycle_lock = threading.Lock()
_presence_state = {
    "camera_available": False,
    "user_present": True,
    "session_start_time": time.time(),
    "last_seen_time": time.time(),
    "last_away_time": None,
    "auto_lock_enabled": False,
    "continuous_minutes": 0.0,
    "status": "Initializing",
}


def lock_workstation() -> bool:
    """Locks the Windows session using user32.dll."""
    try:
        return bool(ctypes.windll.user32.LockWorkStation())
    except Exception as e:
        print(f"[PresenceSentinel] LockWorkStation error: {e}")
        return False


def get_presence_status() -> dict:
    """Returns current presence detection status and metrics."""
    return dict(_presence_state)


def set_auto_lock(enabled: bool):
    """Enable or disable automatic workstation locking."""
    _presence_state["auto_lock_enabled"] = enabled


def _sentinel_loop(alert_callback=None, lock_timeout: int = 45, check_interval: float = 2.5):
    """Low-overhead background loop sampling webcam every check_interval seconds."""
    global _presence_state
    try:
        import cv2
    except ImportError:
        _presence_state["camera_available"] = False
        _presence_state["status"] = "OpenCV not installed"
        print("[PresenceSentinel] OpenCV is not available.")
        return

    # Load Haar cascade
    cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
    if not os.path.exists(cascade_path):
        _presence_state["camera_available"] = False
        _presence_state["status"] = "Cascade file missing"
        return

    face_cascade = cv2.CascadeClassifier(cascade_path)

    # Acquires a reference to the shared camera (see core/CameraUtils.py).
    # Uses acquire()/read_frame()/release() rather than its own
    # cv2.VideoCapture so it can run at the same time as FaceRecognition or
    # GestureControl without two handles fighting over the same device.
    import core.CameraUtils as CameraUtils
    cam_idx = CameraUtils.acquire(label="PresenceSentinel")
    if cam_idx == -1:
        _presence_state["camera_available"] = False
        _presence_state["status"] = "No webcam detected (gracefully skipped)"
        print("[PresenceSentinel] No webcam found or camera access denied. Sentinel disabled.")
        return

    _presence_state["camera_available"] = True
    _presence_state["status"] = "Active"
    print("[PresenceSentinel] Webcam initialized. Presence Sentinel online.")

    was_away = False
    locked_this_away = False
    last_posture_reminder = time.time()
    continuous_presence_start = time.time()

    try:
        while not _sentinel_stop.is_set():
            ret, frame = CameraUtils.read_frame()
            if not ret or frame is None:
                time.sleep(check_interval)
                continue

            # Downscale frame for minimal CPU usage
            small = cv2.resize(frame, (320, 240))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            faces = face_cascade.detectMultiScale(
                gray, scaleFactor=1.3, minNeighbors=4, minSize=(30, 30)
            )

            user_seen = len(faces) > 0
            now = time.time()

            if user_seen:
                _presence_state["user_present"] = True
                _presence_state["last_seen_time"] = now

                # Welcome Back check
                if was_away:
                    away_duration = round(now - (_presence_state["last_away_time"] or now))
                    was_away = False
                    locked_this_away = False
                    continuous_presence_start = now
                    msg = f"Welcome back to your workstation, Sir. All systems standing by."
                    print(f"[PresenceSentinel] {msg} (Away for {away_duration}s)")
                    if alert_callback:
                        try:
                            alert_callback(msg)
                        except Exception:
                            pass

                # Posture / Break check (>90 minutes continuous)
                sitting_seconds = now - continuous_presence_start
                _presence_state["continuous_minutes"] = round(sitting_seconds / 60, 1)
                if sitting_seconds >= 5400 and (now - last_posture_reminder > 3600):
                    last_posture_reminder = now
                    posture_msg = (
                        "Sir, you have been engaged at your console for over 90 minutes. "
                        "A momentary break and posture reset is strongly recommended."
                    )
                    print(f"[PresenceSentinel] {posture_msg}")
                    if alert_callback:
                        try:
                            alert_callback(posture_msg)
                        except Exception:
                            pass

            else:
                # User not detected in this frame
                time_since_seen = now - _presence_state["last_seen_time"]

                if time_since_seen >= 10 and not was_away:
                    was_away = True
                    _presence_state["user_present"] = False
                    _presence_state["last_away_time"] = now

                # Walk-Away Auto-Lock check
                if _presence_state["auto_lock_enabled"] and time_since_seen >= lock_timeout and not locked_this_away:
                    print(f"[PresenceSentinel] User absent for {round(time_since_seen)}s. Locking workstation...")
                    locked_this_away = True
                    lock_workstation()

            time.sleep(check_interval)

    finally:
        CameraUtils.release(label="PresenceSentinel")
        _presence_state["camera_available"] = False
        _presence_state["status"] = "Stopped"
        print("[PresenceSentinel] Shared camera reference released; Sentinel stopped.")


def start_presence_sentinel(alert_callback=None, auto_lock: bool = False, lock_timeout: int = 45):
    """Start the presence worker once; a stopping worker must exit before restart."""
    global _sentinel_thread
    with _sentinel_lifecycle_lock:
        if _sentinel_thread and _sentinel_thread.is_alive():
            return False
        _sentinel_stop.clear()
        _presence_state["auto_lock_enabled"] = bool(auto_lock)
        _presence_state["status"] = "Starting"
        _sentinel_thread = threading.Thread(
            target=_sentinel_loop,
            kwargs={"alert_callback": alert_callback, "lock_timeout": lock_timeout},
            daemon=True,
            name="PresenceSentinel",
        )
        _sentinel_thread.start()
    return True


def stop_presence_sentinel(timeout: float = 5.0):
    """Signal the presence worker and wait briefly for it to release its camera reference."""
    with _sentinel_lifecycle_lock:
        _sentinel_stop.set()
        thread = _sentinel_thread
    if thread and thread.is_alive() and thread is not threading.current_thread():
        thread.join(timeout=max(0.0, float(timeout)))
    return not bool(thread and thread.is_alive())


def handle_presence_query(query: str) -> str:
    """Intent dispatcher for voice/text commands regarding presence & security."""
    q = query.lower()
    if any(w in q for w in ["enable auto lock", "turn on auto lock", "activate auto lock"]):
        set_auto_lock(True)
        return "Auto-lock protocol engaged, Sir. Workstation will lock after 45 seconds of absence."
    elif any(w in q for w in ["disable auto lock", "turn off auto lock", "deactivate auto lock"]):
        set_auto_lock(False)
        return "Auto-lock protocol disengaged, Sir."
    elif any(w in q for w in ["lock workstation", "lock computer", "lock pc", "lock screen"]):
        lock_workstation()
        return "Locking workstation now, Sir."
    else:
        st = get_presence_status()
        state = "Present" if st["user_present"] else "Away"
        lock_st = "Enabled" if st["auto_lock_enabled"] else "Disabled"
        return (
            f"Presence Sentinel Status, Sir:\n"
            f"• Camera: {'Available' if st['camera_available'] else 'Unavailable / Offline'}\n"
            f"• User State: {state}\n"
            f"• Continuous Work Time: {st['continuous_minutes']} minutes\n"
            f"• Walk-Away Auto-Lock: {lock_st}"
        )


if __name__ == "__main__":
    start_presence_sentinel(alert_callback=lambda msg: print(f"ALERT: {msg}"), auto_lock=False)
    time.sleep(6)
    stop_presence_sentinel()
