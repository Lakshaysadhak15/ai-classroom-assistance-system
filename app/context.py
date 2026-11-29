"""Wires the services together. The GUI receives one AppContext; tests can build their own."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Optional, Tuple

from app.attendance_service import AttendanceService
from app.database import Database
from app.face_enrollment_service import FaceEnrollmentService
from app.face_recognition_service import FaceEngine, FaceGallery
from app.monitor_pipeline import MonitorPipeline
from app.person_detector import YoloPersonDetector
from app.student_service import StudentService
from config.settings import DB_PATH, MODELS_DIR, YOLO_FILE, Settings

logger = logging.getLogger(__name__)


class AppContext:
    def __init__(self, settings: Optional[Settings] = None, db_path: Path | str | None = None,
                 models_dir: Path | str | None = None):
        self.settings = settings or Settings.load()
        self.models_dir = Path(models_dir or MODELS_DIR)
        self.db = Database(db_path or DB_PATH)
        self.students = StudentService(self.db)
        self.attendance = AttendanceService(self.db)
        self.face_engine = FaceEngine(self.models_dir, self.settings)
        self.person_detector = YoloPersonDetector(self.models_dir / YOLO_FILE, self.settings)
        self.gallery = FaceGallery()
        self.enrollment = FaceEnrollmentService(self.face_engine, self.students, self.settings)
        self.model_errors = {"face": "Not loaded yet.", "person": "Not loaded yet."}
        self.live_person_count = 0      # written by the live-monitor page, shown on the dashboard

    # -- models (loaded in a background thread by the GUI) ---------------------
    def load_face_engine(self) -> Tuple[bool, str]:
        try:
            self.face_engine.load()
            self.model_errors["face"] = ""
            return True, "Face detector and recogniser loaded."
        except Exception as exc:
            logger.exception("Face model load failed")
            self.model_errors["face"] = str(exc)
            return False, str(exc)

    def load_person_detector(self) -> Tuple[bool, str]:
        try:
            self.person_detector.load()
            self.model_errors["person"] = ""
            return True, "YOLO person detector loaded."
        except Exception as exc:
            logger.exception("Person model load failed")
            self.model_errors["person"] = str(exc)
            return False, str(exc)

    def enrollment_problems(self) -> List[str]:
        return [] if self.face_engine.loaded else [f"Face models not available: {self.model_errors['face']}"]

    def monitoring_problems(self) -> List[str]:
        problems = self.enrollment_problems()
        if not self.person_detector.loaded:
            problems.append(f"Person detector not available: {self.model_errors['person']}")
        return problems

    def reload_gallery(self) -> None:
        self.gallery.set(self.students.list_face_embeddings())

    def build_pipeline(self) -> MonitorPipeline:
        self.reload_gallery()
        return MonitorPipeline(self.person_detector, self.face_engine, self.gallery,
                               self.attendance, self.settings)
