import unittest

from tests.helpers import TempDbTestCase, unit
from app.attendance_service import AttendanceService
from app.errors import DuplicateStudentError, StudentNotFoundError, ValidationError
from app.student_service import StudentService


class TestStudentManagement(TempDbTestCase):
    def setUp(self):
        super().setUp()
        self.svc = StudentService(self.db)

    def test_add_and_get(self):
        s = self.svc.add_student(" ST001 ", "  Asha   Rao ", "CSE-A", "asha@example.com")
        self.assertEqual((s.student_id, s.full_name, s.class_name, s.email),
                         ("ST001", "Asha Rao", "CSE-A", "asha@example.com"))

    def test_required_fields_and_formats(self):
        with self.assertRaises(ValidationError): self.svc.add_student("", "Name")
        with self.assertRaises(ValidationError): self.svc.add_student("ST1", "   ")
        with self.assertRaises(ValidationError): self.svc.add_student("bad id!", "Name")
        with self.assertRaises(ValidationError): self.svc.add_student("ST1", "Name", email="not-an-email")
        self.assertEqual(self.svc.count_students(), 0)

    def test_duplicate_id_rejected_case_insensitively(self):
        self.svc.add_student("ST001", "A")
        with self.assertRaises(DuplicateStudentError): self.svc.add_student("ST001", "B")
        with self.assertRaises(DuplicateStudentError): self.svc.add_student("st001", "C")
        self.assertEqual(self.svc.count_students(), 1)

    def test_update_keeps_id(self):
        self.svc.add_student("ST001", "Old Name")
        s = self.svc.update_student("ST001", "New Name", "ECE", "")
        self.assertEqual((s.full_name, s.class_name), ("New Name", "ECE"))
        with self.assertRaises(StudentNotFoundError): self.svc.update_student("ST999", "X")

    def test_enrollment_status_follows_face_samples(self):
        self.svc.add_student("ST001", "A")
        self.assertEqual(self.svc.get_student("ST001").enrollment_status, "Not Enrolled")
        self.svc.add_face_embedding("ST001", unit(1), "m")
        s = self.svc.get_student("ST001")
        self.assertEqual((s.enrollment_status, s.sample_count), ("Enrolled", 1))
        self.assertEqual(self.svc.count_enrolled(), 1)

    def test_creating_a_record_does_not_create_attendance(self):
        self.svc.add_student("ST001", "A")
        att = AttendanceService(self.db)
        att.start_session("Class")
        self.assertEqual(att.query_records(), [])

    def test_embeddings_roundtrip_and_are_normalised(self):
        import numpy as np
        self.svc.add_student("ST001", "A")
        self.svc.add_face_embedding("ST001", unit(5) * 7.0, "m")
        ((sid, name, vec),) = self.svc.list_face_embeddings()
        self.assertEqual((sid, name), ("ST001", "A"))
        self.assertAlmostEqual(float(np.linalg.norm(vec)), 1.0, places=5)
        self.assertTrue(np.allclose(vec, unit(5), atol=1e-5))

    def test_embedding_for_unknown_student_rejected(self):
        with self.assertRaises(StudentNotFoundError): self.svc.add_face_embedding("NOPE", unit(1), "m")

    def test_invalid_embedding_rejected(self):
        import numpy as np
        self.svc.add_student("ST001", "A")
        with self.assertRaises(ValidationError): self.svc.add_face_embedding("ST001", np.zeros(128), "m")
        with self.assertRaises(ValidationError): self.svc.add_face_embedding("ST001", np.full(128, np.nan), "m")

    def test_delete_removes_face_data_but_keeps_attendance_history(self):
        self.svc.add_student("ST001", "Asha")
        self.svc.add_face_embedding("ST001", unit(1), "m")
        self.svc.add_face_embedding("ST001", unit(2), "m")
        att = AttendanceService(self.db)
        att.start_session("Class")
        att.mark_present("ST001", 0.9)
        removed = self.svc.delete_student("ST001")
        self.assertEqual(removed, 2)
        self.assertEqual(self.svc.list_face_embeddings(), [])
        self.assertEqual(self.svc.count_students(), 0)
        history = att.query_records()
        self.assertEqual([(r.student_id, r.student_name) for r in history], [("ST001", "Asha")])
        with self.assertRaises(StudentNotFoundError): self.svc.delete_student("ST001")

    def test_delete_face_data_only(self):
        self.svc.add_student("ST001", "A")
        self.svc.add_face_embedding("ST001", unit(1), "m")
        self.assertEqual(self.svc.delete_face_embeddings("ST001"), 1)
        self.assertEqual(self.svc.get_student("ST001").enrollment_status, "Not Enrolled")

    def test_search_treats_wildcards_literally(self):
        self.svc.add_student("ST001", "Asha")
        self.svc.add_student("ST002", "Bala")
        self.assertEqual(len(self.svc.list_students("%")), 0)
        self.assertEqual([s.student_id for s in self.svc.list_students("asha")], ["ST001"])


if __name__ == "__main__":
    unittest.main()
