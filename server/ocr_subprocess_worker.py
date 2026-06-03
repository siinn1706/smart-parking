from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from .env_safety import apply_runtime_env

apply_runtime_env()


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Internal PaddleOCR subprocess worker")
    parser.add_argument("--lang", default="en")
    parser.add_argument("--gpu", action="store_true")
    parser.add_argument("--timeout-note", default="")
    parser.add_argument("images", nargs="+")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    # Import PaddleOCR only inside this subprocess. The parent process may have
    # already imported torch/ultralytics, so keeping Paddle here avoids OpenMP
    # runtime collisions in the main controller.
    from .paddle_ocr_engine import PaddleOCREngine

    engine = PaddleOCREngine(lang=args.lang, use_gpu=args.gpu)
    candidate = engine.read_best([Path(p) for p in args.images])
    payload = {
        "image_path": str(candidate.image_path),
        "raw_text": candidate.raw_text,
        "confidence": candidate.confidence,
        "normalized": asdict(candidate.normalized),
        "final_score": candidate.final_score,
    }
    # PaddleOCR may print progress/log lines to stdout. The parent therefore
    # searches for this explicit marker and parses only the JSON after it.
    print("__OCR_JSON__" + json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
