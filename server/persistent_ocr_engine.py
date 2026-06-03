from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

from .env_safety import apply_runtime_env
from .paddle_ocr_engine import OCRCandidate
from .plate_normalizer import NormalizedPlate, normalize_plate

apply_runtime_env()


class PersistentPaddleOCREngine:
    """Keep PaddleOCR warm in one isolated worker process.

    The older subprocess OCR wrapper started a brand-new Python/PaddleOCR process
    for every plate, which is reliable but slow. This class starts PaddleOCR once
    and reuses it for entry/exit OCR while still isolating Paddle from Torch/YOLO.
    """

    def __init__(self, lang: str = "en", use_gpu: bool = False, timeout_sec: float = 180.0) -> None:
        self.lang = lang
        self.use_gpu = use_gpu
        self.timeout_sec = timeout_sec
        self.project_root = Path(__file__).resolve().parents[1]
        self._lines: queue.Queue[str] = queue.Queue()
        self._tail: list[str] = []
        self._proc: subprocess.Popen[str] | None = None
        self._start_worker()

    def _runtime_env(self) -> dict[str, str]:
        env = os.environ.copy()
        env.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
        env.setdefault("OMP_NUM_THREADS", "1")
        env.setdefault("MKL_NUM_THREADS", "1")
        env.setdefault("OPENBLAS_NUM_THREADS", "1")
        env.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
        env.setdefault("FLAGS_use_mkldnn", "0")
        env.setdefault("FLAGS_enable_pir_api", "0")
        return env

    def _start_worker(self) -> None:
        cmd = [sys.executable, "-m", "server.ocr_persistent_worker", "--lang", self.lang]
        if self.use_gpu:
            cmd.append("--gpu")
        self._proc = subprocess.Popen(
            cmd,
            cwd=str(self.project_root),
            env=self._runtime_env(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        assert self._proc.stdout is not None
        t = threading.Thread(target=self._reader, args=(self._proc.stdout,), daemon=True)
        t.start()
        payload = self._wait_for({"__OCR_READY__", "__OCR_ERROR__"}, timeout=self.timeout_sec)
        if payload[0] == "__OCR_ERROR__":
            raise RuntimeError("Persistent PaddleOCR worker failed to start: " + str(payload[1]))

    def _reader(self, stream) -> None:  # type: ignore[no-untyped-def]
        for line in stream:
            line = line.rstrip("\n")
            self._tail.append(line)
            if len(self._tail) > 80:
                self._tail = self._tail[-80:]
            self._lines.put(line)

    def _wait_for(self, markers: set[str], timeout: float) -> tuple[str, dict]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            proc = self._proc
            if proc is not None and proc.poll() is not None and self._lines.empty():
                tail = "\n".join(self._tail[-40:])
                raise RuntimeError(f"PaddleOCR worker exited with code {proc.returncode}. Tail:\n{tail}")
            remaining = max(0.05, deadline - time.monotonic())
            try:
                line = self._lines.get(timeout=min(0.25, remaining))
            except queue.Empty:
                continue
            for marker in markers:
                if line.startswith(marker):
                    raw = line[len(marker):].strip()
                    try:
                        data = json.loads(raw) if raw else {}
                    except Exception:
                        data = {"raw": raw}
                    return marker, data
        tail = "\n".join(self._tail[-40:])
        raise RuntimeError(f"Timed out waiting for PaddleOCR worker response. Tail:\n{tail}")

    def read_best(self, image_paths: list[str | Path]) -> OCRCandidate:
        paths = [str(Path(p)) for p in image_paths]
        if not paths:
            return OCRCandidate(Path(""), "", 0.0, normalize_plate(""))
        proc = self._proc
        if proc is None or proc.poll() is not None or proc.stdin is None:
            self._start_worker()
            proc = self._proc
        assert proc is not None and proc.stdin is not None
        proc.stdin.write(json.dumps({"images": paths}, ensure_ascii=False) + "\n")
        proc.stdin.flush()
        marker, data = self._wait_for({"__OCR_JSON__", "__OCR_ERROR__"}, timeout=self.timeout_sec)
        if marker == "__OCR_ERROR__":
            raise RuntimeError("PaddleOCR worker failed: " + str(data.get("error", data)))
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

    def close(self) -> None:
        proc = self._proc
        if proc is None:
            return
        try:
            if proc.stdin and proc.poll() is None:
                proc.stdin.write("__QUIT__\n")
                proc.stdin.flush()
                proc.wait(timeout=2)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        self._proc = None
