"""Central configuration: paths, defaults and user-editable settings.

Paths can be overridden with the environment variables CLASSROOM_DATA_DIR and
CLASSROOM_MODELS_DIR. User-editable values are persisted in data/settings.json.
"""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, fields
from pathlib import Path

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("CLASSROOM_DATA_DIR", BASE_DIR / "data"))
MODELS_DIR = Path(os.environ.get("CLASSROOM_MODELS_DIR", BASE_DIR / "models"))
EXPORT_DIR = DATA_DIR / "exports"
BACKUP_DIR = DATA_DIR / "backups"
LOG_DIR = DATA_DIR / "logs"
DB_PATH = DATA_DIR / "classroom.db"
SETTINGS_FILE = DATA_DIR / "settings.json"

# Model files (see scripts/download_models.py and README.md)
YUNET_FILE = "face_detection_yunet_2023mar.onnx"   # face detector (OpenCV Zoo, MIT)
SFACE_FILE = "face_recognition_sface_2021dec.onnx"  # face embeddings (OpenCV Zoo, Apache-2.0)
YOLO_FILE = "yolov8n.pt"                            # person detector (Ultralytics, AGPL-3.0)

# name -> (minimum, maximum); values outside are clamped when settings are loaded/saved
_LIMITS = {
    "camera_index": (0, 10),
    "frame_width": (320, 1920),
    "frame_height": (240, 1080),
    "recognition_threshold": (0.20, 0.95),
    "recognition_margin": (0.0, 0.5),
    "min_confirmations": (1, 30),
    "confirmation_window_seconds": (1.0, 30.0),
    "person_confidence": (0.10, 0.95),
    "face_detection_score": (0.50, 0.99),
    "yolo_image_size": (160, 1280),
    "max_faces_per_frame": (1, 30),
    "enroll_target_samples": (3, 20),
    "enroll_min_face_px": (40, 400),
    "enroll_min_sharpness": (0.0, 500.0),
    "enroll_max_similarity": (0.80, 0.999),
    "enroll_min_interval_seconds": (0.0, 10.0),
    "enroll_max_samples_per_student": (5, 100),
}


@dataclass
class Settings:
    # camera
    camera_index: int = 0
    frame_width: int = 640
    frame_height: int = 480
    # recognition (cosine similarity between SFace embeddings; higher = more similar)
    recognition_threshold: float = 0.45
    recognition_margin: float = 0.05   # best student must beat the runner-up by this much
    min_confirmations: int = 5         # sightings of the same student ...
    confirmation_window_seconds: float = 4.0  # ... within this many seconds
    # detection
    person_confidence: float = 0.45
    face_detection_score: float = 0.85
    yolo_image_size: int = 480
    max_faces_per_frame: int = 10
    # enrollment
    enroll_target_samples: int = 5
    enroll_min_face_px: int = 100
    enroll_min_sharpness: float = 25.0
    enroll_max_similarity: float = 0.95        # reject near-identical frames
    enroll_min_interval_seconds: float = 0.8
    enroll_max_samples_per_student: int = 30
    reject_cross_student_enrollment: bool = True
    # display
    show_fps: bool = True

    def validate(self) -> "Settings":
        for name, (lo, hi) in _LIMITS.items():
            value = getattr(self, name)
            setattr(self, name, type(value)(min(max(value, lo), hi)))
        return self

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = Path(path) if path else SETTINGS_FILE
        settings = cls()
        if not path.exists():
            return settings
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("settings file is not a JSON object")
        except (OSError, ValueError) as exc:
            logger.warning("Could not read settings (%s); using defaults.", exc)
            return settings
        defaults = cls()
        for f in fields(cls):
            if f.name not in data:
                continue
            default = getattr(defaults, f.name)
            try:
                if isinstance(default, bool):
                    value = bool(data[f.name])
                elif isinstance(default, int):
                    value = int(data[f.name])
                else:
                    value = float(data[f.name])
            except (TypeError, ValueError):
                continue
            setattr(settings, f.name, value)
        return settings.validate()

    def save(self, path: Path | None = None) -> None:
        path = Path(path) if path else SETTINGS_FILE
        self.validate()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({f.name: getattr(self, f.name) for f in fields(self)}, indent=2),
                       encoding="utf-8")
        os.replace(tmp, path)


def ensure_dirs() -> None:
    for d in (DATA_DIR, MODELS_DIR, EXPORT_DIR, BACKUP_DIR, LOG_DIR):
        d.mkdir(parents=True, exist_ok=True)
