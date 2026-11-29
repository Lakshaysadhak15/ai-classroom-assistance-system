from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QVBoxLayout, QWidget

from app.errors import AppError


class DashboardPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        layout = QVBoxLayout(self)
        grid = QGridLayout()
        self.total = self._card(grid, 0, 0, "Registered students")
        self.enrolled = self._card(grid, 0, 1, "Enrolled for face recognition")
        self.persons = self._card(grid, 1, 0, "People currently detected")
        self.present = self._card(grid, 1, 1, "Marked present (active session)")
        layout.addLayout(grid)

        self.session_label = QLabel()
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        notice = QLabel("Face recognition can make mistakes. Recognition is a proposed attendance signal that "
                        "should be reviewed and corrected where necessary. Use only consenting test participants.")
        notice.setWordWrap(True)
        notice.setStyleSheet("color: #815b16; background: #fff8e8; border: 1px solid #f5e6bd; border-radius: 8px; padding: 10px;")
        for w in (self.session_label, self.status_label, notice):
            layout.addWidget(w)
        layout.addStretch(1)

        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.refresh)

    @staticmethod
    def _card(grid: QGridLayout, row: int, col: int, caption: str) -> QLabel:
        frame = QFrame()
        frame.setFrameShape(QFrame.Shape.StyledPanel)
        frame.setObjectName("MetricCard")
        box = QVBoxLayout(frame)
        box.setContentsMargins(16, 18, 16, 18)
        box.setSpacing(8)
        value = QLabel("-")
        value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        value.setStyleSheet("font-size: 30px; font-weight: 700; color: #214db4;")
        cap = QLabel(caption)
        cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cap.setStyleSheet("font-size: 9pt; color: #68788e; font-weight: 600;")
        box.addWidget(value)
        box.addWidget(cap)
        grid.addWidget(frame, row, col)
        return value

    def refresh(self) -> None:
        try:
            self.total.setText(str(self.ctx.students.count_students()))
            self.enrolled.setText(str(self.ctx.students.count_enrolled()))
            active = self.ctx.attendance.get_active_session()
            self.present.setText(str(self.ctx.attendance.count_marked(active.id)) if active else "-")
            self.session_label.setText(f"Active session: {active.name} ({active.session_date})" if active
                                       else "No active attendance session.")
        except AppError as exc:
            self.session_label.setText(f"Database problem: {exc}")
        self.persons.setText(str(self.ctx.live_person_count))
        face = "ready" if self.ctx.face_engine.loaded else f"NOT available - {self.ctx.model_errors['face']}"
        person = "ready" if self.ctx.person_detector.loaded else f"NOT available - {self.ctx.model_errors['person']}"
        self.status_label.setText(f"Face models: {face}\nPerson detector: {person}")

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self.refresh()
        self.timer.start()

    def hideEvent(self, event):  # noqa: N802
        super().hideEvent(event)
        self.timer.stop()

    def leave(self) -> None:
        pass

    def shutdown(self) -> None:
        self.timer.stop()
