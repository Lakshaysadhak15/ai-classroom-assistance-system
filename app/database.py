"""SQLite database layer. A new connection is opened per operation, which makes the
services safe to call from both the GUI thread and the video worker thread.
All SQL uses parameters; no user input is ever concatenated into a statement."""
from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional

from app.errors import DatabaseError

logger = logging.getLogger(__name__)
SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS students (
    student_id  TEXT PRIMARY KEY COLLATE NOCASE,
    full_name   TEXT NOT NULL CHECK (length(trim(full_name)) > 0),
    class_name  TEXT NOT NULL DEFAULT '',
    email       TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS face_embeddings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id  TEXT NOT NULL COLLATE NOCASE
                REFERENCES students(student_id) ON DELETE CASCADE ON UPDATE CASCADE,
    embedding   BLOB NOT NULL,
    dim         INTEGER NOT NULL,
    model_name  TEXT NOT NULL,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_face_embeddings_student ON face_embeddings(student_id);

CREATE TABLE IF NOT EXISTS attendance_sessions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL,
    session_date TEXT NOT NULL,
    started_at   TEXT NOT NULL,
    ended_at     TEXT,
    status       TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'ended'))
);
-- at most one active session at any time
CREATE UNIQUE INDEX IF NOT EXISTS idx_one_active_session
    ON attendance_sessions(status) WHERE status = 'active';
CREATE INDEX IF NOT EXISTS idx_sessions_date ON attendance_sessions(session_date);

-- student_id/student_name are stored as a snapshot WITHOUT a foreign key to students,
-- so attendance history survives if a student is later deleted.
CREATE TABLE IF NOT EXISTS attendance_records (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   INTEGER NOT NULL REFERENCES attendance_sessions(id),
    student_id   TEXT NOT NULL COLLATE NOCASE,
    student_name TEXT NOT NULL,
    marked_at    TEXT NOT NULL,
    method       TEXT NOT NULL CHECK (method IN ('auto', 'manual')),
    confidence   REAL,
    UNIQUE (session_id, student_id)
);
CREATE INDEX IF NOT EXISTS idx_records_student ON attendance_records(student_id);

CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp   TEXT NOT NULL,
    action      TEXT NOT NULL,
    student_id  TEXT,
    session_id  INTEGER,
    details     TEXT NOT NULL DEFAULT ''
);
"""


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def write_audit(conn: sqlite3.Connection, action: str, student_id: Optional[str] = None,
                session_id: Optional[int] = None, details: str = "") -> None:
    conn.execute(
        "INSERT INTO audit_log (timestamp, action, student_id, session_id, details) VALUES (?, ?, ?, ?, ?)",
        (now_iso(), action, student_id, session_id, details),
    )


def like_pattern(term: str) -> str:
    """Escape LIKE wildcards in user text. Use with  ... LIKE ? ESCAPE '\\'  """
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class Database:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._initialize()
        except (OSError, sqlite3.Error) as exc:
            raise DatabaseError(f"Could not open or create the database at {self.path}: {exc}") from exc

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.path), timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except sqlite3.IntegrityError:
            conn.rollback()
            raise  # services translate constraint violations into friendly errors
        except sqlite3.Error as exc:
            conn.rollback()
            raise DatabaseError(f"Database error: {exc}") from exc
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _initialize(self) -> None:
        conn = sqlite3.connect(str(self.path), timeout=10)
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(SCHEMA)
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")  # constant, not user input
            conn.commit()
        finally:
            conn.close()

    def backup(self, dest_dir: Path | str) -> Path:
        """Create a consistent copy of the database using SQLite's online backup API."""
        dest_dir = Path(dest_dir)
        try:
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / f"classroom_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
            src = sqlite3.connect(str(self.path), timeout=10)
            dst = sqlite3.connect(str(dest))
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()
            return dest
        except (OSError, sqlite3.Error) as exc:
            raise DatabaseError(f"Backup failed: {exc}") from exc
