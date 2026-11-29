"""Attendance sessions, records, the temporal-confirmation rule and the audit trail.
Contains no GUI or camera code."""
from __future__ import annotations

import sqlite3
from collections import deque
from datetime import date, datetime
from typing import Deque, Dict, List, Optional

from app.database import Database, like_pattern, now_iso, write_audit
from app.errors import SessionError, ValidationError
from app.models import AttendanceRecord, AttendanceSession, MarkResult

_RECORD_SELECT = (
    "SELECT r.id, r.session_id, r.student_id, r.student_name, r.marked_at, r.method, r.confidence, "
    "s.name AS session_name, s.session_date FROM attendance_records r "
    "JOIN attendance_sessions s ON s.id = r.session_id "
)


def _row_to_session(row: sqlite3.Row) -> AttendanceSession:
    return AttendanceSession(row["id"], row["name"], row["session_date"], row["started_at"],
                             row["ended_at"], row["status"])


def _row_to_record(row: sqlite3.Row) -> AttendanceRecord:
    return AttendanceRecord(row["id"], row["session_id"], row["student_id"], row["student_name"],
                            row["marked_at"], row["method"], row["confidence"],
                            row["session_name"], row["session_date"])


class ConfirmationTracker:
    """Temporal confirmation: a student is 'confirmed' only after being recognised in at least
    `min_confirmations` frames within the last `window_seconds`. Pure logic, easy to test."""

    def __init__(self, min_confirmations: int = 5, window_seconds: float = 4.0):
        self.min_confirmations = max(1, int(min_confirmations))
        self.window_seconds = float(window_seconds)
        self._hits: Dict[str, Deque[float]] = {}

    def observe(self, student_id: str, now: float) -> bool:
        q = self._hits.setdefault(student_id, deque())
        q.append(now)
        while q and now - q[0] > self.window_seconds:
            q.popleft()
        return len(q) >= self.min_confirmations

    def reset(self) -> None:
        self._hits.clear()


class AttendanceService:
    def __init__(self, db: Database):
        self.db = db

    # ---- sessions --------------------------------------------------------
    def start_session(self, name: str, session_date: Optional[str] = None) -> AttendanceSession:
        name = " ".join((name or "").split())
        if not name:
            raise ValidationError("A session name / class label is required.")
        if len(name) > 100:
            raise ValidationError("Session name is too long (max 100 characters).")
        session_date = (session_date or date.today().isoformat()).strip()
        try:
            datetime.strptime(session_date, "%Y-%m-%d")
        except ValueError as exc:
            raise ValidationError("Session date must be in YYYY-MM-DD format.") from exc
        ts = now_iso()
        try:
            with self.db.connect() as conn:
                cur = conn.execute(
                    "INSERT INTO attendance_sessions (name, session_date, started_at, status) "
                    "VALUES (?, ?, ?, 'active')", (name, session_date, ts))
                sid = int(cur.lastrowid)
                write_audit(conn, "session_started", session_id=sid, details=f"{name} ({session_date})")
        except sqlite3.IntegrityError as exc:
            raise SessionError("A session is already active. End it before starting a new one.") from exc
        return self.get_session(sid)

    def end_session(self, session_id: Optional[int] = None) -> AttendanceSession:
        active = self.get_active_session()
        if active is None or (session_id is not None and active.id != session_id):
            raise SessionError("There is no active session to end.")
        with self.db.connect() as conn:
            conn.execute("UPDATE attendance_sessions SET status = 'ended', ended_at = ? "
                         "WHERE id = ? AND status = 'active'", (now_iso(), active.id))
            write_audit(conn, "session_ended", session_id=active.id)
        return self.get_session(active.id)

    def get_session(self, session_id: int) -> AttendanceSession:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM attendance_sessions WHERE id = ?", (session_id,)).fetchone()
        if row is None:
            raise SessionError(f"Session {session_id} was not found.")
        return _row_to_session(row)

    def get_active_session(self) -> Optional[AttendanceSession]:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM attendance_sessions WHERE status = 'active'").fetchone()
        return _row_to_session(row) if row else None

    def list_sessions(self) -> List[AttendanceSession]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT * FROM attendance_sessions ORDER BY id DESC").fetchall()
        return [_row_to_session(r) for r in rows]

    # ---- marking ---------------------------------------------------------
    def mark_present(self, student_id: str, confidence: Optional[float] = None,
                     session_id: Optional[int] = None, method: str = "auto") -> MarkResult:
        """Mark a student present in the ACTIVE session (or the given active session).
        Duplicate protection is enforced by the UNIQUE(session_id, student_id) constraint."""
        if method not in ("auto", "manual"):
            raise ValidationError("Invalid attendance method.")
        try:
            with self.db.connect() as conn:
                if session_id is None:
                    srow = conn.execute("SELECT * FROM attendance_sessions WHERE status = 'active'").fetchone()
                else:
                    srow = conn.execute("SELECT * FROM attendance_sessions WHERE id = ?", (session_id,)).fetchone()
                if srow is None:
                    return MarkResult(False, "no_active_session")
                if srow["status"] != "active":
                    return MarkResult(False, "session_ended")
                student = conn.execute("SELECT student_id, full_name FROM students WHERE student_id = ?",
                                       (student_id,)).fetchone()
                if student is None:
                    return MarkResult(False, "student_not_found")
                cur = conn.execute(
                    "INSERT INTO attendance_records (session_id, student_id, student_name, marked_at, method, "
                    "confidence) VALUES (?, ?, ?, ?, ?, ?)",
                    (srow["id"], student["student_id"], student["full_name"], now_iso(), method,
                     None if confidence is None else float(confidence)))
                rid = int(cur.lastrowid)
        except sqlite3.IntegrityError:
            return MarkResult(False, "duplicate")
        return MarkResult(True, "marked", self.get_record(rid))

    def manual_mark(self, session_id: int, student_id: str, note: str = "") -> MarkResult:
        """Manual correction: add a student to any existing session (also past ones). Audited."""
        try:
            with self.db.connect() as conn:
                srow = conn.execute("SELECT * FROM attendance_sessions WHERE id = ?", (session_id,)).fetchone()
                if srow is None:
                    raise SessionError(f"Session {session_id} was not found.")
                student = conn.execute("SELECT student_id, full_name FROM students WHERE student_id = ?",
                                       (student_id,)).fetchone()
                if student is None:
                    return MarkResult(False, "student_not_found")
                cur = conn.execute(
                    "INSERT INTO attendance_records (session_id, student_id, student_name, marked_at, method, "
                    "confidence) VALUES (?, ?, ?, ?, 'manual', NULL)",
                    (session_id, student["student_id"], student["full_name"], now_iso()))
                rid = int(cur.lastrowid)
                write_audit(conn, "attendance_added_manually", student["student_id"], session_id,
                            (note or "").strip())
        except sqlite3.IntegrityError:
            return MarkResult(False, "duplicate")
        return MarkResult(True, "marked", self.get_record(rid))

    def remove_record(self, record_id: int, reason: str = "") -> AttendanceRecord:
        """Manual correction: remove an attendance record. The removal is written to the audit log."""
        with self.db.connect() as conn:
            row = conn.execute(_RECORD_SELECT + "WHERE r.id = ?", (record_id,)).fetchone()
            if row is None:
                raise ValidationError("Attendance record not found.")
            rec = _row_to_record(row)
            conn.execute("DELETE FROM attendance_records WHERE id = ?", (record_id,))
            write_audit(conn, "attendance_removed", rec.student_id, rec.session_id,
                        f"{rec.student_name}; originally marked {rec.marked_at} ({rec.method}); "
                        f"reason: {(reason or '').strip() or 'not given'}")
        return rec

    # ---- queries ---------------------------------------------------------
    def get_record(self, record_id: int) -> AttendanceRecord:
        with self.db.connect() as conn:
            row = conn.execute(_RECORD_SELECT + "WHERE r.id = ?", (record_id,)).fetchone()
        if row is None:
            raise ValidationError("Attendance record not found.")
        return _row_to_record(row)

    def query_records(self, session_id: Optional[int] = None, student_id: Optional[str] = None,
                      search: str = "") -> List[AttendanceRecord]:
        clauses, params = [], []          # clauses are fixed strings; user input only goes in params
        if session_id is not None:
            clauses.append("r.session_id = ?")
            params.append(session_id)
        if student_id:
            clauses.append("r.student_id = ?")
            params.append(student_id)
        search = (search or "").strip()
        if search:
            p = like_pattern(search)
            clauses.append("(r.student_id LIKE ? ESCAPE '\\' OR r.student_name LIKE ? ESCAPE '\\' "
                           "OR s.name LIKE ? ESCAPE '\\')")
            params.extend([p, p, p])
        sql = _RECORD_SELECT + ("WHERE " + " AND ".join(clauses) + " " if clauses else "")
        sql += "ORDER BY r.marked_at DESC, r.id DESC"
        with self.db.connect() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
        return [_row_to_record(r) for r in rows]

    def get_session_records(self, session_id: int) -> List[AttendanceRecord]:
        return self.query_records(session_id=session_id)

    def get_student_history(self, student_id: str) -> List[AttendanceRecord]:
        return self.query_records(student_id=student_id)

    def count_marked(self, session_id: int) -> int:
        with self.db.connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM attendance_records WHERE session_id = ?",
                                (session_id,)).fetchone()[0]

    def list_audit(self, limit: int = 200) -> List[dict]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT timestamp, action, student_id, session_id, details FROM audit_log "
                                "ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
        return [dict(r) for r in rows]
