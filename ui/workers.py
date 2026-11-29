"""Background threads. All camera reads and AI inference happen here so the GUI never freezes.
Stop a worker with  worker.requestInterruption(); worker.wait()  -- the camera is released in run()'s
`finally` block, so no thread or camera handle is left behind."""
from __future__ import annotations

import logging
import threading
import time

from PySide6.QtCore import QThread, Signal

from app.camera_service import CameraService
from app.errors import CameraError
from ui.widgets import bgr_to_qimage, render_enrollment_overlay, render_monitor_overlay

logger = logging.getLogger(__name__)
_MAX_READ_FAILURES = 30


class MonitorWorker(QThread):
    frame_ready = Signal(object, object)   # QImage (with overlay), FrameResult
    status = Signal(str)
    failed = Signal(str)

    def __init__(self, settings, pipeline, parent=None):
        super().__init__(parent)
        self.settings, self.pipeline = settings, pipeline

    def run(self) -> None:
        camera = CameraService(self.settings.camera_index, self.settings.frame_width, self.settings.frame_height)
        try:
            self.status.emit("Opening camera...")
            try:
                camera.open()
            except CameraError as exc:
                self.failed.emit(str(exc))
                return
            self.status.emit("Monitoring")
            failures, fps, prev = 0, 0.0, time.perf_counter()
            while not self.isInterruptionRequested():
                ok, frame = camera.read()
                if not ok or frame is None:
                    failures += 1
                    if failures >= _MAX_READ_FAILURES:
                        self.failed.emit("The camera stopped delivering frames (was it disconnected?).")
                        return
                    self.msleep(30)
                    continue
                failures = 0
                try:
                    result = self.pipeline.process(frame)
                except Exception as exc:               # model/runtime failure: report it, never fake results
                    logger.exception("Processing error")
                    self.failed.emit(f"Processing error: {exc}")
                    return
                now = time.perf_counter()
                dt, prev = now - prev, now
                if dt > 0:
                    fps = (1.0 / dt) if fps == 0.0 else 0.9 * fps + 0.1 * (1.0 / dt)
                result.fps = fps
                image = render_monitor_overlay(bgr_to_qimage(frame), result,
                                               fps if self.settings.show_fps else None)
                self.frame_ready.emit(image, result)
        finally:
            camera.release()
            self.status.emit("Stopped")


class EnrollmentWorker(QThread):
    preview = Signal(object, object)       # QImage (with overlay), FrameCheck
    capture_done = Signal(object)          # CaptureResult
    status = Signal(str)
    failed = Signal(str)

    def __init__(self, settings, service, session, parent=None):
        super().__init__(parent)
        self.settings, self.service, self.session = settings, service, session
        self._capture_requested = threading.Event()

    def request_capture(self) -> None:
        self._capture_requested.set()

    def run(self) -> None:
        camera = CameraService(self.settings.camera_index, self.settings.frame_width, self.settings.frame_height)
        try:
            self.status.emit("Opening camera...")
            try:
                camera.open()
            except CameraError as exc:
                self.failed.emit(str(exc))
                return
            self.status.emit("Camera ready")
            failures = 0
            while not self.isInterruptionRequested():
                ok, frame = camera.read()
                if not ok or frame is None:
                    failures += 1
                    if failures >= _MAX_READ_FAILURES:
                        self.failed.emit("The camera stopped delivering frames (was it disconnected?).")
                        return
                    self.msleep(30)
                    continue
                failures = 0
                try:
                    check = self.service.check_frame(frame)
                    if self._capture_requested.is_set():
                        self._capture_requested.clear()
                        self.capture_done.emit(self.service.capture(self.session, frame, check=check))
                except Exception as exc:
                    logger.exception("Enrollment error")
                    self.failed.emit(f"Enrollment error: {exc}")
                    return
                self.preview.emit(render_enrollment_overlay(bgr_to_qimage(frame), check), check)
        finally:
            camera.release()
            self.status.emit("Camera stopped")


class ModelLoaderThread(QThread):
    model_loaded = Signal(str, bool, str)   # which ('face'|'person'), success, message

    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.context = context

    def run(self) -> None:
        ok, msg = self.context.load_face_engine()
        self.model_loaded.emit("face", ok, msg)
        ok, msg = self.context.load_person_detector()      # slow: imports PyTorch
        self.model_loaded.emit("person", ok, msg)


def stop_worker(worker: QThread | None, timeout_ms: int = 10000) -> None:
    if worker is not None and worker.isRunning():
        worker.requestInterruption()
        if not worker.wait(timeout_ms):
            logger.error("Worker thread did not stop within %d ms", timeout_ms)
