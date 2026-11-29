import csv
import json
import os
import unittest

from tests.helpers import TempDbTestCase
from app.attendance_service import AttendanceService
from app.errors import ExportError
from app.export_service import HEADER, export_records_csv
from app.student_service import StudentService
from config.settings import Settings


class TestExport(TempDbTestCase):
    def test_csv_contents(self):
        StudentService(self.db).add_student("ST001", "Asha Rao")
        att = AttendanceService(self.db)
        s = att.start_session("Maths", "2026-10-14")
        att.mark_present("ST001", 0.8123)
        path = export_records_csv(att.get_session_records(s.id), os.path.join(self.tmp, "out", "a.csv"))
        with open(path, newline="", encoding="utf-8-sig") as fh:
            rows = list(csv.reader(fh))
        self.assertEqual(rows[0], HEADER)
        self.assertEqual(len(rows), 2)
        self.assertEqual((rows[1][1], rows[1][2], rows[1][4], rows[1][5], rows[1][7], rows[1][8]),
                         ("ST001", "Asha Rao", "Maths", "2026-10-14", "auto", "0.812"))

    def test_empty_export_writes_header_only(self):
        path = export_records_csv([], os.path.join(self.tmp, "e.csv"))
        with open(path, newline="", encoding="utf-8-sig") as fh:
            self.assertEqual(list(csv.reader(fh)), [HEADER])

    def test_formula_injection_neutralised(self):
        StudentService(self.db).add_student("ST001", "=HYPERLINK(\"http://x\")")
        att = AttendanceService(self.db)
        s = att.start_session("Maths")
        att.mark_present("ST001")
        path = export_records_csv(att.get_session_records(s.id), os.path.join(self.tmp, "f.csv"))
        with open(path, newline="", encoding="utf-8-sig") as fh:
            self.assertTrue(list(csv.reader(fh))[1][2].startswith("'="))

    def test_unwritable_path_gives_friendly_error(self):
        blocker = os.path.join(self.tmp, "file.txt")
        open(blocker, "w").close()
        with self.assertRaises(ExportError):
            export_records_csv([], os.path.join(blocker, "x.csv"))


class TestSettings(unittest.TestCase):
    def test_roundtrip_clamping_and_corruption(self):
        import tempfile
        d = tempfile.mkdtemp()
        p = os.path.join(d, "settings.json")
        s = Settings(recognition_threshold=0.6, min_confirmations=7)
        s.save(p)
        self.assertEqual(Settings.load(p).recognition_threshold, 0.6)
        with open(p, "w") as fh:
            json.dump({"recognition_threshold": 5.0, "min_confirmations": "abc", "unknown_key": 1}, fh)
        loaded = Settings.load(p)
        self.assertEqual(loaded.recognition_threshold, 0.95)      # clamped
        self.assertEqual(loaded.min_confirmations, 5)             # invalid value ignored -> default
        with open(p, "w") as fh:
            fh.write("{not json")
        self.assertEqual(Settings.load(p).recognition_threshold, 0.45)


if __name__ == "__main__":
    unittest.main()
