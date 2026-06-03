from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow running this tool from any working directory, including directly from tools/.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from server.config import AppConfig
from server.http_camera import ESP32CamHttp
from server.lpr_pipeline import LPRPipeline
from server.utils import get_env, print_json


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default=str(get_env("CAMERA_BASE_URL", "http://192.168.1.60") or "http://192.168.1.60"))
    p.add_argument("--lpr", action="store_true", help="Run YOLO + PaddleOCR after capture")
    args = p.parse_args()

    cfg = AppConfig.from_env()
    cam = ESP32CamHttp(args.url, timeout=cfg.camera_timeout)
    print(f"[CAMERA] URL={args.url}")
    print("[CAMERA] status:")
    print(cam.status())
    print(f"[CAMERA] capturing {cfg.burst_count} frame(s)...")
    paths = cam.capture_burst(cfg.capture_raw_dir, cfg.burst_count, cfg.burst_delay, tag="wifi_test")
    print("[CAMERA] saved:")
    for path in paths:
        print(f"  {path}")

    if args.lpr:
        pipeline = LPRPipeline(cfg)
        result = pipeline.process_images(paths, tag="wifi_test")
        print("[RESULT]", result.serial_line())
        print_json(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
