"""Download and VERIFY the AI model files into models/.   Usage:  python scripts/download_models.py

 - YuNet face detector   (OpenCV Zoo, MIT)         ~0.2 MB
 - SFace face embedder   (OpenCV Zoo, Apache-2.0)  ~37 MB
 - YOLOv8n person model  (Ultralytics, AGPL-3.0)   ~6 MB   (downloaded by the ultralytics package)

The script reports success only if each model actually loads. If a download fails (firewall, no internet),
see the 'Manual model download' section of README.md.
"""
import os
import shutil
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import MODELS_DIR, SFACE_FILE, YOLO_FILE, YUNET_FILE, Settings  # noqa: E402

ZOO = "https://github.com/opencv/opencv_zoo/raw/main/models"
URLS = {
    YUNET_FILE: f"{ZOO}/face_detection_yunet/{YUNET_FILE}",
    SFACE_FILE: f"{ZOO}/face_recognition_sface/{SFACE_FILE}",
}
MIN_BYTES = 100_000   # smaller files are Git-LFS pointers / error pages, not models


def fetch(name: str, url: str) -> bool:
    dest = MODELS_DIR / name
    if dest.exists() and dest.stat().st_size >= MIN_BYTES:
        print(f"[skip] {name} already present ({dest.stat().st_size:,} bytes)")
        return True
    print(f"[download] {name}\n           {url}")
    part = dest.with_suffix(dest.suffix + ".part")
    try:
        with urllib.request.urlopen(url, timeout=60) as resp, open(part, "wb") as out:
            shutil.copyfileobj(resp, out)
    except Exception as exc:
        print(f"[FAILED] {name}: {exc}")
        part.unlink(missing_ok=True)
        return False
    if part.stat().st_size < MIN_BYTES:
        print(f"[FAILED] {name}: downloaded only {part.stat().st_size} bytes (not a model file).")
        part.unlink(missing_ok=True)
        return False
    os.replace(part, dest)
    print(f"[ok] saved {dest} ({dest.stat().st_size:,} bytes)")
    return True


def fetch_yolo() -> bool:
    dest = MODELS_DIR / YOLO_FILE
    if dest.exists() and dest.stat().st_size > 1_000_000:
        print(f"[skip] {YOLO_FILE} already present")
        return True
    try:
        from ultralytics import YOLO
    except ImportError:
        print("[FAILED] 'ultralytics' is not installed. Run: pip install -r requirements.txt")
        return False
    print(f"[download] {YOLO_FILE} via the ultralytics package")
    old = os.getcwd()
    try:
        os.chdir(MODELS_DIR)
        YOLO(YOLO_FILE)                       # downloads the official weights when missing
    except Exception as exc:
        print(f"[FAILED] {YOLO_FILE}: {exc}")
        return False
    finally:
        os.chdir(old)
    if not dest.exists():                     # some versions store weights in their own weights_dir
        try:
            from ultralytics.utils import SETTINGS
            candidate = Path(SETTINGS.get("weights_dir", ".")) / YOLO_FILE
            if candidate.exists():
                shutil.copy2(candidate, dest)
        except Exception:
            pass
    ok = dest.exists() and dest.stat().st_size > 1_000_000
    print(f"[ok] saved {dest}" if ok else f"[FAILED] {YOLO_FILE} was not found after download.")
    return ok


def verify() -> bool:
    from app.face_recognition_service import FaceEngine
    from app.person_detector import YoloPersonDetector
    settings = Settings()
    ok = True
    try:
        FaceEngine(MODELS_DIR, settings).load()
        print("[verified] YuNet + SFace load and run.")
    except Exception as exc:
        ok = False
        print(f"[NOT VERIFIED] face models: {exc}")
    try:
        YoloPersonDetector(MODELS_DIR / YOLO_FILE, settings).load()
        print("[verified] YOLOv8n loads and runs on CPU.")
    except Exception as exc:
        ok = False
        print(f"[NOT VERIFIED] person model: {exc}")
    return ok


if __name__ == "__main__":
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    results = [fetch(n, u) for n, u in URLS.items()] + [fetch_yolo()]
    if not all(results):
        print("\nSome downloads failed. See README.md > 'Manual model download'.")
    print("\n--- verification ---")
    sys.exit(0 if (verify() and all(results)) else 1)
