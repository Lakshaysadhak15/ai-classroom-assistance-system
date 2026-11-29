"""CSV export of attendance records."""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
from typing import Iterable

from app.errors import ExportError
from app.models import AttendanceRecord

HEADER = ["Record ID", "Student ID", "Student Name", "Session ID", "Session Name", "Session Date",
          "Marked At", "Method", "Confidence"]


def _safe(value) -> str:
    """Neutralise spreadsheet formula injection (cells starting with = + - @)."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def default_export_name(prefix: str = "attendance") -> str:
    return f"{prefix}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"


def export_records_csv(records: Iterable[AttendanceRecord], path: Path | str) -> Path:
    """Write records to `path` (UTF-8 with BOM so Excel shows non-ASCII names correctly)."""
    path = Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(HEADER)
            for r in records:
                writer.writerow([r.id, _safe(r.student_id), _safe(r.student_name), r.session_id,
                                 _safe(r.session_name), r.session_date, r.marked_at, r.method,
                                 "" if r.confidence is None else f"{r.confidence:.3f}"])
    except OSError as exc:
        raise ExportError(f"Could not write the CSV file '{path}': {exc}. "
                          f"Close it if it is open in Excel and try again.") from exc
    return path
