from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (QDateEdit, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QMessageBox,
                               QPushButton, QVBoxLayout, QWidget)

from app.errors import AppError
from ui.widgets import VideoWidget
from ui.workers import MonitorWorker, stop_worker


class LiveMonitorPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.worker: Optional[MonitorWorker] = None
        self.pipeline = None

        root = QHBoxLayout(self)
        self.video = VideoWidget()
        root.addWidget(self.video, 3)

        side = QVBoxLayout()
        root.addLayout(side, 1)

        # ---- attendance session controls -------------------------------------
        sess = QGroupBox("Attendance session")
        sl = QVBoxLayout(sess)
        self.session_name = QLineEdit()
        self.session_name.setPlaceholderText("Class / session name")
        self.session_date = QDateEdit(QDate.currentDate())
        self.session_date.setCalendarPopup(True)
        self.session_date.setDisplayFormat("yyyy-MM-dd")
        self.session_state = QLabel("No active session")
        self.session_state.setWordWrap(True)
        row = QHBoxLayout()
        self.start_session_btn = QPushButton("Start session")
        self.start_session_btn.setObjectName("PrimaryButton")
        self.end_session_btn = QPushButton("End session")
        row.addWidget(self.start_session_btn)
        row.addWidget(self.end_session_btn)
        for w in (self.session_name, self.session_date, self.session_state):
            sl.addWidget(w)
        sl.addLayout(row)
        side.addWidget(sess)

        # ---- monitoring controls ----------------------------------------------
        mon = QGroupBox("Monitoring")
        ml = QVBoxLayout(mon)
        row2 = QHBoxLayout()
        self.start_btn = QPushButton("Start monitoring")
        self.start_btn.setObjectName("PrimaryButton")
        self.stop_btn = QPushButton("Stop monitoring")
        row2.addWidget(self.start_btn)
        row2.addWidget(self.stop_btn)
        ml.addLayout(row2)
        self.status = QLabel("Stopped")
        self.status.setWordWrap(True)
        self.persons_label = QLabel("People detected: 0")
        self.recognized_label = QLabel("Unique students recognised: 0")
        self.present_label = QLabel("Students marked present: 0")
        self.fps_label = QLabel("FPS: -")
        for w in (self.status, self.persons_label, self.recognized_label, self.present_label, self.fps_label):
            ml.addWidget(w)
        side.addWidget(mon)

        side.addWidget(QLabel("Attendance marked in this session:"))
        self.marked_list = QListWidget()
        self.marked_list.setObjectName("MarkedList")
        side.addWidget(self.marked_list, 1)
        hint = QLabel("A name is shown when the match score reaches the threshold; attendance is recorded only "
                      "after repeated confirmation, once per session.")
        hint.setWordWrap(True)
        side.addWidget(hint)

        self.start_session_btn.clicked.connect(self._start_session)
        self.end_session_btn.clicked.connect(self._end_session)
        self.start_btn.clicked.connect(self.start_monitoring)
        self.stop_btn.clicked.connect(self.stop_monitoring)
        self._sync_buttons()

    # ---- sessions ---------------------------------------------------------------
    def _active(self):
        try:
            return self.ctx.attendance.get_active_session()
        except AppError as exc:
            self.session_state.setText(f"Database problem: {exc}")
            return None

    def _refresh_session_ui(self) -> None:
        active = self._active()
        if active:
            self.session_state.setText(f"ACTIVE: {active.name} ({active.session_date})")
            self.present_label.setText(f"Students marked present: {self.ctx.attendance.count_marked(active.id)}")
        else:
            self.session_state.setText("No active session - recognised students are NOT recorded.")
            self.present_label.setText("Students marked present: -")
        self._sync_buttons()

    def _start_session(self) -> None:
        try:
            s = self.ctx.attendance.start_session(self.session_name.text(),
                                                  self.session_date.date().toString("yyyy-MM-dd"))
        except AppError as exc:
            QMessageBox.warning(self, "Attendance session", str(exc))
            return
        self.marked_list.clear()
        if self.pipeline is not None:
            self.pipeline.set_session(s.id)
        self._refresh_session_ui()

    def _end_session(self) -> None:
        active = self._active()
        if active is None:
            return
        n = self.ctx.attendance.count_marked(active.id)
        answer = QMessageBox.question(
            self, "End session", f"End session '{active.name}'?\n{n} student(s) were marked present.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.ctx.attendance.end_session(active.id)
        except AppError as exc:
            QMessageBox.warning(self, "Attendance session", str(exc))
            return
        if self.pipeline is not None:
            self.pipeline.set_session(None)
        self._refresh_session_ui()

    def _sync_buttons(self) -> None:
        running = self.worker is not None
        has_session = self._active() is not None
        self.start_btn.setEnabled(not running)
        self.stop_btn.setEnabled(running)
        self.start_session_btn.setEnabled(not has_session)
        self.session_name.setEnabled(not has_session)
        self.session_date.setEnabled(not has_session)
        self.end_session_btn.setEnabled(has_session)

    # ---- monitoring --------------------------------------------------------------
    def start_monitoring(self) -> None:
        if self.worker is not None:
            return
        problems = self.ctx.monitoring_problems()
        if problems:
            QMessageBox.warning(self, "Cannot start monitoring", "\n".join(problems) +
                                "\n\nModels may still be loading (the first start takes a while), or are missing. "
                                "See the Settings page and the README (model setup).")
            return
        try:
            self.pipeline = self.ctx.build_pipeline()     # reloads enrolled faces from the database
        except AppError as exc:
            QMessageBox.warning(self, "Cannot start monitoring", str(exc))
            return
        active = self._active()
        self.pipeline.set_session(active.id if active else None)
        self.pipeline.reset_run()
        if self.ctx.gallery.student_count == 0:
            self.status.setText("No enrolled students yet: every face will be shown as Unknown.")
        self.worker = MonitorWorker(self.ctx.settings, self.pipeline)
        self.worker.frame_ready.connect(self._on_frame)
        self.worker.status.connect(self._on_status)
        self.worker.failed.connect(self._on_failed)
        self.worker.finished.connect(self._on_finished)
        self._sync_buttons()
        self.worker.start()

    def stop_monitoring(self) -> None:
        worker = self.worker
        if worker is not None:
            stop_worker(worker)
            self._on_finished()

    def _on_finished(self) -> None:
        if self.worker is None:
            return
        self.worker = None
        self.ctx.live_person_count = 0
        self.video.clear_video()
        self.persons_label.setText("People detected: 0")
        self.fps_label.setText("FPS: -")
        self._refresh_session_ui()

    def _on_status(self, text: str) -> None:
        if self.worker is not None or text == "Stopped":
            self.status.setText(text)

    def _on_failed(self, message: str) -> None:
        self.status.setText(f"Error: {message}")
        QMessageBox.critical(self, "Monitoring stopped", message)

    def _on_frame(self, image, result) -> None:
        if self.worker is None:
            return
        self.video.show_image(image)
        self.ctx.live_person_count = result.person_count
        self.persons_label.setText(f"People detected: {result.person_count}  (faces: {result.face_count})")
        self.recognized_label.setText(f"Unique students recognised: {result.recognized_unique}")
        self.fps_label.setText(f"FPS: {result.fps:.1f}")
        if result.warnings:
            self.status.setText(result.warnings[0])
        for rec in result.newly_marked:
            self.marked_list.insertItem(0, f"{rec.marked_at[11:]}  {rec.student_id}  {rec.student_name}")
        if result.newly_marked:
            self._refresh_session_ui()

    # ---- page lifecycle ------------------------------------------------------------
    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self._refresh_session_ui()

    def leave(self) -> None:
        self.stop_monitoring()           # one webcam: release it when leaving this page

    def shutdown(self) -> None:
        self.stop_monitoring()
