"""Face enrollment: quality checks, duplicate-frame rejection and embedding storage.
Only embeddings are stored. Camera frames stay in memory and are discarded after each capture;
no face photograph is ever written to disk."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import List, Optional

import cv2
import numpy as np

from app.errors import AppError
from app.models import FaceDetection

POSE_PROMPTS = [
    "Look straight at the camera with a neutral expression.",
    "Turn your head slightly to the LEFT.",
    "Turn your head slightly to the RIGHT.",
    "Tilt your chin slightly UP.",
    "Smile slightly and look at the camera.",
    "Tilt your chin slightly DOWN.",
]


@dataclass
class FrameCheck:
    ok: bool
    message: str
    face: Optional[FaceDetection] = None
    faces: List[FaceDetection] = field(default_factory=list)


@dataclass
class CaptureResult:
    ok: bool
    message: str
    captured_this_session: int = 0
    total_samples: int = 0
    complete: bool = False


class EnrollmentSession:
    def __init__(self, student_id: str, target: int):
        self.student_id = student_id
        self.target = target
        self.captured: List[np.ndarray] = []
        self.last_capture_time: float = -1e9

    @property
    def next_prompt(self) -> str:
        return POSE_PROMPTS[len(self.captured) % len(POSE_PROMPTS)]


class FaceEnrollmentService:
    def __init__(self, engine, student_service, settings):
        self.engine = engine
        self.students = student_service
        self.settings = settings

    def start_session(self, student_id: str) -> EnrollmentSession:
        self.students.get_student(student_id)       # raises StudentNotFoundError if missing
        return EnrollmentSession(student_id, self.settings.enroll_target_samples)

    def check_frame(self, frame: np.ndarray, faces: Optional[List[FaceDetection]] = None) -> FrameCheck:
        s = self.settings
        faces = self.engine.detect(frame) if faces is None else faces
        if not faces:
            return FrameCheck(False, "No face detected. Face the camera in good lighting.")
        main = faces[0]  # engine returns largest first
        if sum(1 for f in faces if f.w >= 0.5 * main.w) > 1:
            return FrameCheck(False, "More than one face in view. Only the student being enrolled may be visible.",
                              main, faces)
        if main.w < s.enroll_min_face_px or main.h < s.enroll_min_face_px:
            return FrameCheck(False, "Face too small. Move closer to the camera.", main, faces)
        h, w = frame.shape[:2]
        m = 5
        if main.x < m or main.y < m or main.x + main.w > w - m or main.y + main.h > h - m:
            return FrameCheck(False, "Face is cut off by the edge of the frame. Move back / re-centre.", main, faces)
        cx, cy = main.x + main.w / 2, main.y + main.h / 2
        if not (0.2 * w <= cx <= 0.8 * w and 0.15 * h <= cy <= 0.85 * h):
            return FrameCheck(False, "Move your face to the centre of the frame.", main, faces)
        crop = frame[max(main.y, 0):main.y + main.h, max(main.x, 0):main.x + main.w]
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        if float(cv2.Laplacian(gray, cv2.CV_64F).var()) < s.enroll_min_sharpness:
            return FrameCheck(False, "Image is blurry or too dark. Hold still and improve the lighting.", main, faces)
        return FrameCheck(True, "Face OK - press Capture.", main, faces)

    def capture(self, session: EnrollmentSession, frame: np.ndarray,
                check: Optional[FrameCheck] = None, now: Optional[float] = None) -> CaptureResult:
        s = self.settings
        now = time.monotonic() if now is None else now
        total_before = self.students.count_face_embeddings(session.student_id)

        def fail(msg: str) -> CaptureResult:
            return CaptureResult(False, msg, len(session.captured), total_before,
                                 len(session.captured) >= session.target)

        if total_before >= s.enroll_max_samples_per_student:
            return fail(f"This student already has the maximum of {s.enroll_max_samples_per_student} samples.")
        if now - session.last_capture_time < s.enroll_min_interval_seconds:
            return fail("Please wait a moment and change your pose slightly before the next capture.")
        check = check or self.check_frame(frame)
        if not check.ok or check.face is None:
            return fail(check.message)
        try:
            vec = self.engine.embed(frame, check.face)
        except AppError as exc:
            return fail(str(exc))
        except cv2.error as exc:
            return fail(f"Could not process this face ({exc}). Try again.")

        # Reject near-identical frames: they would not be genuinely different samples.
        existing = [v for _, _, v in self.students.list_face_embeddings(student_id=session.student_id)]
        for prev in existing + session.captured:
            if float(np.dot(vec, prev) / (np.linalg.norm(prev) or 1.0)) >= s.enroll_max_similarity:
                return fail("Too similar to an earlier sample. Change your head angle or expression a little.")

        # Refuse a face that already matches a DIFFERENT enrolled student (likely wrong student selected).
        if s.reject_cross_student_enrollment:
            for other_id, other_name, v in self.students.list_face_embeddings(exclude_student_id=session.student_id):
                if float(np.dot(vec, v) / (np.linalg.norm(v) or 1.0)) >= s.recognition_threshold:
                    return fail(f"This face already matches enrolled student {other_id} ({other_name}). "
                                f"Check that the correct student is selected.")

        self.students.add_face_embedding(session.student_id, vec, self.engine.model_name)
        session.captured.append(vec)
        session.last_capture_time = now
        complete = len(session.captured) >= session.target
        msg = (f"Enrollment complete: {len(session.captured)} new sample(s) saved." if complete
               else f"Sample {len(session.captured)} of {session.target} saved. Next: {session.next_prompt}")
        return CaptureResult(True, msg, len(session.captured), total_before + 1, complete)
