"""Thread-safe, process-wide webcam broker for J.A.R.V.I.S.

Only this module may create a ``cv2.VideoCapture`` handle. Presence Sentinel,
Face Recognition, and Gesture Control acquire named references and serialize
frame reads through this centralized broker.

Includes a background capture worker that streams at high FPS and caches the latest
frame, allowing multiple sentinels to consume frames concurrently without DirectShow
device lock conflicts or frame starvation.
"""
from __future__ import annotations

import os
import time
import threading
from typing import Dict, Optional, Tuple, Any

try:
    import cv2  # type: ignore
    _CV2_AVAILABLE = True
except ImportError:  # vision support is optional
    cv2 = None  # type: ignore
    _CV2_AVAILABLE = False

_lock = threading.RLock()
_cap: Any = None
_cap_index = -1
_holders: Dict[str, int] = {}
_last_backend = ""
_read_failures = 0

# Broadcast caching
_latest_frame: Any = None
_latest_frame_time: float = 0.0
_frame_seq: int = 0
_worker_thread: Optional[threading.Thread] = None
_worker_stop = threading.Event()


def cv2_available() -> bool:
    return _CV2_AVAILABLE


def _suppress_camera_driver_noise() -> None:
    """Silence repetitive OpenCV backend logs; real failures are handled below."""
    if not _CV2_AVAILABLE:
        return
    try:
        utils = getattr(cv2, "utils", None)
        logging = getattr(utils, "logging", None) if utils is not None else None
        if logging is not None and hasattr(logging, "setLogLevel"):
            logging.setLogLevel(logging.LOG_LEVEL_ERROR)
    except Exception:
        pass


def _forced_index() -> Optional[int]:
    value = os.getenv("CAMERA_INDEX", "").strip()
    if not value:
        return None
    try:
        index = int(value)
        return index if index >= 0 else None
    except ValueError:
        return None


def _forced_backend() -> Optional[Tuple[Optional[int], str]]:
    value = os.getenv("CAMERA_BACKEND", "").strip().upper()
    if not value or value == "DEFAULT":
        return None
    if value == "MSMF" and hasattr(cv2, "CAP_MSMF"):
        return cv2.CAP_MSMF, "MSMF (forced)"
    if value == "DSHOW" and hasattr(cv2, "CAP_DSHOW"):
        return cv2.CAP_DSHOW, "DSHOW (forced)"
    return None


def _probe_list() -> list[Tuple[int, Optional[int], str]]:
    forced_backend = _forced_backend()
    if forced_backend is not None:
        backend, backend_name = forced_backend
        index = _forced_index()
        return [(index if index is not None else 0, backend, backend_name)]

    forced = _forced_index()
    if forced is not None:
        probes = [(forced, None, "DEFAULT")]
        if os.name == "nt" and hasattr(cv2, "CAP_DSHOW"):
            probes.append((forced, cv2.CAP_DSHOW, "DSHOW"))
        if os.name == "nt" and hasattr(cv2, "CAP_MSMF"):
            probes.append((forced, cv2.CAP_MSMF, "MSMF"))
        return probes

    probes: list[Tuple[int, Optional[int], str]] = []
    if os.name == "nt":
        if hasattr(cv2, "CAP_DSHOW"):
            probes.extend([
                (0, cv2.CAP_DSHOW, "DSHOW"),
                (1, cv2.CAP_DSHOW, "DSHOW"),
                (2, cv2.CAP_DSHOW, "DSHOW"),
            ])
        if hasattr(cv2, "CAP_MSMF"):
            probes.append((0, cv2.CAP_MSMF, "MSMF"))
        probes.append((0, None, "DEFAULT"))
    else:
        probes.extend([
            (0, None, "DEFAULT"),
            (1, None, "DEFAULT"),
            (2, None, "DEFAULT"),
        ])
    return probes


def open_camera(width: Optional[int] = None, height: Optional[int] = None,
                label: str = "") -> Tuple[Any, int]:
    """Open and warm up the best configured camera; returns ``(cap, index)``."""
    if not _CV2_AVAILABLE:
        return None, -1

    _suppress_camera_driver_noise()
    tag = f"[{label}] " if label else ""
    for index, backend, backend_name in _probe_list():
        cap = None
        try:
            cap = cv2.VideoCapture(index) if backend is None else cv2.VideoCapture(index, backend)
            if not cap or not cap.isOpened():
                if cap:
                    cap.release()
                continue

            frame_ready = False
            for _ in range(4):
                ok, frame = cap.read()
                if ok and frame is not None:
                    frame_ready = True
                    break
            if not frame_ready:
                cap.release()
                continue

            if width:
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, int(width))
            if height:
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, int(height))
            print(f"{tag}[CameraUtils] Camera opened: index={index}, backend={backend_name}.")
            return cap, index
        except Exception as exc:
            try:
                if cap:
                    cap.release()
            except Exception:
                pass
            print(f"{tag}[CameraUtils] Camera probe {index}/{backend_name} failed: {exc}")

    print(f"{tag}[CameraUtils] No usable camera found.")
    return None, -1


def _broker_capture_loop():
    """Background streaming thread that continuously grabs latest frame."""
    global _latest_frame, _latest_frame_time, _frame_seq, _read_failures, _cap, _cap_index, _last_backend
    while not _worker_stop.is_set():
        with _lock:
            if not _holders or _cap is None:
                pass
            else:
                try:
                    if _cap.isOpened():
                        ok, frame = _cap.read()
                        if ok and frame is not None:
                            _latest_frame = frame
                            _latest_frame_time = time.time()
                            _frame_seq += 1
                            _read_failures = 0
                        else:
                            _read_failures += 1
                except Exception:
                    _read_failures += 1

                if _read_failures >= 6:
                    _read_failures = 0
                    try:
                        _cap.release()
                    except Exception:
                        pass
                    replacement, index = open_camera(label="CameraBroker auto-recovery")
                    if replacement is not None:
                        _cap = replacement
                        _cap_index = index
                        _last_backend = "broker-recovery"
        time.sleep(0.03)  # ~30 FPS


def _ensure_worker_running():
    global _worker_thread
    if _worker_thread is None or not _worker_thread.is_alive():
        _worker_stop.clear()
        _worker_thread = threading.Thread(target=_broker_capture_loop, daemon=True, name="CameraBrokerThread")
        _worker_thread.start()


def acquire(label: str = "unknown", width: Optional[int] = None,
            height: Optional[int] = None) -> int:
    """Acquire a reference to the shared webcam; repeated labels are counted."""
    global _cap, _cap_index, _last_backend, _read_failures
    owner = (label or "unknown").strip() or "unknown"
    with _lock:
        _read_failures = 0
        if _cap is not None:
            try:
                if _cap.isOpened():
                    _holders[owner] = _holders.get(owner, 0) + 1
                    _ensure_worker_running()
                    return _cap_index
            except Exception:
                pass
            try:
                _cap.release()
            except Exception:
                pass
            _cap = None
            _cap_index = -1
            _last_backend = ""
            _holders.clear()

        try:
            cap, index = open_camera(width=width, height=height, label=owner)
        except Exception as exc:
            print(f"[{owner}] [CameraUtils] Camera acquisition failed: {exc}")
            return -1
        if cap is None:
            return -1
        _cap = cap
        _cap_index = index
        _holders[owner] = _holders.get(owner, 0) + 1
        _last_backend = "auto"
        _ensure_worker_running()
        return index


def get_latest_frame(copy: bool = True) -> Tuple[bool, Any]:
    """Returns the latest buffered frame instantaneously without blocking."""
    with _lock:
        if _latest_frame is not None and time.time() - _latest_frame_time < 2.0:
            return True, (_latest_frame.copy() if copy else _latest_frame)
    return read_frame()


def read_frame() -> Tuple[bool, Any]:
    """Read one frame under the broker lock; returns ``(False, None)`` on failure."""
    global _read_failures, _latest_frame, _latest_frame_time, _frame_seq, _cap, _cap_index, _last_backend
    with _lock:
        if _latest_frame is not None and (time.time() - _latest_frame_time) < 0.2:
            return True, _latest_frame.copy()
        if _cap is None:
            return False, None
        try:
            if not _cap.isOpened():
                return False, None
            ok, frame = _cap.read()
            if ok and frame is not None:
                _latest_frame = frame
                _latest_frame_time = time.time()
                _frame_seq += 1
                _read_failures = 0
                return True, frame.copy()

            _read_failures += 1
            if _read_failures >= 4:
                _read_failures = 0
                try:
                    _cap.release()
                except Exception:
                    pass
                replacement, index = open_camera(label="CameraUtils recovery")
                if replacement is not None:
                    _cap = replacement
                    _cap_index = index
                    _last_backend = "auto-recovery"
                else:
                    _cap = None
                    _cap_index = -1
                    _last_backend = ""
                    _holders.clear()
            return False, None
        except Exception:
            return False, None


def release(label: str = "unknown") -> None:
    """Release one reference held by ``label``; close the device at zero refs."""
    global _cap, _cap_index, _last_backend, _latest_frame
    owner = (label or "unknown").strip() or "unknown"
    with _lock:
        count = _holders.get(owner, 0)
        if count <= 1:
            _holders.pop(owner, None)
        else:
            _holders[owner] = count - 1

        if not _holders and _cap is not None:
            try:
                _cap.release()
            except Exception:
                pass
            _cap = None
            _cap_index = -1
            _last_backend = ""
            _latest_frame = None


def set_prop(prop_id: int, value: float) -> bool:
    with _lock:
        if _cap is None:
            return False
        try:
            return bool(_cap.set(prop_id, value))
        except Exception:
            return False


def is_shared_camera_open() -> bool:
    with _lock:
        try:
            return bool(_cap is not None and _cap.isOpened())
        except Exception:
            return False


def get_camera_status() -> dict:
    with _lock:
        return {
            "available": is_shared_camera_open(),
            "index": _cap_index,
            "reference_count": sum(_holders.values()),
            "holders": dict(_holders),
            "backend": _last_backend,
            "frame_seq": _frame_seq,
            "latest_age": round(time.time() - _latest_frame_time, 2) if _latest_frame_time else None,
        }


def list_cameras(max_index: int = 5) -> list[int]:
    global _cap, _cap_index, _last_backend
    if not _CV2_AVAILABLE:
        print("OpenCV is not installed.")
        return []

    with _lock:
        if _cap is not None:
            try:
                if _cap.isOpened():
                    print("A J.A.R.V.I.S feature currently owns the webcam. Stop camera services before scanning indices.")
                    return []
            except Exception:
                pass
            try:
                _cap.release()
            except Exception:
                pass
            _cap = None
            _cap_index = -1
            _last_backend = ""
            _holders.clear()

        found: list[int] = []
        for index in range(max(0, int(max_index)) + 1):
            cap = None
            try:
                cap = cv2.VideoCapture(index)
                opened = bool(cap and cap.isOpened())
                ok, frame = cap.read() if opened else (False, None)
                if ok and frame is not None:
                    found.append(index)
                    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                    print(f"index={index}: frame_ok=True size={width}x{height}")
                else:
                    print(f"index={index}: available=False")
            except Exception as exc:
                print(f"index={index}: probe error: {exc}")
            finally:
                try:
                    if cap:
                        cap.release()
                except Exception:
                    pass
        return found


def close_all() -> None:
    """Force-close the shared device. Intended for application shutdown and tests."""
    global _cap, _cap_index, _last_backend, _read_failures, _latest_frame
    with _lock:
        _worker_stop.set()
        _read_failures = 0
        try:
            if _cap is not None:
                _cap.release()
        except Exception:
            pass
        _cap = None
        _cap_index = -1
        _last_backend = ""
        _latest_frame = None
        _holders.clear()
