from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from .env_safety import apply_runtime_env
from .paddle_ocr_engine import OCRCandidate
from .plate_normalizer import NormalizedPlate, normalize_plate

apply_runtime_env()


class SubprocessPaddleOCREngine:
    """Run PaddleOCR in a separate Python process.

    Why: On Windows, torch/ultralytics and paddlepaddle can load conflicting
    Intel OpenMP runtimes when imported in the same Python process. The parking
    app needs YOLO in the parent process and PaddleOCR for OCR, so this wrapper
    isolates PaddleOCR while preserving the same read_best() API.
    """

    def __init__(self, lang: str = "en", use_gpu: bool = False, timeout_sec: float = 180.0) -> None:
        self.lang = lang
        self.use_gpu = use_gpu
        self.timeout_sec = timeout_sec

    def read_best(self, image_paths: list[str | Path]) -> OCRCandidate:
        paths = [str(Path(p)) for p in image_paths]
        if not paths:
            return OCRCandidate(Path(""), "", 0.0, normalize_plate(""))

        env = os.environ.copy()
        env.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
        env.setdefault("OMP_NUM_THREADS", "1")
        env.setdefault("MKL_NUM_THREADS", "1")
        env.setdefault("OPENBLAS_NUM_THREADS", "1")
        env.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
        env.setdefault("FLAGS_use_mkldnn", "0")
        env.setdefault("FLAGS_enable_pir_api", "0")

        cmd = [sys.executable, "-m", "server.ocr_subprocess_worker", "--lang", self.lang]
        if self.use_gpu:
            cmd.append("--gpu")
        cmd.extend(paths)

        project_root = Path(__file__).resolve().parents[1]
        proc = subprocess.run(
            cmd,
            cwd=str(project_root),
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=self.timeout_sec,
            check=False,
        )
        output = proc.stdout or ""
        marker = "__OCR_JSON__"
        json_line = ""
        for line in reversed(output.splitlines()):
            if line.startswith(marker):
                json_line = line[len(marker):].strip()
                break

        if proc.returncode != 0 or not json_line:
            tail = "\n".join(output.splitlines()[-40:])
            raise RuntimeError(
                "PaddleOCR subprocess failed. Last output lines:\n" + tail
            )

        data = json.loads(json_line)
        normalized_data = data.get("normalized") or {}
        try:
            normalized = NormalizedPlate(**normalized_data)
        except Exception:
            normalized = normalize_plate(str(data.get("raw_text", "")))
        return OCRCandidate(
            image_path=Path(data.get("image_path") or paths[0]),
            raw_text=str(data.get("raw_text") or ""),
            confidence=float(data.get("confidence") or 0.0),
            normalized=normalized,
        )
