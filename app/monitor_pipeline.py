"""Live-monitoring pipeline: person detection -> face detection -> face recognition ->
temporal confirmation -> attendance. GUI-free and camera-free (it receives frames), so it can be
unit-tested with stub detectors and reused unchanged on a Jetson.

Terminology kept strictly separate:
  person detection  : a person exists in the frame (YOLO)         -> PersonObservation
  face detection    : a face is located (YuNet)                   -> FaceObservation
  face recognition  : a face is compared with enrolled embeddings -> FaceObservation.status/name/score
  attendance        : a student is recorded present, ONLY after temporal confirmation in an active session
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import List, Optional, Set, Tuple

from app.attendance_service import AttendanceService, ConfirmationTracker
from app.errors import AppError
from app.face_recognition_service import FaceGallery
from app.models import AttendanceRecord

logger = logging.getLogger(__name__)


@dataclass
class FaceObservation:
    box: Tuple[int, int, int, int]            # x, y, w, h
    det_score: float
    status: str                                # 'match' | 'unknown' | 'empty_gallery' | 'error'
    student_id: Optional[str] = None
    name: Optional[str] = None
    score: Optional[float] = None

    @property
    def label(self) -> str:
        if self.status == "match":
            return f"{self.name} ({self.score:.2f})"
        return "Unknown" if self.score is None else f"Unknown ({self.score:.2f})"


@dataclass
class PersonObservation:
    box: Tuple[int, int, int, int]            # x1, y1, x2, y2
    conf: float
    face: Optional[FaceObservation] = None


@dataclass
class FrameResult:
    persons: List[PersonObservation] = field(default_factory=list)
    orphan_faces: List[FaceObservation] = field(default_factory=list)   # faces not inside any person box
    person_count: int = 0
    face_count: int = 0
    recognized_unique: int = 0                 # distinct students confirmed during this monitoring run
    newly_marked: List[AttendanceRecord] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    fps: float = 0.0


class MonitorPipeline:
    def __init__(self, person_detector, face_engine, gallery: FaceGallery,
                 attendance: AttendanceService, settings):
        self.person_detector = person_detector
        self.face_engine = face_engine
        self.gallery = gallery
        self.attendance = attendance
        self.settings = settings
        self.tracker = ConfirmationTracker(settings.min_confirmations, settings.confirmation_window_seconds)
        self._lock = threading.Lock()
        self._session_id: Optional[int] = None
        self._marked: Set[str] = set()          # students already handled for the active session
        self._recognized: Set[str] = set()

    # -- state ---------------------------------------------------------------
    def set_session(self, session_id: Optional[int]) -> None:
        """Called by the GUI when a session starts/ends. None means attendance is NOT recorded."""
        with self._lock:
            self._session_id = session_id
            self._marked = set()
            self.tracker.reset()

    def reset_run(self) -> None:
        with self._lock:
            self._recognized = set()
            self.tracker = ConfirmationTracker(self.settings.min_confirmations,
                                               self.settings.confirmation_window_seconds)

    # -- main entry point ----------------------------------------------------
    def process(self, frame, now: Optional[float] = None) -> FrameResult:
        now = time.monotonic() if now is None else now
        s = self.settings
        result = FrameResult()
        with self._lock:
            session_id = self._session_id

        person_boxes = self.person_detector.detect(frame)
        faces = self.face_engine.detect(frame)[: s.max_faces_per_frame]

        observations: List[FaceObservation] = []
        frame_scores = {}                                   # student_id -> best score in this frame
        for f in faces:
            box = (f.x, f.y, f.w, f.h)
            try:
                vec = self.face_engine.embed(frame, f)
            except Exception as exc:                        # e.g. alignment failure at the frame edge
                logger.debug("embedding failed for one face: %s", exc)
                observations.append(FaceObservation(box, f.score, "error"))
                continue
            m = self.gallery.match(vec, s.recognition_threshold, s.recognition_margin)
            obs = FaceObservation(box, f.score, m.status, m.student_id, m.name, m.score)
            observations.append(obs)
            if m.status == "match":
                frame_scores[m.student_id] = max(m.score, frame_scores.get(m.student_id, -1.0))

        # temporal confirmation (one observation per student per frame)
        confirmed: List[str] = []
        for sid in frame_scores:
            if self.tracker.observe(sid, now):
                confirmed.append(sid)
                self._recognized.add(sid)

        # attendance: only for confirmed students, only with an active session, only once per session
        for sid in confirmed:
            if session_id is None or sid in self._marked:
                continue
            try:
                res = self.attendance.mark_present(sid, confidence=frame_scores[sid],
                                                   session_id=session_id, method="auto")
            except AppError as exc:
                result.warnings.append(f"Attendance could not be saved: {exc}")
                continue
            if res.reason in ("marked", "duplicate", "student_not_found"):
                self._marked.add(sid)
            if res.created and res.record is not None:
                result.newly_marked.append(res.record)

        # associate faces with person boxes (face centre inside the smallest containing box)
        persons = [PersonObservation((p.x1, p.y1, p.x2, p.y2), p.conf) for p in person_boxes]
        for obs in observations:
            x, y, w, h = obs.box
            cx, cy = x + w / 2, y + h / 2
            holders = [p for p in persons if p.box[0] <= cx <= p.box[2] and p.box[1] <= cy <= p.box[3]]
            if holders:
                holder = min(holders, key=lambda p: (p.box[2] - p.box[0]) * (p.box[3] - p.box[1]))
                if holder.face is None or obs.box[2] * obs.box[3] > holder.face.box[2] * holder.face.box[3]:
                    holder.face = obs
            else:
                result.orphan_faces.append(obs)

        result.persons = persons
        result.person_count = len(persons)
        result.face_count = len(observations)
        result.recognized_unique = len(self._recognized)
        return result
