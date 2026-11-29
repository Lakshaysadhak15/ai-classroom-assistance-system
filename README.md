# AI-Based Automatic Classroom Assistance System

**Author:** Dadi Lakshay Sadhak  
**Tech Stack:** Python 3.11, OpenCV (YuNet & SFace), Ultralytics YOLOv8, SQLite, PySide6

An offline, privacy-first edge-AI desktop application that detects people in a live camera feed, enrolls student face embeddings, verifies identities, and logs session-based classroom attendance locally with zero cloud dependencies.

---

## 1. System Architecture & Engineering Design

```text
ui/ (PySide6 Pages)  ──▶  app/ (Core Services & CV Pipeline)  ──▶  SQLite (data/classroom.db)
  │                         ├── camera_service.py              OpenCV webcam capture
  │ background threads      ├── person_detector.py             YOLOv8n person localization
  │ (ui/workers.py)         ├── face_recognition_service.py    YuNet detection + SFace 128-d embeddings
  ▼                         ├── face_enrollment_service.py     Quality gating, deduplication & storage
video + overlays            ├── monitor_pipeline.py            Person → Face → Match → Temporal confirmation
                            └── attendance_service.py          Sessions, audit logs & export_service.py
```

### Key Architectural Decisions
* **Decoupled Four-Stage Pipeline:** Separates **person localization** (YOLOv8n), **face detection** (YuNet), **identity recognition** (SFace 128-d embeddings + cosine similarity), and **attendance commitment** (temporal confirmation inside an active session). Detected individuals without a confirmed face match are labeled cleanly as *"Person (face not recognised)"*.
* **CPU-Friendly ONNX Inference (YuNet + SFace):** Uses OpenCV's native `FaceDetectorYN` and `FaceRecognizerSF` ONNX models (MIT / Apache-2.0) instead of InsightFace to avoid heavy C++ compiler dependencies on Windows while maintaining fast CPU inference.
* **Strict Gallery Matching:** Each face generates a 128-dimensional L2-normalized embedding compared against enrolled student samples via cosine similarity. A match is accepted only when the top score meets the threshold (`>= 0.45`, stricter than OpenCV's `0.363` baseline) **and** exceeds the runner-up student by a safety margin (`>= 0.05`).
* **Temporal Confirmation & Database Integrity:** A student must be recognized across **N frames within T seconds** (default: `5` confirmations within `4.0s`) before attendance is logged. A database-level `UNIQUE(session_id, student_id)` constraint guarantees single-entry attendance per session.
* **Privacy-by-Design:** Video frames are processed strictly in volatile memory and discarded immediately. No face images are ever written to disk; only mathematical embeddings and attendance audit logs are persisted locally. Deleting a student purges their profile and embeddings while preserving historical attendance snapshots.
* **Non-Blocking UI Concurrency:** Camera capture and neural inference run inside dedicated `QThread` workers (`ui/workers.py`) with deterministic hardware release in `finally` blocks when switching pages.

---

## 2. Installation & Setup (Windows 10/11, 64-bit)

### Automated Setup
1. Install **Python 3.11 (64-bit)** from python.org with **"Add python.exe to PATH"** checked.
2. Open the project root folder and double-click **`setup_windows.bat`** (or run it via terminal). This creates `.venv`, installs dependencies from `requirements.txt`, and executes `scripts/download_models.py`.
3. Confirm all `[verified]` checks pass in the console output, then launch the application via **`run.bat`**.

### Manual Setup (Terminal)
```bat
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python scripts\download_models.py
python main.py
```
Verify environment readiness and webcam access at any time:
```bat
python scripts\check_environment.py --camera
```

### Manual Model Download (Offline / Restricted Network Fallback)
If `scripts/download_models.py` cannot reach external hosts, download these three weights into `models/` and re-run `python scripts\check_environment.py`:
* `face_detection_yunet_2023mar.onnx` — OpenCV Zoo (`models/face_detection_yunet`)
* `face_recognition_sface_2021dec.onnx` — OpenCV Zoo (`models/face_recognition_sface`) *(Download raw binary, not the Git-LFS pointer)*
* `yolov8n.pt` — Ultralytics YOLOv8n weights (~6 MB)

*Note: If model files are absent, student management remains accessible while Live Monitoring and Face Enrollment safely block execution and report the missing weights.*

---

## 3. Application Workflow & Threshold Tuning

1. **Student Management:** Create, edit, inspect, or delete student profiles (unique Student ID + Name). Deleting a student cascades to all stored face embeddings.
2. **Face Enrollment:** Capture `5` to `30` pose-varied samples per student. Automated quality gates reject frames with zero or multiple faces, small/clipped/off-center faces, low sharpness/brightness, near-duplicate poses, rapid captures, or cross-student embedding collisions.
3. **Live Monitoring:** Initialize a named session and start monitoring. Bounding-box overlays distinguish **confirmed students (green)**, **unverified faces (red)**, and **unmatched persons (grey)**.
4. **Attendance Records & Audit Log:** Filter records by session, student ID, or search query; export filtered views to UTF-8 BOM CSV; and perform manual overrides with mandatory reason logging in the audit trail.
5. **Settings & Calibration:** Configure camera index, similarity threshold, runner-up margin, confirmation window, person confidence, and database backups.

### Field Tuning Guidelines
* **Enrolled students appearing as "Unknown":** Enroll additional samples under actual classroom lighting first, or lower the similarity threshold slightly (e.g., `0.45` → `0.40`).
* **False positive matches:** Increase the similarity threshold (e.g., `0.45` → `0.50`) or widen the runner-up margin.

---

## 4. Testing & Verification

### Automated Test Suite (No Webcam Required)
```bash
python -m unittest discover -s tests -t . -v
```
Runs **58 automated tests** covering SQLite schema persistence, foreign-key cascades, duplicate ID guards, once-per-session attendance rules, audit logging, temporal confirmation windows, gallery matching thresholds, enrollment rejection filters, end-to-end scripted pipeline execution, CSV export, and model-file integrity checks.

### Hardware & Demo Verification
* **Live Webcam Checklist:** Follow `docs/MANUAL_TEST_CHECKLIST.md` for end-to-end hardware verification.
* **Presentation Walkthrough:** Follow `docs/REVIEW_DEMO_SCRIPT.md` for structured project demonstrations.

---

## 5. Data Storage & Privacy

* **Runtime Directory (`data/`):** Stores `classroom.db` (SQLite), `settings.json`, `exports/`, `backups/`, and `logs/app.log` (excluded from Git via `.gitignore`).
* **Database Backups:** Use **Settings → Back up database now** or copy `data\classroom.db` while the application is closed.
* **Consent & Governance:** Enroll only consenting participants. Automated recognition outputs serve as proposed attendance logs subject to instructor review via the audit trail.

---

## 6. Troubleshooting & Known Limitations

| Issue | Resolution |
| :--- | :--- |
| `pip install` fails | Verify 64-bit Python 3.11 (`python --version`) and upgrade `pip` inside `.venv`. |
| `"Face models not available"` | Run `python scripts\download_models.py` and verify via `scripts\check_environment.py`. |
| `"Git-LFS pointer"` error | Re-download `.onnx` weights using the raw file download link. |
| `"Could not open camera"` | Close Zoom/Teams/browser tabs using the webcam, check Windows Camera privacy settings, or scan camera indices in **Settings**. |
| Low FPS / laggy preview | Lower `frame_width`/`frame_height` in `data/settings.json`; CPU inference typically runs at 5–15 FPS depending on face count. |
| `"database is locked"` | Close any duplicate running instances of the application. |

### Current Scope & Limitations
* Recognition accuracy varies with ambient lighting, camera angle, distance, occlusions (masks/glasses), and look-alikes.
* Passive RGB webcam pipeline does not include active 3D/IR anti-spoofing liveness detection.
* Designed for single-camera, small-classroom/laptop-scale CPU execution (~5–15 FPS).

---

## 7. Edge Hardware Deployment Roadmap (NVIDIA Jetson)

The core pipeline in `app/` contains zero Windows-specific dependencies, enabling direct migration to embedded Linux edge devices (e.g., NVIDIA Jetson Orin Nano / Xavier NX):
1. **Environment:** Deploy `app/` on NVIDIA JetPack (Ubuntu) with CUDA-enabled OpenCV.
2. **YOLOv8 TensorRT Acceleration:** Export `yolov8n.pt` to a FP16 TensorRT engine (`yolo export format=engine`) inside `person_detector.py`.
3. **ONNX Runtime CUDA Execution:** Route YuNet and SFace `.onnx` models through `onnxruntime-gpu` (`CUDAExecutionProvider` / `TensorrtExecutionProvider`) in `face_recognition_service.py`.
4. **CSI Camera Ingestion:** Swap `CameraService` to a GStreamer `nvarguscamerasrc` pipeline for low-latency MIPI CSI camera capture.
5. **Headless Operation:** Pair `app/` services with a lightweight FastAPI/REST dashboard for headless classroom deployment *(re-enroll student embeddings after any model precision change)*.
