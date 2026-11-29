import sqlite3
import unittest

from tests.helpers import TempDbTestCase, unit
from app.attendance_service import AttendanceService, ConfirmationTracker
from app.errors import SessionError, ValidationError
from app.student_service import StudentService


class TestAttendance(TempDbTestCase):
    def setUp(self):
        super().setUp()
        self.students = StudentService(self.db)
        self.att = AttendanceService(self.db)
        self.students.add_student("ST001", "Asha Rao")
        self.students.add_student("ST002", "Bala K")

    def test_no_session_means_no_attendance(self):
        r = self.att.mark_present("ST001", 0.9)
        self.assertEqual((r.created, r.reason), (False, "no_active_session"))
        self.assertEqual(self.att.query_records(), [])

    def test_session_validation_and_single_active(self):
        with self.assertRaises(ValidationError): self.att.start_session("  ")
        with self.assertRaises(ValidationError): self.att.start_session("Class", "31-12-2026")
        s = self.att.start_session("Maths", "2026-10-14")
        self.assertTrue(s.is_active)
        with self.assertRaises(SessionError): self.att.start_session("Physics")
        self.att.end_session()
        self.assertIsNone(self.att.get_active_session())
        with self.assertRaises(SessionError): self.att.end_session()

    def test_marked_once_per_session(self):
        s = self.att.start_session("Maths")
        first = self.att.mark_present("ST001", 0.81)
        again = self.att.mark_present("ST001", 0.95)
        self.assertEqual((first.created, first.reason), (True, "marked"))
        self.assertEqual((again.created, again.reason), (False, "duplicate"))
        self.assertEqual(self.att.count_marked(s.id), 1)
        rec = first.record
        self.assertEqual((rec.student_id, rec.student_name, rec.method, rec.session_id),
                         ("ST001", "Asha Rao", "auto", s.id))

    def test_database_constraint_itself_blocks_duplicates(self):
        s = self.att.start_session("Maths")
        self.att.mark_present("ST001", 0.9)
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.connect() as c:
                c.execute("INSERT INTO attendance_records (session_id, student_id, student_name, marked_at, "
                          "method) VALUES (?, 'st001', 'x', 't', 'auto')", (s.id,))   # different letter case

    def test_cannot_mark_after_session_ended_or_unknown_student(self):
        s = self.att.start_session("Maths")
        self.assertEqual(self.att.mark_present("NOPE", 0.9).reason, "student_not_found")
        self.att.end_session()
        self.assertEqual(self.att.mark_present("ST001", 0.9, session_id=s.id).reason, "session_ended")
        self.assertEqual(self.att.mark_present("ST001", 0.9).reason, "no_active_session")

    def test_history_is_preserved_across_sessions(self):
        s1 = self.att.start_session("Maths", "2026-10-13")
        self.att.mark_present("ST001", 0.9)
        self.att.end_session()
        s2 = self.att.start_session("Physics", "2026-10-14")
        self.att.mark_present("ST001", 0.9)      # allowed: a different session
        self.att.mark_present("ST002", 0.8)
        self.assertEqual(len(self.att.get_session_records(s1.id)), 1)
        self.assertEqual(len(self.att.get_session_records(s2.id)), 2)
        self.assertEqual(len(self.att.get_student_history("ST001")), 2)
        self.assertEqual(len(self.att.query_records(search="physics")), 2)
        self.assertEqual(len(self.att.query_records(session_id=s2.id, student_id="ST002")), 1)

    def test_active_session_survives_restart(self):
        self.att.start_session("Maths")
        reopened = AttendanceService(type(self.db)(self.db_path))
        self.assertEqual(reopened.get_active_session().name, "Maths")

    def test_manual_add_and_audited_removal(self):
        s = self.att.start_session("Maths")
        self.att.end_session()
        added = self.att.manual_mark(s.id, "ST002", note="late arrival, confirmed by teacher")
        self.assertEqual((added.created, added.record.method), (True, "manual"))
        self.assertEqual(self.att.manual_mark(s.id, "ST002").reason, "duplicate")
        removed = self.att.remove_record(added.record.id, "marked by mistake")
        self.assertEqual(removed.student_id, "ST002")
        self.assertEqual(self.att.query_records(), [])
        actions = [a["action"] for a in self.att.list_audit()]
        self.assertIn("attendance_removed", actions)
        self.assertIn("attendance_added_manually", actions)
        self.assertTrue(any("marked by mistake" in a["details"] for a in self.att.list_audit()))
        with self.assertRaises(ValidationError): self.att.remove_record(9999)


class TestConfirmationTracker(unittest.TestCase):
    def test_needs_n_hits_inside_window(self):
        t = ConfirmationTracker(min_confirmations=3, window_seconds=2.0)
        self.assertFalse(t.observe("A", 0.0))
        self.assertFalse(t.observe("A", 0.5))
        self.assertTrue(t.observe("A", 1.0))

    def test_old_hits_expire(self):
        t = ConfirmationTracker(3, 2.0)
        t.observe("A", 0.0); t.observe("A", 0.5)
        self.assertFalse(t.observe("A", 5.0))          # first two are outside the window now

    def test_students_are_tracked_independently(self):
        t = ConfirmationTracker(2, 2.0)
        t.observe("A", 0.0)
        self.assertFalse(t.observe("B", 0.1))
        self.assertTrue(t.observe("A", 0.2))

    def test_single_frame_never_confirms_when_n_is_two(self):
        self.assertFalse(ConfirmationTracker(2, 2.0).observe("A", 0.0))


if __name__ == "__main__":
    unittest.main()
