"""Person detection with YOLO (Ultralytics). Runs on CPU by default.

LICENSING NOTE: the `ultralytics` package and YOLOv8 weights are AGPL-3.0. That is fine for a
college project/prototype; for a commercial product obtain an Ultralytics licence or switch to an
Apache/MIT detector. Only this file would change.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import List

import numpy as np

from app.errors import ModelError
from app.models import PersonBox

logger = logging.getLogger(__name__)
_PERSON_CLASS_ID = 0  # COCO class 0 = person


class YoloPersonDetector:
    def __init__(self, model_path: Path | str, settings):
        self.model_path = Path(model_path)
        self.settings = settings
        self._model = None

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def load(self) -> None:
        self._model = None
        if not self.model_path.exists():
            raise ModelError(f"YOLO weights not found: {self.model_path}. Run  python scripts/download_models.py")
        if self.model_path.stat().st_size < 1_000_000:
            raise ModelError(f"YOLO weights file looks incomplete ({self.model_path.stat().st_size} bytes). "
                             f"Delete it and run  python scripts/download_models.py  again.")
        try:
            from ultralytics import YOLO  # imported lazily: it pulls in PyTorch and is slow to import
        except ImportError as exc:
            raise ModelError("The 'ultralytics' package is not installed. Run  pip install -r requirements.txt") from exc
        try:
            model = YOLO(str(self.model_path))
            model.predict(np.zeros((self.settings.yolo_image_size, self.settings.yolo_image_size, 3), np.uint8),
                          device="cpu", imgsz=self.settings.yolo_image_size, verbose=False)  # warm-up / self-test
        except Exception as exc:  # ultralytics/torch raise many exception types
            raise ModelError(f"YOLO model failed to initialise: {exc}") from exc
        self._model = model
        logger.info("YOLO person detector loaded from %s", self.model_path)

    def detect(self, frame: np.ndarray) -> List[PersonBox]:
        if self._model is None:
            raise ModelError("Person detector is not loaded.")
        result = self._model.predict(frame, classes=[_PERSON_CLASS_ID], conf=self.settings.person_confidence,
                                     imgsz=self.settings.yolo_image_size, device="cpu", verbose=False)[0]
        boxes = result.boxes
        if boxes is None or len(boxes) == 0:
            return []
        xyxy = boxes.xyxy.cpu().numpy()
        conf = boxes.conf.cpu().numpy()
        return [PersonBox(int(b[0]), int(b[1]), int(b[2]), int(b[3]), float(c)) for b, c in zip(xyxy, conf)]
