import os
import sqlite3
import unittest

from tests.helpers import TempDbTestCase
from app.database import Database
from app.student_service import StudentService
from app.errors import DatabaseError


class TestDatabase(TempDbTestCase):
    def test_tables_created_automatically(self):
        with self.db.connect() as c:
            names = {r["name"] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for t in ("students", "face_embeddings", "attendance_sessions", "attendance_records", "audit_log"):
            self.assertIn(t, names)

    def test_data_persists_after_reopening(self):
        StudentService(self.db).add_student("ST001", "Asha Rao")
        reopened = Database(self.db_path)            # simulates restarting the application
        self.assertEqual(StudentService(reopened).get_student("ST001").full_name, "Asha Rao")

    def test_initialising_twice_does_not_wipe_data(self):
        StudentService(self.db).add_student("ST001", "Asha Rao")
        Database(self.db_path)
        Database(self.db_path)
        self.assertEqual(StudentService(self.db).count_students(), 1)

    def test_foreign_keys_enforced(self):
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.connect() as c:
                c.execute("INSERT INTO face_embeddings (student_id, embedding, dim, model_name, created_at) "
                          "VALUES ('NOPE', x'00', 1, 'm', 't')")

    def test_sql_injection_text_is_stored_literally(self):
        svc = StudentService(self.db)
        svc.add_student("ST001", "Robert'); DROP TABLE students;--")
        self.assertEqual(svc.count_students(), 1)
        self.assertIn("DROP TABLE", svc.get_student("ST001").full_name)

    def test_backup_creates_readable_copy(self):
        StudentService(self.db).add_student("ST001", "Asha Rao")
        dest = self.db.backup(os.path.join(self.tmp, "backups"))
        self.assertTrue(dest.exists())
        self.assertEqual(StudentService(Database(str(dest))).count_students(), 1)

    def test_unwritable_location_gives_friendly_error(self):
        blocker = os.path.join(self.tmp, "file.txt")
        open(blocker, "w").close()
        with self.assertRaises(DatabaseError):
            Database(os.path.join(blocker, "sub", "x.db"))   # parent is a file, not a directory


if __name__ == "__main__":
    unittest.main()
