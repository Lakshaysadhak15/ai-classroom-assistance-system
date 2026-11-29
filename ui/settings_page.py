from __future__ import annotations

from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QMessageBox,
                               QPushButton, QSpinBox, QVBoxLayout, QWidget)

from app.camera_service import CameraService
from app.errors import AppError
from config.settings import BACKUP_DIR, DB_PATH, MODELS_DIR, Settings


class SettingsPage(QWidget):
    reload_models_requested = None   # replaced by MainWindow with a callable

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        root = QVBoxLayout(self)

        box = QGroupBox("Recognition and camera")
        form = QFormLayout(box)
        self.camera_combo = QComboBox()
        self.camera_combo.setEditable(False)
        self.scan_btn = QPushButton("Scan for cameras")
        cam_row = QHBoxLayout()
        cam_row.addWidget(self.camera_combo, 1)
        cam_row.addWidget(self.scan_btn)
        form.addRow("Camera:", cam_row)
        self.threshold = self._dspin(0.20, 0.95, 0.01)
        self.margin = self._dspin(0.0, 0.5, 0.01)
        self.confirmations = QSpinBox()
        self.confirmations.setRange(1, 30)
        self.window_spin = self._dspin(1.0, 30.0, 0.5)
        self.person_conf = self._dspin(0.10, 0.95, 0.05)
        form.addRow("Recognition threshold (cosine, higher = stricter):", self.threshold)
        form.addRow("Margin over the runner-up student:", self.margin)
        form.addRow("Minimum recognition confirmations:", self.confirmations)
        form.addRow("... within (seconds):", self.window_spin)
        form.addRow("Person-detection confidence:", self.person_conf)
        buttons = QHBoxLayout()
        self.save_btn = QPushButton("Save settings")
        self.save_btn.setObjectName("PrimaryButton")
        self.reset_btn = QPushButton("Reset to defaults")
        buttons.addWidget(self.save_btn)
        buttons.addWidget(self.reset_btn)
        form.addRow(buttons)
        root.addWidget(box)

        status = QGroupBox("Model and camera status")
        sl = QVBoxLayout(status)
        self.model_label = QLabel()
        self.model_label.setWordWrap(True)
        self.reload_btn = QPushButton("Reload models")
        sl.addWidget(self.model_label)
        sl.addWidget(self.reload_btn)
        root.addWidget(status)

        data = QGroupBox("Data")
        dl = QVBoxLayout(data)
        dl.addWidget(QLabel(f"Database: {DB_PATH}\nModels folder: {MODELS_DIR}"))
        self.backup_btn = QPushButton("Back up database now")
        dl.addWidget(self.backup_btn)
        root.addWidget(data)
        root.addStretch(1)

        self.scan_btn.clicked.connect(self._scan)
        self.save_btn.clicked.connect(self._save)
        self.reset_btn.clicked.connect(self._reset)
        self.reload_btn.clicked.connect(lambda: self.reload_models_requested() if self.reload_models_requested else None)
        self.backup_btn.clicked.connect(self._backup)
        self._load_values()

    @staticmethod
    def _dspin(lo: float, hi: float, step: float) -> QDoubleSpinBox:
        s = QDoubleSpinBox()
        s.setRange(lo, hi)
        s.setSingleStep(step)
        s.setDecimals(2)
        return s

    def _load_values(self) -> None:
        s = self.ctx.settings
        self.camera_combo.clear()
        for i in range(0, 6):
            self.camera_combo.addItem(f"Camera {i}", i)
        self.camera_combo.setCurrentIndex(max(0, self.camera_combo.findData(s.camera_index)))
        self.threshold.setValue(s.recognition_threshold)
        self.margin.setValue(s.recognition_margin)
        self.confirmations.setValue(s.min_confirmations)
        self.window_spin.setValue(s.confirmation_window_seconds)
        self.person_conf.setValue(s.person_confidence)

    def _scan(self) -> None:
        self.scan_btn.setEnabled(False)
        self.scan_btn.setText("Scanning...")
        self.repaint()
        try:
            found = CameraService.list_available(5)
        finally:
            self.scan_btn.setEnabled(True)
            self.scan_btn.setText("Scan for cameras")
        if not found:
            QMessageBox.warning(self, "Cameras", "No camera could be opened. Check the connection, close other "
                                "apps that use the camera, and check Windows camera privacy settings.")
            return
        current = self.camera_combo.currentData()
        self.camera_combo.clear()
        for i in found:
            self.camera_combo.addItem(f"Camera {i}", i)
        idx = self.camera_combo.findData(current)
        self.camera_combo.setCurrentIndex(max(0, idx))

    def _save(self) -> None:
        s = self.ctx.settings
        s.camera_index = int(self.camera_combo.currentData() or 0)
        s.recognition_threshold = self.threshold.value()
        s.recognition_margin = self.margin.value()
        s.min_confirmations = self.confirmations.value()
        s.confirmation_window_seconds = self.window_spin.value()
        s.person_confidence = self.person_conf.value()
        try:
            s.save()
        except OSError as exc:
            QMessageBox.warning(self, "Settings", f"Could not save settings: {exc}")
            return
        QMessageBox.information(self, "Settings", "Saved. Settings take effect the next time monitoring or "
                                "enrollment is started.")

    def _reset(self) -> None:
        d = Settings()
        for name in ("camera_index", "recognition_threshold", "recognition_margin", "min_confirmations",
                     "confirmation_window_seconds", "person_confidence"):
            setattr(self.ctx.settings, name, getattr(d, name))
        self._load_values()

    def _backup(self) -> None:
        try:
            dest = self.ctx.db.backup(BACKUP_DIR)
        except AppError as exc:
            QMessageBox.warning(self, "Backup", str(exc))
            return
        QMessageBox.information(self, "Backup", f"Database backed up to:\n{dest}")

    def refresh_status(self) -> None:
        face = "loaded" if self.ctx.face_engine.loaded else f"NOT available - {self.ctx.model_errors['face']}"
        person = "loaded" if self.ctx.person_detector.loaded else f"NOT available - {self.ctx.model_errors['person']}"
        self.model_label.setText(f"Face detector + recogniser (YuNet + SFace): {face}\n"
                                 f"Person detector (YOLOv8n, CPU): {person}\n"
                                 f"Enrolled face samples in the database: "
                                 f"{self._sample_total()}")

    def _sample_total(self) -> str:
        try:
            return str(sum(s.sample_count for s in self.ctx.students.list_students()))
        except AppError:
            return "?"

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self._load_values()
        self.refresh_status()

    def leave(self) -> None:
        pass

    def shutdown(self) -> None:
        pass
