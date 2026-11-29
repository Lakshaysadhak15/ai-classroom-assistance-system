"""Student records and their stored face embeddings (kept in sync via ON DELETE CASCADE)."""
from __future__ import annotations

import re
import sqlite3
from typing import List, Optional, Tuple

import numpy as np

from app.database import Database, like_pattern, now_iso, write_audit
from app.errors import DuplicateStudentError, StudentNotFoundError, ValidationError
from app.models import Student

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-/]{0,31}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_STUDENT_SELECT = (
    "SELECT s.student_id, s.full_name, s.class_name, s.email, s.created_at, s.updated_at, "
    "COUNT(f.id) AS sample_count "
    "FROM students s LEFT JOIN face_embeddings f ON f.student_id = s.student_id "
)


def _row_to_student(row: sqlite3.Row) -> Student:
    return Student(row["student_id"], row["full_name"], row["class_name"], row["email"],
                   row["created_at"], row["updated_at"], row["sample_count"])


def validate_student_fields(student_id: str, full_name: str, class_name: str = "",
                            email: str = "") -> Tuple[str, str, str, str]:
    student_id = (student_id or "").strip()
    full_name = " ".join((full_name or "").split())
    class_name = " ".join((class_name or "").split())
    email = (email or "").strip()
    if not student_id:
        raise ValidationError("Student ID / roll number is required.")
    if not _ID_RE.match(student_id):
        raise ValidationError("Student ID may contain only letters, digits and _ . - / (max 32 characters).")
    if not full_name:
        raise ValidationError("Full name is required.")
    if len(full_name) > 100:
        raise ValidationError("Full name is too long (max 100 characters).")
    if len(class_name) > 60:
        raise ValidationError("Class / section / department is too long (max 60 characters).")
    if email and (len(email) > 120 or not _EMAIL_RE.match(email)):
        raise ValidationError("Email address is not valid.")
    return student_id, full_name, class_name, email


class StudentService:
    def __init__(self, db: Database):
        self.db = db

    # ---- student records -------------------------------------------------
    def add_student(self, student_id: str, full_name: str, class_name: str = "", email: str = "") -> Student:
        student_id, full_name, class_name, email = validate_student_fields(
            student_id, full_name, class_name, email)
        ts = now_iso()
        try:
            with self.db.connect() as conn:
                conn.execute(
                    "INSERT INTO students (student_id, full_name, class_name, email, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)", (student_id, full_name, class_name, email, ts, ts))
                write_audit(conn, "student_added", student_id=student_id, details=full_name)
        except sqlite3.IntegrityError as exc:
            raise DuplicateStudentError(f"A student with ID '{student_id}' already exists.") from exc
        return self.get_student(student_id)

    def get_student(self, student_id: str) -> Student:
        with self.db.connect() as conn:
            row = conn.execute(_STUDENT_SELECT + "WHERE s.student_id = ? GROUP BY s.student_id",
                               (student_id,)).fetchone()
        if row is None:
            raise StudentNotFoundError(f"Student '{student_id}' was not found.")
        return _row_to_student(row)

    def list_students(self, search: str = "") -> List[Student]:
        sql = _STUDENT_SELECT
        params: tuple = ()
        search = (search or "").strip()
        if search:
            sql += ("WHERE s.student_id LIKE ? ESCAPE '\\' OR s.full_name LIKE ? ESCAPE '\\' "
                    "OR s.class_name LIKE ? ESCAPE '\\' ")
            p = like_pattern(search)
            params = (p, p, p)
        sql += "GROUP BY s.student_id ORDER BY s.student_id COLLATE NOCASE"
        with self.db.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [_row_to_student(r) for r in rows]

    def update_student(self, student_id: str, full_name: str, class_name: str = "", email: str = "") -> Student:
        """The student ID is the key linking faces and attendance, so it cannot be changed."""
        student_id, full_name, class_name, email = validate_student_fields(
            student_id, full_name, class_name, email)
        with self.db.connect() as conn:
            cur = conn.execute(
                "UPDATE students SET full_name = ?, class_name = ?, email = ?, updated_at = ? "
                "WHERE student_id = ?", (full_name, class_name, email, now_iso(), student_id))
            if cur.rowcount == 0:
                raise StudentNotFoundError(f"Student '{student_id}' was not found.")
            write_audit(conn, "student_updated", student_id=student_id)
        return self.get_student(student_id)

    def delete_student(self, student_id: str) -> int:
        """Delete the student and (by cascade) all stored face embeddings.
        Attendance history is intentionally kept. Returns the number of embeddings removed."""
        with self.db.connect() as conn:
            row = conn.execute("SELECT full_name FROM students WHERE student_id = ?", (student_id,)).fetchone()
            if row is None:
                raise StudentNotFoundError(f"Student '{student_id}' was not found.")
            n = conn.execute("SELECT COUNT(*) FROM face_embeddings WHERE student_id = ?",
                             (student_id,)).fetchone()[0]
            conn.execute("DELETE FROM students WHERE student_id = ?", (student_id,))
            write_audit(conn, "student_deleted", student_id=student_id,
                        details=f"{row['full_name']}; {n} face embedding(s) deleted")
        return n

    def count_students(self) -> int:
        with self.db.connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]

    def count_enrolled(self) -> int:
        with self.db.connect() as conn:
            return conn.execute("SELECT COUNT(DISTINCT student_id) FROM face_embeddings").fetchone()[0]

    # ---- face embeddings -------------------------------------------------
    def add_face_embedding(self, student_id: str, vector: np.ndarray, model_name: str) -> int:
        vec = np.asarray(vector, dtype=np.float32).reshape(-1)
        if vec.size == 0 or not np.all(np.isfinite(vec)):
            raise ValidationError("Invalid face embedding.")
        norm = float(np.linalg.norm(vec))
        if norm == 0.0:
            raise ValidationError("Invalid face embedding (zero vector).")
        vec = (vec / norm).astype("<f4")
        try:
            with self.db.connect() as conn:
                cur = conn.execute(
                    "INSERT INTO face_embeddings (student_id, embedding, dim, model_name, created_at) "
                    "VALUES (?, ?, ?, ?, ?)", (student_id, vec.tobytes(), int(vec.size), model_name, now_iso()))
                return int(cur.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise StudentNotFoundError(f"Student '{student_id}' was not found.") from exc

    def list_face_embeddings(self, student_id: Optional[str] = None,
                             exclude_student_id: Optional[str] = None) -> List[Tuple[str, str, np.ndarray]]:
        sql = ("SELECT s.student_id, s.full_name, f.embedding FROM face_embeddings f "
               "JOIN students s ON s.student_id = f.student_id")
        params: tuple = ()
        if student_id is not None:
            sql += " WHERE s.student_id = ?"
            params = (student_id,)
        elif exclude_student_id is not None:
            sql += " WHERE s.student_id <> ?"
            params = (exclude_student_id,)
        sql += " ORDER BY f.id"
        with self.db.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [(r["student_id"], r["full_name"], np.frombuffer(r["embedding"], dtype="<f4").copy())
                for r in rows]

    def count_face_embeddings(self, student_id: str) -> int:
        with self.db.connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM face_embeddings WHERE student_id = ?",
                                (student_id,)).fetchone()[0]

    def delete_face_embeddings(self, student_id: str) -> int:
        with self.db.connect() as conn:
            n = conn.execute("DELETE FROM face_embeddings WHERE student_id = ?", (student_id,)).rowcount
            write_audit(conn, "face_data_deleted", student_id=student_id, details=f"{n} embedding(s)")
        return n
