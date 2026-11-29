# AI-Based Automatic Classroom Assistance System Using Computer Vision

**Author:** Lakshay Sadhak Dadi  |  **Stage:** first project review - software prototype (Windows laptop + webcam)

A local desktop application that detects people in a webcam feed, enrolls students' faces, recognises them,
and records attendance per session - with no cloud service and no extra hardware.

---

## 1. Honest status (read this first)

This project was written and tested in a **Linux sandbox without a webcam, without network access, and without
PySide6 / YOLO installed**. So:

| Area | Status |
|---|---|
| Database, student rules, attendance rules, duplicate prevention, CSV export, settings | **Verified**: 58 automated tests pass (Python 3.12, Linux) |
| Face-matching logic, enrollment quality rules, live pipeline logic (confirmation, Unknown handling, once-per-session) | **Verified with stub models** - proves the logic, *not* the accuracy of real models |
| GUI Python code (wiring, page construction) | Instantiated against a *fake* Qt; **never rendered with real PySide6** |
| Installing the pinned dependencies on Windows | **Not verified** |
| Downloading/loading the real YuNet, SFace and YOLO models | **Not verified** (`scripts/download_models.py` verifies on your machine) |
| Webcam capture, real recognition accuracy, thresholds, FPS | **Not verified - needs your laptop** |
| NVIDIA Jetson | **Not tested**; design is Jetson-friendly only |

The first thing to do on your laptop is run the steps in section 3 and the checklist in
`docs/MANUAL_TEST_CHECKLIST.md`. If anything fails, send me the message/`data/logs/app.log` and I will fix it.
Do not present a feature as working at the review until you have seen it work yourself.

## 2. Architecture and key decisions

```
ui/ (PySide6 pages)  -->  app/ services (no GUI code)  -->  SQLite (data/classroom.db)
  |                          camera_service.py     OpenCV webcam
  | background threads       person_detector.py    YOLOv8n  (person detection)
  | (ui/workers.py)          face_recognition_service.py  YuNet (face detection) + SFace (embeddings) + gallery matching
  v                          face_enrollment_service.py   quality checks, de-duplication, embedding storage
 video + overlays            monitor_pipeline.py   persons -> faces -> match -> temporal confirmation -> attendance
                             student_service.py / attendance_service.py / export_service.py / database.py
```

* **Four separate concepts**: person detection (YOLO), face detection (YuNet), face recognition (SFace embedding +
  cosine similarity against enrolled embeddings) and attendance (recorded only after confirmation, in an active session).
  A person can be detected without being recognised ("Person (face not recognised)").
* **Substitution: YuNet + SFace (via OpenCV) instead of InsightFace.** InsightFace has no prebuilt Windows wheel for
  Python 3.11, so `pip install insightface` normally fails unless Microsoft C++ Build Tools are installed - a common
  cause of failed demos. YuNet/SFace (OpenCV Zoo; MIT / Apache-2.0) run inside plain `opencv-python`, on CPU, as ONNX
  models, and are small. Trade-off: InsightFace's larger models are generally more accurate. Only
  `face_recognition_service.py` would change to swap models.
* **Person detection: YOLOv8n via `ultralytics`.** Note it is **AGPL-3.0** licensed - acceptable for a college
  prototype; for a commercial product obtain a licence or use another detector.
* **Matching:** each face yields a 128-d L2-normalised embedding. A student's score is the best cosine similarity
  over their samples. A face is named only if the score >= threshold (default 0.45; OpenCV's documentation suggests
  about 0.363 as the decision point, so 0.45 is deliberately stricter) **and** beats the runner-up student by a margin
  (default 0.05). Otherwise it is "Unknown".
* **Attendance rule:** a student must be recognised in **N frames within T seconds** (default 5 in 4 s). Then a record is
  written only if a session is active, and the database `UNIQUE(session_id, student_id)` constraint guarantees once per session.
* **Privacy:** only embeddings are stored. Camera frames stay in memory and are discarded; **no face photos are ever
  written to disk**. No logging of images/embeddings. Everything runs locally.
* **Deleting a student** removes the record and all their face embeddings; past attendance rows are **kept** (they store
  a snapshot of ID + name) so history is not silently altered.
* **Responsiveness:** camera + inference run in `QThread` workers; the camera is released in a `finally` block when a
  worker stops. Only one page uses the webcam at a time: leaving Live Monitoring / Face Enrollment stops the camera
  (the attendance session itself stays active).

## 3. Installation (Windows 10/11, 64-bit)

1. Install **Python 3.11 (64-bit)** from python.org; tick **"Add python.exe to PATH"**.
2. Open this folder in File Explorer, then double-click **`setup_windows.bat`** (or run it in a terminal). It creates
   `.venv`, installs `requirements.txt` (PyTorch makes this ~1-2 GB, 5-15 minutes) and runs
   `python scripts\download_models.py`.
3. The script ends with `[verified] ...` lines. If any line says `NOT VERIFIED`, see *Manual model download* below.
4. Start the app: **`run.bat`** (or `.venv\Scripts\activate` then `python main.py`).

Manual equivalent:
```
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python scripts\download_models.py
python main.py
```
Check an installation at any time: `python scripts\check_environment.py --camera`

### Manual model download (if the script cannot reach GitHub)
Download these into the `models\` folder, then run `python scripts\check_environment.py`:
* `face_detection_yunet_2023mar.onnx` - OpenCV Zoo, folder `models/face_detection_yunet`
* `face_recognition_sface_2021dec.onnx` - OpenCV Zoo, folder `models/face_recognition_sface`
  (github.com/opencv/opencv_zoo). Use the page's **Download raw file** button; a file of only a few hundred bytes is a
  Git-LFS pointer, not the model - the app detects and rejects this.
* `yolov8n.pt` - the official Ultralytics YOLOv8n weights (~6 MB).

The app starts even if models are missing: you can still manage students, but **Live Monitoring and Face Enrollment
refuse to run and tell you which model is missing** - they never fake results.

## 4. Using the application

1. **Student Management** - fill the form (ID and name required, ID unique) and *Add student*. Select a row to edit
   (ID cannot change), view details, delete (confirmation; removes face data), or press *Enroll / add face samples*.
2. **Face Enrollment** - choose a student, *Start camera*, follow the on-screen pose prompts and press *Capture sample*
   (default 5 samples). Frames are rejected when: no face, more than one face, face too small / cut off / off-centre,
   blurry or dark, too similar to an earlier sample (no repeated frames), captured too quickly, or the face already
   matches a *different* enrolled student. You can return later to add more samples (max 30 per student).
3. **Live Monitoring** - type a session name, *Start session*, then *Start monitoring*. Boxes: green = recognised,
   red = Unknown, grey = person whose face is not recognised. A name appears when the score reaches the threshold;
   attendance is added after the confirmation rule. The first start waits for background model loading.
4. **Attendance Records** - filter by session, by student (= student history) and text; export what is shown to CSV;
   manual add/remove with confirmation, reason and an **audit log**.
   Note: if you remove a record while that student is still in front of an active session, they can be re-marked.
5. **Settings** - camera, recognition threshold, margin, confirmations, person confidence, model status, database backup.
   Higher threshold = stricter (fewer false matches, more "Unknown").

**Tuning:** if enrolled students show as Unknown, enroll more samples in the real classroom lighting (best fix) or lower
the threshold slightly (e.g. 0.40). If a stranger is ever matched, **raise** the threshold. The numbers shown next to
names help you choose; the defaults are *starting points, not validated values*.

## 5. Data, backup and privacy

* Data lives in `data/`: `classroom.db` (SQLite), `settings.json`, `exports/`, `backups/`, `logs/`. It is git-ignored.
* **Backup:** Settings > *Back up database now*, or copy `data\classroom.db` while the app is closed.
* Use only **consenting** test participants. Face recognition makes mistakes (look-alikes, lighting, angle, photos
  of a face); treat results as a *proposed* attendance signal to be reviewed. It does not prove identity.
* To remove someone: delete the student (removes embeddings) or use *Delete this student's face data*.

## 6. Tests

Automated (no camera, models or GUI needed):
```
python -m unittest discover -s tests -t . -v
```
Covers: database creation/persistence/foreign keys/backup, student validation and duplicate IDs, cascade deletion,
attendance sessions, once-per-session rule, audit trail, temporal confirmation, gallery matching, enrollment rejection
rules, a scripted pipeline run (ST001 once -> stranger stays Unknown -> ST002 marked), CSV export, settings,
model-file guards. These use **stub models**; they do not measure real recognition accuracy.

Manual (needs webcam + people): `docs/MANUAL_TEST_CHECKLIST.md` (mirrors the 13-step test in the specification).
Review-day script: `docs/REVIEW_DEMO_SCRIPT.md`.

## 7. Troubleshooting

| Symptom | Fix |
|---|---|
| `pip install` fails on a package | Check `python --version` is 3.11 64-bit; upgrade pip; send me the error text |
| "Face models not available" | Run `python scripts\download_models.py`; see *Manual model download*; check `check_environment.py` |
| "Model file ... Git-LFS pointer" | Re-download the file using the raw-file download |
| "Could not open camera" | Close Zoom/Teams/browser tabs using the camera; Windows Settings > Privacy & security > Camera > allow desktop apps; try another index in Settings > Scan |
| Black or very slow video | Lower resolution in `data/settings.json` (`frame_width`/`frame_height`); close other heavy apps; expect roughly 5-15 FPS on a CPU laptop (unmeasured) |
| First "Start monitoring" says models not ready | PyTorch/YOLO is still loading - wait for the status bar "All AI models ready" |
| Everyone "Unknown" | No enrolled students, too few samples, poor light, or threshold too strict |
| App crashed / strange error | See `data/logs/app.log` (contains no images or embeddings) |
| "database is locked" | Close other copies of the app |

## 8. Known limitations

* Accuracy depends on lighting, camera quality, distance and angle; masks, glasses changes, and look-alikes cause errors.
* No liveness detection: a printed photo or phone screen of an enrolled student may be accepted.
* Person count is YOLO-based; people far away, seated behind others or partially hidden may be missed.
* CPU-only by default; frame rate drops with many faces. Small classroom/laptop demo scale, not a full classroom of 60.
* One webcam, one active session at a time; single-user local app with no login (the audit log records manual changes).
* Overlay labels support Unicode names via Qt; CSV opens correctly in Excel (UTF-8 BOM).
* Thresholds/confirmation defaults are unvalidated starting values.

## 9. Future NVIDIA Jetson deployment (not done, not tested)

The GUI, camera, inference, recognition logic, attendance rules and database are separate modules; the core has no
Windows-specific code. Suggested path: (1) run the same code on JetPack's Linux with a Jetson build of OpenCV;
(2) replace the YOLO `.pt` with a TensorRT engine (`yolo export format=engine`) inside `person_detector.py`; (3) run
the YuNet/SFace ONNX files through ONNX Runtime (CUDA/TensorRT provider) in `face_recognition_service.py`; (4) swap
`CameraService` for a GStreamer/CSI pipeline; (5) consider a headless mode with a small web/REST UI instead of PySide6.
Re-measure thresholds after any model change - embeddings from different models/precisions are not interchangeable
(re-enroll).

## 10. UI/UX refresh

The updated interface uses a consistent light workspace with a dark navigation sidebar, a page-specific header, clearer form/table styling, and more visible primary/destructive actions. The refresh is limited to the existing `ui/` layer; the application services in `app/` and the overall architecture remain unchanged. See `UI_REDESIGN_NOTES.md` for the updated Windows run steps and verification notes.
