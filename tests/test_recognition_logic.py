"""Tests for matching, enrollment rules and the live pipeline using STUB models.
These verify the logic around the models, NOT the accuracy of the real YuNet/SFace/YOLO models."""
import unittest

import numpy as np

from tests.helpers import (TempDbTestCase, StubFaceEngine, StubPersonDetector, PersonBox, make_face,
                           noisy_frame, unit, variant)
from app.attendance_service import AttendanceService
from app.face_enrollment_service import FaceEnrollmentService
from app.face_recognition_service import FaceGallery
from app.monitor_pipeline import MonitorPipeline
from app.student_service import StudentService
from config.settings import Settings


class TestGallery(unittest.TestCase):
    def setUp(self):
        self.a, self.b = unit(1), unit(2)
        self.g = FaceGallery()
        self.g.set([("A", "Asha", self.a), ("A", "Asha", variant(self.a, 0.3, 1)), ("B", "Bala", self.b)])

    def test_exact_and_similar_faces_match(self):
        self.assertEqual(self.g.match(self.a, 0.45).student_id, "A")
        self.assertEqual(self.g.match(variant(self.a, 0.4, 7), 0.45).name, "Asha")
        self.assertEqual(self.g.match(self.b, 0.45).student_id, "B")

    def test_stranger_is_unknown_not_nearest_student(self):
        r = self.g.match(unit(999), 0.45)
        self.assertEqual(r.status, "unknown")
        self.assertIsNone(r.student_id)

    def test_below_threshold_is_unknown_even_if_best(self):
        r = self.g.match(variant(self.a, 3.0, 5), 0.9)
        self.assertEqual(r.status, "unknown")

    def test_ambiguous_between_two_students_is_unknown(self):
        mid = (self.a + self.b) / np.linalg.norm(self.a + self.b)
        r = self.g.match(mid, 0.3, margin=0.2)
        self.assertEqual(r.status, "unknown")

    def test_empty_gallery_and_bad_dimension(self):
        self.assertEqual(FaceGallery().match(self.a, 0.4).status, "empty_gallery")
        self.assertEqual(self.g.match(np.ones(5), 0.4).status, "unknown")


class TestEnrollment(TempDbTestCase):
    def setUp(self):
        super().setUp()
        self.settings = Settings()
        self.students = StudentService(self.db)
        self.engine = StubFaceEngine()
        self.svc = FaceEnrollmentService(self.engine, self.students, self.settings)
        self.students.add_student("ST001", "Asha")
        self.students.add_student("ST002", "Bala")
        self.frame = noisy_frame()
        self.base = unit(10)

    def _capture(self, session, face, emb, t):
        self.engine.faces = [face] if face is not None else []
        self.engine.embeddings = [emb]
        return self.svc.capture(session, self.frame, now=t)

    def test_rejects_no_face_multiple_faces_small_and_edge_faces(self):
        s = self.svc.start_session("ST001")
        self.assertIn("No face", self._capture(s, None, self.base, 0).message)
        self.engine.faces = [make_face(0), make_face(0, x=50, y=150)]
        self.assertIn("More than one", self.svc.check_frame(self.frame).message)
        self.assertIn("too small", self.svc.check_frame(self.frame, [make_face(w=60, h=60)]).message)
        self.assertIn("cut off", self.svc.check_frame(self.frame, [make_face(x=0)]).message)
        self.assertIn("centre", self.svc.check_frame(self.frame, [make_face(x=470, w=150)]).message)
        self.assertEqual(self.students.count_face_embeddings("ST001"), 0)

    def test_rejects_blurry_frame(self):
        flat = np.full((480, 640, 3), 128, np.uint8)
        self.assertIn("blurry", self.svc.check_frame(flat, [make_face()]).message)

    def test_same_frame_cannot_be_saved_repeatedly(self):
        s = self.svc.start_session("ST001")
        self.assertTrue(self._capture(s, make_face(), self.base, 0).ok)
        again = self._capture(s, make_face(), self.base, 5)
        self.assertFalse(again.ok)
        self.assertIn("similar", again.message)
        self.assertEqual(self.students.count_face_embeddings("ST001"), 1)

    def test_capture_interval_is_enforced(self):
        s = self.svc.start_session("ST001")
        self._capture(s, make_face(), self.base, 0)
        r = self._capture(s, make_face(), variant(self.base, 0.6, 1), 0.1)
        self.assertFalse(r.ok)
        self.assertIn("wait", r.message.lower())

    def test_full_enrollment_flow_marks_student_enrolled(self):
        s = self.svc.start_session("ST001")
        result = None
        for i in range(self.settings.enroll_target_samples):
            result = self._capture(s, make_face(), variant(self.base, 0.6, i), i * 2.0)
            self.assertTrue(result.ok, result.message)
        self.assertTrue(result.complete)
        st = self.students.get_student("ST001")
        self.assertEqual((st.enrollment_status, st.sample_count), ("Enrolled", self.settings.enroll_target_samples))

    def test_more_samples_can_be_added_later(self):
        s1 = self.svc.start_session("ST001")
        self._capture(s1, make_face(), variant(self.base, 0.6, 1), 0)
        s2 = self.svc.start_session("ST001")      # a later enrollment session
        self.assertTrue(self._capture(s2, make_face(), variant(self.base, 0.6, 2), 10).ok)
        self.assertEqual(self.students.count_face_embeddings("ST001"), 2)
        # ...and a frame identical to a sample from the EARLIER session is still rejected
        self.assertFalse(self._capture(s2, make_face(), variant(self.base, 0.6, 1), 20).ok)

    def test_face_already_enrolled_for_another_student_is_refused(self):
        s1 = self.svc.start_session("ST001")
        self._capture(s1, make_face(), self.base, 0)
        s2 = self.svc.start_session("ST002")
        r = self._capture(s2, make_face(), variant(self.base, 0.3, 4), 10)
        self.assertFalse(r.ok)
        self.assertIn("ST001", r.message)
        self.assertEqual(self.students.count_face_embeddings("ST002"), 0)

    def test_unknown_student_cannot_start_session(self):
        from app.errors import StudentNotFoundError
        with self.assertRaises(StudentNotFoundError): self.svc.start_session("NOPE")


class TestPipeline(TempDbTestCase):
    """Scripted version of the review demo: ST001 once, a stranger stays Unknown, then ST002."""

    def setUp(self):
        super().setUp()
        self.settings = Settings(min_confirmations=3, confirmation_window_seconds=5.0)
        self.students = StudentService(self.db)
        self.att = AttendanceService(self.db)
        self.engine = StubFaceEngine()
        self.persons = StubPersonDetector()
        self.a, self.b, self.stranger = unit(1), unit(2), unit(3)
        for sid, name, v in (("ST001", "Asha", self.a), ("ST002", "Bala", self.b)):
            self.students.add_student(sid, name)
            self.students.add_face_embedding(sid, v, "stub")
            self.students.add_face_embedding(sid, variant(v, 0.4, 3), "stub")
        self.gallery = FaceGallery()
        self.gallery.set(self.students.list_face_embeddings())
        self.pipe = MonitorPipeline(self.persons, self.engine, self.gallery, self.att, self.settings)
        self.frame = noisy_frame()
        self.t = 0.0

    def show(self, *embeddings, person_boxes=None):
        self.engine.embeddings = list(embeddings)
        self.engine.faces = [make_face(i, x=100 + 200 * i) for i in range(len(embeddings))]
        self.persons.boxes = person_boxes if person_boxes is not None else [
            PersonBox(60 + 200 * i, 50, 360 + 200 * i, 470, 0.9) for i in range(len(embeddings))]
        self.t += 0.2
        return self.pipe.process(self.frame, now=self.t)

    def run_frames(self, n, *embeddings):
        out = []
        for _ in range(n):
            out.append(self.show(*embeddings))
        return out

    def test_scripted_review_scenario(self):
        session = self.att.start_session("Demo")
        self.pipe.set_session(session.id)

        # ST001 appears: name shown immediately, attendance only after 3 confirmations, then exactly once
        results = self.run_frames(6, self.a)
        self.assertEqual(results[0].persons[0].face.name, "Asha")
        self.assertEqual([len(r.newly_marked) for r in results], [0, 0, 1, 0, 0, 0])
        self.assertEqual(self.att.count_marked(session.id), 1)

        # a stranger appears: Unknown, never marked, never a registered name
        results = self.run_frames(8, self.stranger)
        self.assertTrue(all(r.persons[0].face.status == "unknown" for r in results))
        self.assertTrue(all(r.persons[0].face.student_id is None for r in results))
        self.assertEqual(self.att.count_marked(session.id), 1)

        # ST002 appears: marked too; ST001 is not duplicated
        self.run_frames(6, self.b, self.a)
        self.assertEqual(self.att.count_marked(session.id), 2)
        self.assertEqual(sorted(r.student_id for r in self.att.get_session_records(session.id)),
                         ["ST001", "ST002"])

    def test_no_attendance_without_active_session_but_name_still_shown(self):
        results = self.run_frames(10, self.a)
        self.assertEqual(results[-1].persons[0].face.name, "Asha")
        self.assertEqual(self.att.query_records(), [])

    def test_ended_session_stops_marking(self):
        s = self.att.start_session("Demo")
        self.pipe.set_session(s.id)
        self.att.end_session()
        self.pipe.set_session(None)
        self.run_frames(10, self.a)
        self.assertEqual(self.att.query_records(), [])

    def test_flickering_recognition_does_not_confirm(self):
        s = self.att.start_session("Demo")
        self.pipe.set_session(s.id)
        for _ in range(4):
            self.show(self.a)             # 1 hit ...
            self.t += 10.0                # ... then long gap: window expires
        self.assertEqual(self.att.query_records(), [])

    def test_person_without_visible_face_is_counted_but_not_identified(self):
        self.engine.faces = []
        self.persons.boxes = [PersonBox(10, 10, 200, 400, 0.8), PersonBox(300, 10, 500, 400, 0.8)]
        r = self.pipe.process(self.frame, now=1.0)
        self.assertEqual((r.person_count, r.face_count), (2, 0))
        self.assertTrue(all(p.face is None for p in r.persons))

    def test_face_outside_any_person_box_is_reported_as_orphan(self):
        r = self.show(self.a, person_boxes=[])
        self.assertEqual((r.person_count, len(r.orphan_faces)), (0, 1))

    def test_students_deleted_mid_session_are_not_marked(self):
        s = self.att.start_session("Demo")
        self.pipe.set_session(s.id)
        self.students.delete_student("ST001")             # gallery still holds the old embedding
        self.run_frames(6, self.a)
        self.assertEqual(self.att.query_records(), [])

    def test_empty_gallery_everyone_unknown(self):
        self.gallery.set([])
        r = self.show(self.a)
        self.assertEqual(r.persons[0].face.status, "empty_gallery")
        self.assertEqual(r.persons[0].face.label, "Unknown")


if __name__ == "__main__":
    unittest.main()


class TestModelFileGuards(unittest.TestCase):
    """The app must never pretend a model is installed when the file is missing or is only an LFS pointer."""

    def test_missing_and_pointer_files_are_rejected(self):
        import os
        import tempfile
        from app.errors import ModelError
        from app.face_recognition_service import FaceEngine
        from app.person_detector import YoloPersonDetector
        from config.settings import YUNET_FILE
        d = tempfile.mkdtemp()
        engine = FaceEngine(d, Settings())
        with self.assertRaises(ModelError): engine.load()            # missing
        with open(os.path.join(d, YUNET_FILE), "w") as fh:
            fh.write("version https://git-lfs.github.com/spec/v1\n")   # an LFS pointer, 50 bytes
        with self.assertRaises(ModelError): engine.load()
        self.assertFalse(engine.loaded)
        with self.assertRaises(ModelError): engine.detect(noisy_frame())    # no silent dummy results
        det = YoloPersonDetector(os.path.join(d, "yolov8n.pt"), Settings())
        with self.assertRaises(ModelError): det.load()
        with self.assertRaises(ModelError): det.detect(noisy_frame())
