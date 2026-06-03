from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from .env_safety import apply_runtime_env

apply_runtime_env()


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Persistent internal PaddleOCR worker")
    parser.add_argument("--lang", default="en")
    parser.add_argument("--gpu", action="store_true")
    return parser.parse_args(argv)


def emit(marker: str, payload: dict) -> None:
    print(marker + json.dumps(payload, ensure_ascii=False), flush=True)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    from .paddle_ocr_engine import PaddleOCREngine

    try:
        engine = PaddleOCREngine(lang=args.lang, use_gpu=args.gpu)
        emit("__OCR_READY__", {"ok": True, "mode": "persistent"})
    except Exception as exc:  # noqa: BLE001
        emit("__OCR_ERROR__", {"error": f"INIT_FAILED:{exc}"})
        return 2

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        if line == "__QUIT__":
            emit("__OCR_BYE__", {"ok": True})
            return 0
        try:
            req = json.loads(line)
            images = [Path(p) for p in req.get("images", [])]
            candidate = engine.read_best(images)
            payload = {
                "image_path": str(candidate.image_path),
                "raw_text": candidate.raw_text,
                "confidence": candidate.confidence,
                "normalized": asdict(candidate.normalized),
                "final_score": candidate.final_score,
            }
            emit("__OCR_JSON__", payload)
        except Exception as exc:  # noqa: BLE001
            emit("__OCR_ERROR__", {"error": str(exc)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
