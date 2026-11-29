"""Webcam access (OpenCV). No GUI code; safe to reuse on Jetson (swap the pipeline string there)."""
from __future__ import annotations

import logging
import sys
from typing import List, Optional, Tuple

import cv2
import numpy as np

from app.errors import CameraError

logger = logging.getLogger(__name__)


def _backends() -> list:
    if sys.platform.startswith("win"):
        return [cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY]   # DirectShow first: fastest to open on Windows
    return [cv2.CAP_ANY]


class CameraService:
    def __init__(self, index: int = 0, width: int = 640, height: int = 480):
        self.index, self.width, self.height = index, width, height
        self._cap: Optional[cv2.VideoCapture] = None

    @property
    def is_open(self) -> bool:
        return self._cap is not None and self._cap.isOpened()

    def open(self) -> None:
        self.release()
        last_error = "unknown error"
        for backend in _backends():
            cap = cv2.VideoCapture(self.index, backend)
            if not cap.isOpened():
                cap.release()
                continue
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            for _ in range(15):               # first frames can be empty while the sensor warms up
                ok, frame = cap.read()
                if ok and frame is not None:
                    self._cap = cap
                    logger.info("Camera %s opened (backend %s)", self.index, backend)
                    return
            cap.release()
            last_error = "the camera opened but delivered no frames"
        raise CameraError(
            f"Could not open camera {self.index} ({last_error}). Check that it is connected, not used by "
            f"another application (Zoom, Teams, browser), and that Windows allows camera access for desktop "
            f"apps (Settings > Privacy & security > Camera). You can also pick another camera in Settings.")

    def read(self) -> Tuple[bool, Optional[np.ndarray]]:
        if not self.is_open:
            return False, None
        try:
            ok, frame = self._cap.read()
        except cv2.error:
            return False, None
        return bool(ok), frame if ok else None

    def release(self) -> None:
        if self._cap is not None:
            try:
                self._cap.release()
            finally:
                self._cap = None

    @staticmethod
    def list_available(max_index: int = 5) -> List[int]:
        """Probe camera indices (slow: opens each camera briefly). Call only when no camera is in use."""
        found = []
        for i in range(max_index):
            for backend in _backends():
                cap = cv2.VideoCapture(i, backend)
                opened = cap.isOpened()
                cap.release()
                if opened:
                    found.append(i)
                    break
        return found
