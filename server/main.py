from __future__ import annotations

import argparse
import sys
from dataclasses import asdict
from pathlib import Path

from .config import AppConfig
from .lpr_pipeline import LPRPipeline
from .utils import print_json, resolve_path


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Test YOLO + PaddleOCR LPR pipeline")
    parser.add_argument("--image", action="append", help="Local image to process. Can be used multiple times.")
    parser.add_argument("--burst-count", type=int, default=None)
    parser.add_argument("--model", default=None)
    parser.add_argument("--gpu", action="store_true")
    parser.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    cfg = AppConfig.from_env()
    if args.burst_count:
        cfg.burst_count = args.burst_count
    if args.model:
        cfg.model_path = resolve_path(args.model)
    if args.gpu:
        cfg.use_gpu = True
        cfg.yolo_device = "0"

    pipeline = LPRPipeline(cfg)
    paths = [resolve_path(p) for p in (args.image or ["samples/original_image.jpg"])]
    result = pipeline.process_images(paths, tag="sample")

    print(f"[RESULT] {result.serial_line()}")
    print(result.json_payload())
    if args.json:
        print_json(asdict(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
