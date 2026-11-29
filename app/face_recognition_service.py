"""Face detection + face embeddings + gallery matching.

Detector : YuNet  (OpenCV Zoo, MIT)        -> locates faces and 5 landmarks
Embedder : SFace  (OpenCV Zoo, Apache-2.0) -> 128-d embedding, compared with cosine similarity
Both run through OpenCV's built-in ONNX engine (cv2.FaceDetectorYN / cv2.FaceRecognizerSF), so
they need no compiler, no GPU and no extra Python packages, and the same ONNX files can later be
run with ONNX Runtime / TensorRT on a Jetson.

FaceGallery (matching) is pure NumPy and has no model dependency.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

import cv2
import numpy as np

from app.errors import ModelError
from app.models import FaceDetection
from config.settings import SFACE_FILE, YUNET_FILE

logger = logging.getLogger(__name__)
MODEL_NAME = "opencv-sface-2021dec"
_MIN_MODEL_BYTES = 100_000   # a Git-LFS pointer file is only ~130 bytes


def check_model_file(path: Path) -> None:
    if not path.exists():
        raise ModelError(f"Model file missing: {path}. Run  python scripts/download_models.py")
    size = path.stat().st_size
    if size < _MIN_MODEL_BYTES:
        raise ModelError(f"Model file {path.name} is only {size} bytes - it is a Git-LFS pointer or an "
                         f"incomplete download. Delete it and run  python scripts/download_models.py")


class FaceEngine:
    """Face detector + embedder. Not thread-safe: use it from one thread at a time."""
    model_name = MODEL_NAME

    def __init__(self, models_dir: Path | str, settings):
        self.models_dir = Path(models_dir)
        self.settings = settings
        self._detector = None
        self._recognizer = None

    @property
    def loaded(self) -> bool:
        return self._detector is not None and self._recognizer is not None

    def load(self) -> None:
        self._detector = self._recognizer = None
        if not (hasattr(cv2, "FaceDetectorYN") and hasattr(cv2, "FaceRecognizerSF")):
            raise ModelError(f"This OpenCV build ({cv2.__version__}) has no FaceDetectorYN/FaceRecognizerSF. "
                             f"Install opencv-python 4.8 or newer.")
        yunet, sface = self.models_dir / YUNET_FILE, self.models_dir / SFACE_FILE
        check_model_file(yunet)
        check_model_file(sface)
        try:
            detector = cv2.FaceDetectorYN.create(str(yunet), "", (320, 320), self.settings.face_detection_score,
                                                 0.3, 5000)
            recognizer = cv2.FaceRecognizerSF.create(str(sface), "")
            # self-test on a blank image: proves the ONNX graphs really load and run
            blank = np.zeros((240, 320, 3), np.uint8)
            detector.setInputSize((320, 240))
            detector.detect(blank)
        except cv2.error as exc:
            raise ModelError(f"Face models failed to initialise: {exc}") from exc
        self._detector, self._recognizer = detector, recognizer
        logger.info("Face detector and recogniser loaded from %s", self.models_dir)

    def detect(self, frame: np.ndarray) -> List[FaceDetection]:
        if not self.loaded:
            raise ModelError("Face models are not loaded.")
        h, w = frame.shape[:2]
        self._detector.setScoreThreshold(self.settings.face_detection_score)
        self._detector.setInputSize((w, h))
        _, faces = self._detector.detect(frame)
        if faces is None:
            return []
        out = []
        for row in faces:
            x, y, fw, fh = (int(round(v)) for v in row[:4])
            out.append(FaceDetection(x, y, fw, fh, float(row[14]), np.asarray(row, dtype=np.float32)))
        out.sort(key=lambda f: f.w * f.h, reverse=True)
        return out

    def embed(self, frame: np.ndarray, face: FaceDetection) -> np.ndarray:
        """L2-normalised 128-d embedding of an aligned face crop."""
        if not self.loaded:
            raise ModelError("Face models are not loaded.")
        aligned = self._recognizer.alignCrop(frame, face.raw)
        vec = np.asarray(self._recognizer.feature(aligned), dtype=np.float32).reshape(-1)
        norm = float(np.linalg.norm(vec))
        if norm == 0.0 or not np.isfinite(norm):
            raise ModelError("Face embedding could not be computed.")
        return vec / norm


@dataclass
class MatchResult:
    status: str                      # 'match' | 'unknown' | 'empty_gallery'
    student_id: Optional[str] = None
    name: Optional[str] = None
    score: Optional[float] = None    # best cosine similarity found (also reported for 'unknown')


class FaceGallery:
    """Enrolled embeddings in memory. A student's score is their BEST sample's cosine similarity.
    A face is accepted only if that score reaches `threshold` AND beats every other student by `margin`."""

    def __init__(self):
        self._ids: List[str] = []
        self._names = {}
        self._matrix = np.zeros((0, 0), dtype=np.float32)

    def set(self, entries: Sequence[Tuple[str, str, np.ndarray]]) -> None:
        ids, names, vecs = [], {}, []
        for sid, name, vec in entries:
            v = np.asarray(vec, dtype=np.float32).reshape(-1)
            n = float(np.linalg.norm(v))
            if n == 0 or not np.isfinite(n):
                continue
            ids.append(sid)
            names[sid] = name
            vecs.append(v / n)
        self._ids, self._names = ids, names
        self._matrix = np.vstack(vecs) if vecs else np.zeros((0, 0), dtype=np.float32)

    @property
    def sample_count(self) -> int:
        return len(self._ids)

    @property
    def student_count(self) -> int:
        return len(set(self._ids))

    def match(self, vector: np.ndarray, threshold: float, margin: float = 0.0) -> MatchResult:
        if not self._ids:
            return MatchResult("empty_gallery")
        q = np.asarray(vector, dtype=np.float32).reshape(-1)
        n = float(np.linalg.norm(q))
        if n == 0 or q.size != self._matrix.shape[1]:
            return MatchResult("unknown", score=None)
        scores = self._matrix @ (q / n)
        best = {}
        for sid, s in zip(self._ids, scores):
            if sid not in best or s > best[sid]:
                best[sid] = float(s)
        ranked = sorted(best.items(), key=lambda kv: kv[1], reverse=True)
        top_id, top_score = ranked[0]
        runner_up = ranked[1][1] if len(ranked) > 1 else None
        if top_score < threshold:
            return MatchResult("unknown", score=top_score)
        if runner_up is not None and top_score - runner_up < margin:
            return MatchResult("unknown", score=top_score)    # ambiguous between two students
        return MatchResult("match", top_id, self._names[top_id], top_score)
