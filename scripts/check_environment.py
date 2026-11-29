"""Diagnose the installation.   Usage:  python scripts/check_environment.py [--camera]"""
import importlib
import platform
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.settings import MODELS_DIR, SFACE_FILE, YOLO_FILE, YUNET_FILE, Settings  # noqa: E402

print(f"Python {platform.python_version()} on {platform.system()} {platform.machine()}")
if not ((3, 10) <= sys.version_info[:2] <= (3, 12)):
    print("  WARNING: Python 3.11 is recommended (3.10-3.12 expected to work).")

for pkg in ("numpy", "cv2", "PySide6", "ultralytics", "torch"):
    try:
        mod = importlib.import_module(pkg)
        print(f"  [ok]      {pkg} {getattr(mod, '__version__', '')}")
    except ImportError as exc:
        print(f"  [MISSING] {pkg}  ({exc})")

for f in (YUNET_FILE, SFACE_FILE, YOLO_FILE):
    p = MODELS_DIR / f
    print(f"  [{'ok' if p.exists() and p.stat().st_size > 100_000 else 'MISSING'}]".ljust(12) + f" {p}")

try:
    from app.face_recognition_service import FaceEngine
    FaceEngine(MODELS_DIR, Settings()).load()
    print("  [ok]      face models load")
except Exception as exc:
    print(f"  [FAIL]    face models: {exc}")

if "--camera" in sys.argv:
    from app.camera_service import CameraService
    print("Probing cameras (indices 0-4)...", CameraService.list_available(5) or "none found")
