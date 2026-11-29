"""Plain data classes shared between services (no GUI or database code here)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np


@dataclass
class Student:
    student_id: str
    full_name: str
    class_name: str = ""
    email: str = ""
    created_at: str = ""
    updated_at: str = ""
    sample_count: int = 0

    @property
    def enrolled(self) -> bool:
        return self.sample_count > 0

    @property
    def enrollment_status(self) -> str:
        return "Enrolled" if self.enrolled else "Not Enrolled"


@dataclass
class AttendanceSession:
    id: int
    name: str
    session_date: str
    started_at: str
    ended_at: Optional[str]
    status: str  # 'active' | 'ended'

    @property
    def is_active(self) -> bool:
        return self.status == "active"


@dataclass
class AttendanceRecord:
    id: int
    session_id: int
    student_id: str
    student_name: str
    marked_at: str
    method: str                 # 'auto' (face recognition) | 'manual'
    confidence: Optional[float]
    session_name: str = ""
    session_date: str = ""


@dataclass
class MarkResult:
    """Outcome of an attempt to mark attendance. reason is one of:
    marked, duplicate, no_active_session, session_ended, student_not_found."""
    created: bool
    reason: str
    record: Optional[AttendanceRecord] = None


@dataclass
class PersonBox:
    x1: int
    y1: int
    x2: int
    y2: int
    conf: float


@dataclass
class FaceDetection:
    x: int
    y: int
    w: int
    h: int
    score: float
    raw: Optional[np.ndarray] = field(default=None, repr=False)  # 15-value YuNet row (box+landmarks+score)
