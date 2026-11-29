from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton, QVBoxLayout,
                               QWidget)

from app.errors import AppError
from ui.widgets import VideoWidget
from ui.workers import EnrollmentWorker, stop_worker


class FaceEnrollmentPage(QWidget):
    enrollment_changed = Signal()

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.worker: Optional[EnrollmentWorker] = None
        self.session = None

        root = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("Student:"))
        self.combo = QComboBox()
        self.combo.setMinimumWidth(320)
        top.addWidget(self.combo, 1)
        self.start_btn = QPushButton("Start camera")
        self.stop_btn = QPushButton("Stop camera")
        self.clear_btn = QPushButton("Delete this student's face data")
        for b in (self.start_btn, self.stop_btn, self.clear_btn):
            top.addWidget(b)
        root.addLayout(top)

        self.video = VideoWidget()
        root.addWidget(self.video, 1)

        self.instruction = QLabel("Select a student and press 'Start camera'.")
        self.instruction.setStyleSheet("font-size: 16px; font-weight: bold;")
        self.instruction.setWordWrap(True)
        self.feedback = QLabel()
        self.feedback.setWordWrap(True)
        self.progress = QProgressBar()
        self.progress.setFormat("%v / %m samples this session")
        self.capture_btn = QPushButton("Capture sample")
        self.capture_btn.setMinimumHeight(40)
        for w in (self.instruction, self.progress, self.capture_btn, self.feedback):
            root.addWidget(w)
        tip = QLabel("Only one person may be in view. Face images are NOT saved: only numeric face embeddings "
                     "are stored. Capture several samples with slightly different head angles / expressions.")
        tip.setWordWrap(True)
        root.addWidget(tip)

        self.start_btn.clicked.connect(self.start_camera)
        self.stop_btn.clicked.connect(self.stop_camera)
        self.capture_btn.clicked.connect(self._capture)
        self.clear_btn.clicked.connect(self._clear_face_data)
        self._set_running(False)

    # ---- student list --------------------------------------------------------
    def populate(self, select_id: Optional[str] = None) -> None:
        current = select_id or self.combo.currentData()
        self.combo.clear()
        try:
            for s in self.ctx.students.list_students():
                self.combo.addItem(f"{s.student_id} - {s.full_name}  [{s.enrollment_status}, {s.sample_count}]",
                                   s.student_id)
        except AppError as exc:
            self.feedback.setText(str(exc))
            return
        if current:
            i = self.combo.findData(current)
            if i >= 0:
                self.combo.setCurrentIndex(i)

    def select_student(self, student_id: str) -> None:
        self.stop_camera()
        self.populate(student_id)

    def _set_running(self, running: bool) -> None:
        self.start_btn.setEnabled(not running)
        self.combo.setEnabled(not running)
        self.clear_btn.setEnabled(not running)
        self.stop_btn.setEnabled(running)
        self.capture_btn.setEnabled(running)

    # ---- camera / worker -----------------------------------------------------
    def start_camera(self) -> None:
        if self.worker is not None:
            return
        sid = self.combo.currentData()
        if not sid:
            QMessageBox.information(self, "Enrollment", "Add a student first (Student Management page).")
            return
        problems = self.ctx.enrollment_problems()
        if problems:
            QMessageBox.warning(self, "Face models unavailable", "\n".join(problems) +
                                "\n\nSee the Settings page and README (model setup).")
            return
        try:
            self.session = self.ctx.enrollment.start_session(sid)
        except AppError as exc:
            QMessageBox.warning(self, "Enrollment", str(exc))
            return
        self.progress.setRange(0, self.session.target)
        self.progress.setValue(0)
        self.instruction.setText(self.session.next_prompt)
        self.feedback.clear()
        self.worker = EnrollmentWorker(self.ctx.settings, self.ctx.enrollment, self.session)
        self.worker.preview.connect(self._on_preview)
        self.worker.capture_done.connect(self._on_capture_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.status.connect(lambda t: self.feedback.setText(t))
        self.worker.finished.connect(self._on_finished)
        self._set_running(True)
        self.worker.start()

    def stop_camera(self) -> None:
        worker = self.worker
        if worker is not None:
            stop_worker(worker)
            self._on_finished()

    def _on_finished(self) -> None:
        if self.worker is None:
            return
        self.worker = None
        self.video.clear_video()
        self._set_running(False)
        self.populate()
        self.enrollment_changed.emit()

    def _on_failed(self, message: str) -> None:
        QMessageBox.critical(self, "Camera / enrollment problem", message)

    def _on_preview(self, image, check) -> None:
        if self.worker is not None:
            self.video.show_image(image)

    def _capture(self) -> None:
        if self.worker is not None:
            self.worker.request_capture()

    def _on_capture_done(self, result) -> None:
        self.progress.setValue(min(result.captured_this_session, self.progress.maximum()))
        if result.ok:
            self.feedback.setStyleSheet("color: #1e8449; font-weight: bold;")
            self.feedback.setText(f"{result.message}  (total stored samples: {result.total_samples})")
            if result.complete:
                self.instruction.setText("Enrollment complete. You can stop the camera or capture extra samples.")
                QMessageBox.information(self, "Enrollment successful", result.message)
            else:
                self.instruction.setText(self.session.next_prompt)
        else:
            self.feedback.setStyleSheet("color: #c0392b; font-weight: bold;")
            self.feedback.setText(result.message)

    def _clear_face_data(self) -> None:
        sid = self.combo.currentData()
        if not sid:
            return
        answer = QMessageBox.question(
            self, "Delete face data", f"Delete ALL stored face samples of student {sid}?\n"
            f"The student record is kept but will be 'Not Enrolled'.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes:
            try:
                n = self.ctx.students.delete_face_embeddings(sid)
            except AppError as exc:
                QMessageBox.warning(self, "Error", str(exc))
                return
            self.feedback.setStyleSheet("")
            self.feedback.setText(f"{n} face sample(s) deleted.")
            self.populate()
            self.enrollment_changed.emit()

    # ---- page lifecycle ------------------------------------------------------
    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if self.worker is None:
            self.populate()

    def leave(self) -> None:
        self.stop_camera()

    def shutdown(self) -> None:
        self.stop_camera()
