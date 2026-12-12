"""
core/FaceRecognition.py — J.A.R.V.I.S Face Recognition & Object Detection
==========================================================================
Provides real-time face detection (Haar Cascade), owner face recognition
(LBPH), and optional object detection (YOLOv3-tiny / MobileNet-SSD via
cv2.dnn).

Camera Conflict Strategy
------------------------
Camera access is coordinated through core.CameraUtils, which owns the
process-wide VideoCapture handle shared by all camera-dependent modules.

Environment / Data Files
------------------------
data/faces/face_model.xml   – trained LBPH model (created by train_owner_face())
data/faces/face_labels.json – label→name mapping (created by train_owner_face())

Optional Object Detection Model Files (download separately):
  data/faces/yolov3-tiny.cfg  + data/faces/yolov3-tiny.weights  → YOLOv3-tiny (preferred)
  data/faces/MobileNetSSD_deploy.prototxt + data/faces/MobileNetSSD_deploy.caffemodel
                                                      → MobileNet-SSD fallback

Public API
----------
  start_face_recognition_thread(alert_callback=None)
  train_owner_face(name="Owner")
  detect_faces_in_screenshot(image_path)
  get_recognition_status()
  handle_face_query(query)
"""

import os
import re
import sys
import time
import json
import threading
from pathlib import Path

# ---------------------------------------------------------------------------
# Optional heavyweight imports — module still loads without them
# ---------------------------------------------------------------------------
try:
    import cv2
    _CV2_AVAILABLE = True
except ImportError:
    _CV2_AVAILABLE = False

try:
    import numpy as np
    _NUMPY_AVAILABLE = True
except ImportError:
    _NUMPY_AVAILABLE = False

# ---------------------------------------------------------------------------
# Path setup
# ---------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent.parent
# Keep generated biometric files inside the existing lowercase data tree.
DATA_DIR = ROOT_DIR / "data" / "faces"
DATA_DIR.mkdir(parents=True, exist_ok=True)

MODEL_PATH  = DATA_DIR / "face_model.xml"
LABELS_PATH = DATA_DIR / "face_labels.json"

# Optional YOLO / MobileNet paths
YOLO_CFG     = DATA_DIR / "yolov3-tiny.cfg"
YOLO_WEIGHTS = DATA_DIR / "yolov3-tiny.weights"
YOLO_NAMES   = DATA_DIR / "coco.names"
MN_PROTO     = DATA_DIR / "MobileNetSSD_deploy.prototxt"
MN_MODEL     = DATA_DIR / "MobileNetSSD_deploy.caffemodel"

# ---------------------------------------------------------------------------
# COCO class list (fallback if coco.names is absent)
# ---------------------------------------------------------------------------
_COCO_CLASSES_DEFAULT = [
    "background", "aeroplane", "bicycle", "bird", "boat", "bottle", "bus",
    "car", "cat", "chair", "cow", "diningtable", "dog", "horse", "motorbike",
    "person", "pottedplant", "sheep", "sofa", "train", "tvmonitor",
]

# ---------------------------------------------------------------------------
# Module-level state
# ---------------------------------------------------------------------------
_fr_thread: threading.Thread | None = None
_fr_stop   = threading.Event()
_fr_lock   = threading.Lock()
_fr_lifecycle_lock = threading.Lock()

_status = {
    "camera_available": False,
    "camera_index":     -1,
    "faces_seen":       0,
    "last_event":       "Idle",
    "owner_trained":    False,
    "recognition_active": False,
    "object_detection": "unavailable",   # unavailable / yolo / mobilenet
}

# Tracks whether we have seen the owner recently (for welcome-back logic)
_owner_last_seen: float | None = None
_owner_was_away: bool = False

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _load_cascade() -> "cv2.CascadeClassifier | None":
    if not _CV2_AVAILABLE:
        return None
    cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    if not os.path.exists(cascade_path):
        return None
    cc = cv2.CascadeClassifier(cascade_path)
    return cc if not cc.empty() else None


def _normalize_face_roi(gray, x: int, y: int, w: int, h: int):
    """Normalize LBPH input dimensions so every training/prediction sample matches."""
    roi = gray[int(y):int(y) + int(h), int(x):int(x) + int(w)]
    if roi is None or getattr(roi, "size", 0) == 0:
        return None
    try:
        return cv2.resize(roi, (200, 200), interpolation=cv2.INTER_AREA)
    except Exception:
        return cv2.resize(roi, (200, 200))


def _load_recognizer():
    """Return a loaded LBPH recognizer + label map, or (None, {})."""
    if not _CV2_AVAILABLE:
        return None, {}
    try:
        recognizer = cv2.face.LBPHFaceRecognizer_create()
    except AttributeError:
        # opencv-python-headless builds sometimes lack the face module
        return None, {}

    if MODEL_PATH.exists() and LABELS_PATH.exists():
        try:
            recognizer.read(str(MODEL_PATH))
            with open(LABELS_PATH, "r") as f:
                labels = {int(k): v for k, v in json.load(f).items()}
            _status["owner_trained"] = True
            return recognizer, labels
        except Exception as e:
            print(f"[FaceRecognition] Could not load model: {e}")
    return None, {}


def _load_object_detector():
    """
    Try to load YOLOv3-tiny first, then MobileNet-SSD.
    Returns (net, output_names, class_names, backend_name) or (None,…).
    """
    if not (_CV2_AVAILABLE and _NUMPY_AVAILABLE):
        return None, [], [], "unavailable"

    # --- YOLOv3-tiny ---
    if YOLO_CFG.exists() and YOLO_WEIGHTS.exists():
        try:
            net = cv2.dnn.readNetFromDarknet(str(YOLO_CFG), str(YOLO_WEIGHTS))
            net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
            ln = net.getLayerNames()
            out_layers = [ln[i - 1] for i in net.getUnconnectedOutLayers().flatten()]
            if YOLO_NAMES.exists():
                with open(YOLO_NAMES) as f:
                    classes = [l.strip() for l in f.readlines()]
            else:
                classes = [f"class_{i}" for i in range(80)]
            print("[FaceRecognition] YOLOv3-tiny loaded for object detection.")
            return net, out_layers, classes, "yolo"
        except Exception as e:
            print(f"[FaceRecognition] YOLO load failed ({e}), trying MobileNet-SSD.")

    # --- MobileNet-SSD ---
    if MN_PROTO.exists() and MN_MODEL.exists():
        try:
            net = cv2.dnn.readNetFromCaffe(str(MN_PROTO), str(MN_MODEL))
            net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
            print("[FaceRecognition] MobileNet-SSD loaded for object detection.")
            return net, [], _COCO_CLASSES_DEFAULT, "mobilenet"
        except Exception as e:
            print(f"[FaceRecognition] MobileNet-SSD load failed ({e}).")

    return None, [], [], "unavailable"


def _detect_objects_yolo(frame, net, out_layers, classes, conf_thresh=0.45):
    """Run YOLO on frame, return list of {label, confidence, bbox}."""
    h, w = frame.shape[:2]
    blob = cv2.dnn.blobFromImage(frame, 1 / 255.0, (416, 416), swapRB=True, crop=False)
    net.setInput(blob)
    outputs = net.forward(out_layers)
    results = []
    for output in outputs:
        for det in output:
            scores = det[5:]
            class_id = int(np.argmax(scores))
            confidence = float(scores[class_id])
            if confidence >= conf_thresh:
                cx, cy, bw, bh = (det[:4] * np.array([w, h, w, h])).astype(int)
                x, y = cx - bw // 2, cy - bh // 2
                label = classes[class_id] if class_id < len(classes) else str(class_id)
                results.append({"label": label, "confidence": round(confidence, 3),
                                 "bbox": [int(x), int(y), int(bw), int(bh)]})
    return results


def _detect_objects_mobilenet(frame, net, classes, conf_thresh=0.45):
    """Run MobileNet-SSD on frame, return list of {label, confidence, bbox}."""
    h, w = frame.shape[:2]
    blob = cv2.dnn.blobFromImage(
        cv2.resize(frame, (300, 300)), 0.007843, (300, 300), 127.5)
    net.setInput(blob)
    detections = net.forward()
    results = []
    for i in range(detections.shape[2]):
        confidence = float(detections[0, 0, i, 2])
        if confidence >= conf_thresh:
            class_id = int(detections[0, 0, i, 1])
            box = detections[0, 0, i, 3:7] * np.array([w, h, w, h])
            x1, y1, x2, y2 = box.astype(int)
            label = classes[class_id] if class_id < len(classes) else str(class_id)
            results.append({"label": label, "confidence": round(confidence, 3),
                             "bbox": [int(x1), int(y1), int(x2 - x1), int(y2 - y1)]})
    return results


# ---------------------------------------------------------------------------
# Background recognition loop
# ---------------------------------------------------------------------------

def _recognition_loop(alert_callback=None, check_interval: float = 1.5):
    """
    Daemon thread: captures frames, detects faces, recognises owner,
    fires alert_callback for security or welcome-back events.
    """
    global _owner_last_seen, _owner_was_away

    cascade   = _load_cascade()
    recognizer, label_map = _load_recognizer()
    obj_net, out_layers, obj_classes, obj_backend = _load_object_detector()

    with _fr_lock:
        _status["object_detection"] = obj_backend

    if not cascade:
        with _fr_lock:
            _status["camera_available"] = False
            _status["recognition_active"] = False
            _status["last_event"] = "Haar cascade unavailable"
        print("[FaceRecognition] Haar cascade not available.")
        return

    import core.CameraUtils as CameraUtils
    cam_idx = CameraUtils.acquire(label="FaceRecognition")

    if cam_idx == -1:
        with _fr_lock:
            _status["camera_available"] = False
            _status["last_event"]       = "No camera available"
        print("[FaceRecognition] No webcam found. Face recognition disabled.")
        return

    with _fr_lock:
        _status["camera_available"]   = True
        _status["camera_index"]       = cam_idx
        _status["recognition_active"] = True
        _status["last_event"]         = "Active"

    print(f"[FaceRecognition] Recognition loop started (cam={cam_idx}).")
    _owner_last_seen = None
    _owner_was_away  = False
    unknown_alert_cooldown = 0.0
    UNKNOWN_COOLDOWN_SEC = 30.0

    try:
        while not _fr_stop.is_set():
            try:
                ret, frame = CameraUtils.read_frame()
            except Exception:
                time.sleep(check_interval)
                continue

            if not ret or frame is None:
                time.sleep(check_interval)
                continue

            small  = cv2.resize(frame, (320, 240))
            gray   = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            faces  = cascade.detectMultiScale(
                gray, scaleFactor=1.2, minNeighbors=5, minSize=(30, 30)
            )

            now = time.time()

            if len(faces) > 0:
                with _fr_lock:
                    _status["faces_seen"] += len(faces)

                for (x, y, w, h) in faces:
                    face_roi = _normalize_face_roi(gray, x, y, w, h)

                    # Classify face if recognizer is ready
                    identity  = "unknown"
                    confidence_val = 0.0
                    if recognizer and label_map:
                        try:
                            label_id, dist = recognizer.predict(face_roi)
                            # LBPH: lower distance = better match; ≤ 70 → confident
                            if dist <= 70 and label_id in label_map:
                                identity       = label_map[label_id].lower()
                                confidence_val = round(1 - dist / 100, 2)
                        except Exception:
                            pass

                    if identity == "owner":
                        _owner_last_seen = now
                        if _owner_was_away:
                            _owner_was_away = False
                            msg = "Welcome back, Sir. I have been expecting you."
                            print(f"[FaceRecognition] {msg}")
                            with _fr_lock:
                                _status["last_event"] = "Owner returned"
                            if alert_callback:
                                try:
                                    alert_callback(msg)
                                except Exception:
                                    pass
                    else:
                        # Unknown face
                        if now - unknown_alert_cooldown >= UNKNOWN_COOLDOWN_SEC:
                            unknown_alert_cooldown = now
                            msg = "Unknown person detected at your workstation, Sir."
                            print(f"[FaceRecognition] {msg}")
                            with _fr_lock:
                                _status["last_event"] = "Unknown face detected"
                            if alert_callback:
                                try:
                                    alert_callback(msg)
                                except Exception:
                                    pass

            else:
                # No face visible
                if _owner_last_seen and (now - _owner_last_seen) > 15:
                    _owner_was_away = True

            time.sleep(check_interval)

    finally:
        CameraUtils.release(label="FaceRecognition")
        with _fr_lock:
            _status["recognition_active"] = False
            _status["camera_available"] = False
            _status["camera_index"] = -1
            _status["last_event"] = "Stopped"
        print("[FaceRecognition] Shared camera reference released; recognition loop stopped.")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def start_face_recognition_thread(alert_callback=None) -> str:
    """
    Start the face recognition background thread (daemon).

    Parameters
    ----------
    alert_callback : callable(str), optional
        Called with a human-readable message on security events.

    Returns
    -------
    str  Status message.
    """
    global _fr_thread
    with _fr_lifecycle_lock:
        if _fr_thread and _fr_thread.is_alive():
            return "Face recognition thread is already running, Sir."
        _fr_stop.clear()
        _fr_thread = threading.Thread(
            target=_recognition_loop,
            kwargs={"alert_callback": alert_callback},
            daemon=True,
            name="FaceRecognition",
        )
        _fr_thread.start()
    return "Face recognition thread started, Sir."


def stop_face_recognition_thread(timeout: float = 5.0):
    """Stop the background worker and wait briefly for it to release its camera reference."""
    with _fr_lifecycle_lock:
        _fr_stop.set()
        thread = _fr_thread
    if thread and thread.is_alive() and thread is not threading.current_thread():
        thread.join(timeout=max(0.0, float(timeout)))
    return not bool(thread and thread.is_alive())



def train_owner_face(name: str = "Owner") -> str:
    """Capture face samples from the shared webcam and train the LBPH owner model."""
    if not _CV2_AVAILABLE:
        return "OpenCV is not installed, Sir. Install opencv-contrib-python to enable face training."
    if not _NUMPY_AVAILABLE:
        return "NumPy is not installed, Sir. Face training is unavailable."
    try:
        recognizer = cv2.face.LBPHFaceRecognizer_create()
    except AttributeError:
        return "The opencv-contrib-python package is required for LBPH training, Sir."

    name = (str(name or "Owner").strip() or "Owner")[:60]
    cascade = _load_cascade()
    if cascade is None:
        return "The OpenCV face-detection cascade is unavailable, Sir."

    import core.CameraUtils as CameraUtils
    camera_index = CameraUtils.acquire(label="FaceTraining")
    if camera_index < 0:
        return "No camera is available. Start your webcam or Iriun Webcam first, Sir."

    samples = []
    started = time.time()
    try:
        while len(samples) < 30 and (time.time() - started) < 45:
            ok, frame = CameraUtils.read_frame()
            if not ok or frame is None:
                time.sleep(0.1)
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = cascade.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=5, minSize=(60, 60))
            if len(faces):
                x, y, w, h = max(faces, key=lambda f: int(f[2]) * int(f[3]))
                roi = _normalize_face_roi(gray, x, y, w, h)
                if roi is not None:
                    samples.append(roi)
            time.sleep(0.12)
    finally:
        CameraUtils.release(label="FaceTraining")

    if len(samples) < 5:
        return f"I collected only {len(samples)} usable face samples. Improve the lighting and try again, Sir."

    try:
        recognizer.train(samples, _numpy_zeros(len(samples)))
        recognizer.save(str(MODEL_PATH))
        with open(LABELS_PATH, "w", encoding="utf-8") as handle:
            json.dump({"0": name}, handle, indent=2)
        with _fr_lock:
            _status["owner_trained"] = True
            _status["last_event"] = "Owner face model trained"
        return f"Face training complete, Sir. I saved {len(samples)} samples for {name}."
    except Exception as exc:
        return f"Face training failed: {exc}"


def _numpy_zeros(count: int):
    return np.zeros((count,), dtype=np.int32)


def get_recognition_status() -> dict:
    with _fr_lock:
        result = dict(_status)
    result["model_path"] = str(MODEL_PATH)
    result["labels_path"] = str(LABELS_PATH)
    return result


def detect_faces_in_screenshot(image_path: str) -> dict:
    if not _CV2_AVAILABLE:
        return {"success": False, "faces": 0, "message": "OpenCV is not installed."}
    if not os.path.exists(image_path):
        return {"success": False, "faces": 0, "message": "Image file not found."}
    cascade = _load_cascade()
    if cascade is None:
        return {"success": False, "faces": 0, "message": "Face cascade unavailable."}
    try:
        image = cv2.imread(image_path)
        if image is None:
            return {"success": False, "faces": 0, "message": "Image could not be opened."}
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        faces = cascade.detectMultiScale(gray, 1.2, 5, minSize=(30, 30))
        return {"success": True, "faces": int(len(faces)), "message": f"Detected {len(faces)} face(s)."}
    except Exception as exc:
        return {"success": False, "faces": 0, "message": str(exc)}


def _identify_current_viewer() -> str:
    """Capture a frame and identify who is in front of the camera."""
    if not _CV2_AVAILABLE:
        return "OpenCV is not installed, Sir."
    cascade = _load_cascade()
    if cascade is None:
        return "The face detection cascade is unavailable, Sir."
    import core.CameraUtils as CameraUtils
    idx = CameraUtils.acquire(label="FaceIdentify")
    if idx < 0:
        return "No webcam is available right now, Sir."
    try:
        frame = None
        for _ in range(5):
            ok, f = CameraUtils.read_frame()
            if ok and f is not None:
                frame = f
                break
            time.sleep(0.05)
        if frame is None:
            return "The webcam did not provide a frame, Sir."
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = cascade.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=5, minSize=(60, 60))
        if len(faces) == 0:
            return "I do not see anyone in front of the camera right now, Sir."
        recognizer, labels = _load_recognizer()
        if recognizer is not None and labels:
            names = []
            for (x, y, w, h) in faces:
                roi = _normalize_face_roi(gray, x, y, w, h)
                if roi is not None:
                    try:
                        label_id, conf = recognizer.predict(roi)
                        if conf < 85 and label_id in labels:
                            names.append(labels[label_id])
                        else:
                            names.append("an unrecognized person")
                    except Exception:
                        names.append("an unrecognized person")
            if names:
                unique = ", ".join(dict.fromkeys(names))
                return f"I see {unique} in front of the camera, Sir."
        count = len(faces)
        return f"I detect {count} {'person' if count == 1 else 'people'} in front of the camera, Sir, though face recognition is not trained yet."
    finally:
        CameraUtils.release(label="FaceIdentify")


def handle_face_query(query: str) -> str:
    q = str(query or "").strip().lower()
    if any(word in q for word in ("train", "register", "learn my face", "save my face")):
        match = re.search(r"(?:as|named|name)\s+([a-zA-Z][a-zA-Z0-9 _-]{0,40})", query, re.I)
        label = match.group(1).strip() if match else "Owner"
        return train_owner_face(label)
    if any(phrase in q for phrase in ("who is", "who's", "who do you see", "who can you see", "recognize", "recognise", "see me", "in front")):
        return _identify_current_viewer()
    if any(word in q for word in ("status", "active", "camera")):
        return f"Face recognition status: {get_recognition_status()}"
    if "selfie" in q or "take a photo" in q or "capture my face" in q:
        if not _CV2_AVAILABLE:
            return "OpenCV is not installed, Sir."
        import core.CameraUtils as CameraUtils
        idx = CameraUtils.acquire(label="FacePhoto")
        if idx < 0:
            return "No webcam is available, Sir."
        try:
            ok, frame = CameraUtils.read_frame()
            if not ok or frame is None:
                return "The webcam did not provide a frame, Sir."
            folder = ROOT_DIR / "data" / "Screenshots"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"face_capture_{int(time.time())}.jpg"
            if cv2.imwrite(str(path), frame):
                return f"Photo saved to {path}, Sir."
            return "I could not save the photo, Sir."
        finally:
            CameraUtils.release(label="FacePhoto")
    if "start" in q or "enable" in q:
        return start_face_recognition_thread()
    if "stop" in q or "disable" in q:
        stopped = stop_face_recognition_thread()
        return "Face recognition stopped, Sir." if stopped else "Face recognition is still stopping, Sir."
    return "I can start or stop face recognition, report its status, train your face, or take a selfie, Sir."
