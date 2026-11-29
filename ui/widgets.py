"""Small GUI helpers: BGR->QImage conversion, video label, overlay painting (Unicode-safe via QPainter)."""
from __future__ import annotations

import cv2
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QLabel, QSizePolicy

GREEN, RED, BLUE, GREY = QColor(0, 160, 60), QColor(205, 45, 45), QColor(40, 110, 200), QColor(110, 110, 110)


def bgr_to_qimage(frame: np.ndarray) -> QImage:
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    h, w, _ = rgb.shape
    return QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()   # copy: detach from numpy buffer


class VideoWidget(QLabel):
    def __init__(self, placeholder: str = "Camera is off"):
        super().__init__(placeholder)
        self._placeholder = placeholder
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(480, 360)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)  # avoid layout feedback loops
        self.setStyleSheet("background-color: #1e1e1e; color: #bbbbbb; border-radius: 6px;")
        self._last: QImage | None = None

    def show_image(self, image: QImage) -> None:
        self._last = image
        self._render()

    def clear_video(self) -> None:
        self._last = None
        self.setPixmap(QPixmap())
        self.setText(self._placeholder)

    def resizeEvent(self, event):  # noqa: N802 (Qt naming)
        super().resizeEvent(event)
        if self._last is not None:
            self._render()

    def _render(self) -> None:
        self.setPixmap(QPixmap.fromImage(self._last).scaled(
            self.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation))


def _label(p: QPainter, x: int, y: int, text: str, color: QColor) -> None:
    fm = p.fontMetrics()
    tw, th = fm.horizontalAdvance(text) + 10, fm.height() + 4
    top = max(0, y - th)
    p.fillRect(x, top, tw, th, color)
    p.setPen(QColor("white"))
    p.drawText(x + 5, top + fm.ascent() + 2, text)


def render_monitor_overlay(image: QImage, result, fps: float | None = None) -> QImage:
    """Draw person boxes, face boxes, names and counters onto the frame (runs in the worker thread)."""
    img = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    try:
        font = QFont()
        font.setPointSize(11)
        p.setFont(font)
        for person in result.persons:
            x1, y1, x2, y2 = person.box
            face = person.face
            if face is None:
                color, text = GREY, "Person (face not recognised)"
            elif face.status == "match":
                color, text = GREEN, face.label
            else:
                color, text = RED, face.label
            p.setPen(QPen(color, 3))
            p.drawRect(x1, y1, x2 - x1, y2 - y1)
            _label(p, x1, y1, text, color)
            if face is not None:
                fx, fy, fw, fh = face.box
                p.setPen(QPen(color, 1))
                p.drawRect(fx, fy, fw, fh)
        for face in result.orphan_faces:       # a face seen where YOLO found no person box
            fx, fy, fw, fh = face.box
            color = GREEN if face.status == "match" else RED
            p.setPen(QPen(color, 2))
            p.drawRect(fx, fy, fw, fh)
            _label(p, fx, fy, face.label, color)
        banner = f"People: {result.person_count}"
        if fps is not None:
            banner += f"   FPS: {fps:.1f}"
        _label(p, 0, 26, banner, BLUE)
    finally:
        p.end()
    return img


def render_enrollment_overlay(image: QImage, check) -> QImage:
    img = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    try:
        font = QFont()
        font.setPointSize(11)
        p.setFont(font)
        color = GREEN if check.ok else RED
        for f in check.faces:
            p.setPen(QPen(color if f is check.face else GREY, 3))
            p.drawRect(f.x, f.y, f.w, f.h)
        _label(p, 0, img.height(), check.message, color)
    finally:
        p.end()
    return img
