J.A.R.V.I.S patch — drop-in files
==================================
Copy core/*.py into your project's core/ folder (overwrite existing files
of the same name). Also merge requirements.txt and .env.example into your
own — don't just overwrite yours, since they already have your tokens/keys.

WHAT'S NEW IN core/
--------------------
Contacts.py             new    name -> phone number store
WhatsAppAutoChat.py     new    moved in from your earlier upload
SocialIntegrations.py   edited resolves contact names, new whatsapp commands
TaskManager.py          edited flags the new whatsapp actions as sensitive
CameraUtils.py          new    shared Iriun-Webcam-safe camera opener
FaceRecognition.py      edited now opens the camera via CameraUtils
PresenceSentinel.py     edited now opens the camera via CameraUtils
GestureControl.py       edited now opens the camera via CameraUtils

=====================================================================
PART 1 — WhatsApp (recap from earlier)
=====================================================================
  "add contact Sreyan number +919876543210"
  "send a whatsapp message to Sreyan saying running late"
  "talk to Sreyan on whatsapp"   /   "stop talking to Sreyan on whatsapp"

=====================================================================
PART 2 — Face recognition + Iriun Webcam
=====================================================================

Why it was broken
------------------
Your log showed "[PresenceSentinel] OpenCV is not available." — that's
the real root cause, and it silently disabled face recognition too:

1. requirements.txt had opencv commented out entirely, so cv2 was never
   installed.
2. Even once installed, the wrong package was named: FaceRecognition.py
   calls cv2.face.LBPHFaceRecognizer_create(), and the `face` submodule
   only exists in opencv-contrib-python — plain opencv-python doesn't
   have it. requirements.txt now installs opencv-contrib-python.
3. PresenceSentinel.py and GestureControl.py both hardcoded
   cv2.VideoCapture(0, cv2.CAP_DSHOW) on Windows. DSHOW is known to fail
   for Iriun Webcam's virtual camera — it's a phone-as-webcam app, not a
   real DirectShow device, so DSHOW either can't open it or opens it but
   every frame read comes back empty. Only FaceRecognition.py already had
   a workaround for this (try DEFAULT, then MSMF, then DSHOW); the other
   two modules didn't, so Presence/Gesture couldn't see Iriun even though
   Face Recognition could.

What I changed
---------------
- New core/CameraUtils.py centralizes one Iriun-safe probe order
  (DEFAULT @ index 0 -> MSMF @ index 0 -> DSHOW @ index 1 -> DSHOW @
  index 2) and gives every camera feature the SAME logic, so none of
  them can regress independently again.
- FaceRecognition.py, PresenceSentinel.py and GestureControl.py all now
  call CameraUtils.open_camera() instead of their own ad-hoc
  cv2.VideoCapture(...) calls.
- requirements.txt: opencv-contrib-python>=4.8.0 uncommented and fixed.
- .env.example: new CAMERA_INDEX= var. Leave blank for auto-probing, or
  set it (e.g. CAMERA_INDEX=2) to force a specific index if auto-probing
  ever grabs the wrong camera (common once you have both a built-in
  webcam and Iriun running).

Install steps
--------------
1. If you ever ran `pip install opencv-python` before, remove it first —
   the two packages conflict:
       pip uninstall opencv-python
2. Install from the updated requirements.txt:
       pip install -r requirements.txt
3. Start Iriun Webcam on your phone and on your PC (the desktop client
   needs to be running and connected for the virtual camera to exist at
   all — if the PC app isn't running, no camera index will find it).
4. If face recognition / presence / gestures still pick the wrong camera
   (e.g. your laptop's built-in cam instead of Iriun), find the right
   index:
       python -c "from core.CameraUtils import list_cameras; list_cameras()"
   then set CAMERA_INDEX=<that number> in your .env.
5. Train your face once Iriun is confirmed working:
       from core.FaceRecognition import train_owner_face
       train_owner_face("YourName")
   (follow whatever voice/text command your Main.py already wires to
   this — handle_face_query() in FaceRecognition.py routes "train my
   face" style phrases if that's already connected in your decision
   engine; if not, call train_owner_face() directly from a Python shell.)

PresenceSentinel, FaceRecognition and GestureControl use the shared
CameraUtils frame broker, so concurrent features share one camera handle
instead of competing for the device. Stop the camera services before
scanning camera indices or changing the selected device.

=====================================================================
PART 3 — SQLite + ChromaDB Knowledge Vault
=====================================================================

SQLite remains the source of truth for notes and documents:
  data/KnowledgeVault.db

ChromaDB stores a local persistent vector index for semantic search:
  data/chroma_db/

Install the vector database dependency in the same Python environment as
J.A.R.V.I.S (Python 3.14 is recommended; the current Python 3.15 runtime
does not yet have a compatible ONNX Runtime wheel for Chroma's installer):
  py -3.14 -m pip install -r requirements-vector.txt
  ollama pull nomic-embed-text

New notes and indexed files are added to both stores. Existing SQLite
documents are backfilled into ChromaDB when the vault is searched.
Search combines semantic matches with SQLite FTS5 results. If ChromaDB is
unavailable, the vault logs the issue and continues using SQLite/FTS.

The configured Ollama embedding model runs locally; J.A.R.V.I.S sends
document text only to the local Ollama service, not a cloud embedding API.
Set OLLAMA_EMBEDDING_MODEL in .env to use another Ollama embedding model.
The SQLite copy remains authoritative and can be backed up independently;
back up data/chroma_db/ too if you want to preserve the vector index
without rebuilding it.

=====================================================================
PART 4 — Local Voice, Vision & Desktop Control
=====================================================================

Install the optional local speech models in the active J.A.R.V.I.S Python
environment:

  python -m pip install -r requirements-voice.txt

Speech input prefers Faster-Whisper with Silero VAD, using the tiny.en
model and CPU int8 by default. Models load on first use. If either optional
package is unavailable, J.A.R.V.I.S falls back to its existing Whisper/RMS
path; Google speech recognition remains the last-resort transcription
fallback. To use a different local model/device, set WHISPER_MODEL,
WHISPER_DEVICE, or WHISPER_COMPUTE_TYPE in the process environment.

Speech output in automatic mode tries local Kokoro-82M, then local Piper,
before trying Edge-TTS and native Windows SAPI. Kokoro uses the default
English voice; KOKORO_LANG_CODE and KOKORO_VOICE can select another
installed language/voice. Piper needs its executable and voice model
installed separately; select it with TTS_ENGINE=piper and configure
PIPER_EXE_PATH and PIPER_MODEL_PATH.

Each screen question and vision-grounded click takes a fresh screenshot.
When available, screen analysis and element grounding use the local
Ollama vision model qwen2.5vl:3b; install it with:

  ollama pull qwen2.5vl:3b

Set OLLAMA_VISION_MODEL to select another installed Ollama vision model.
Groq vision is only attempted as a fallback when local analysis is
unavailable. The shared CameraUtils broker separately streams webcam
frames to Presence, Face Recognition, and Gesture sentinels.

Voice commands include "click the Save button", "type hello there",
"copy this", "paste", "scroll down", and "what is on my screen". Move the
pointer to the upper-left screen corner to trigger PyAutoGUI's emergency
failsafe. If visual grounding cannot find a requested target, J.A.R.V.I.S
will not click a fallback location.

Compound requests use a bounded, tool-allowlisted Planner-Critic loop.
The general brain router tries local Ollama models first, then its
configured deep-thinking provider fallback; failed desktop steps are
reported rather than silently replaced with a different action.