"""Shared helpers for the automated tests (no camera or model files required)."""
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import Database  # noqa: E402
from app.models import FaceDetection, PersonBox  # noqa: E402


class TempDbTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="classroom_test_")
        self.db_path = os.path.join(self.tmp, "test.db")
        self.db = Database(self.db_path)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


def unit(seed: int, dim: int = 128) -> np.ndarray:
    v = np.random.default_rng(seed).normal(size=dim).astype(np.float32)
    return v / np.linalg.norm(v)


def variant(base: np.ndarray, noise: float, seed: int) -> np.ndarray:
    """A 'different photo of the same person': base plus noise, re-normalised."""
    v = base + noise * unit(seed + 1000)
    return (v / np.linalg.norm(v)).astype(np.float32)


class StubFaceEngine:
    """Stands in for the real face models. Each FaceDetection carries an index in .raw that
    selects which embedding embed() returns."""
    model_name = "stub-model"
    loaded = True

    def __init__(self):
        self.faces = []
        self.embeddings = []

    def detect(self, frame):
        return list(self.faces)

    def embed(self, frame, face):
        return self.embeddings[int(face.raw[0])]


def make_face(index=0, x=250, y=150, w=150, h=150, score=0.95) -> FaceDetection:
    return FaceDetection(x, y, w, h, score, np.array([index], dtype=np.float32))


class StubPersonDetector:
    loaded = True

    def __init__(self):
        self.boxes = []

    def detect(self, frame):
        return list(self.boxes)


def noisy_frame(h=480, w=640) -> np.ndarray:
    return np.random.default_rng(0).integers(0, 255, size=(h, w, 3), dtype=np.uint8)


__all__ = ["TempDbTestCase", "unit", "variant", "StubFaceEngine", "StubPersonDetector", "make_face",
           "noisy_frame", "PersonBox"]
