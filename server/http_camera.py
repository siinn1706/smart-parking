from __future__ import annotations

import time
from pathlib import Path
from urllib.parse import urljoin

import requests

from .utils import ensure_dir, timestamp


class ESP32CamHttpError(RuntimeError):
    pass


class ESP32CamHttp:
    """HTTP client for the WiFi ESP32-CAM firmware."""

    def __init__(self, base_url: str, timeout: float = 8.0) -> None:
        self.base_url = base_url.rstrip("/") + "/"
        self.timeout = timeout

    @property
    def capture_url(self) -> str:
        return urljoin(self.base_url, "capture")

    @property
    def status_url(self) -> str:
        return urljoin(self.base_url, "status")

    def status(self) -> str:
        try:
            r = requests.get(self.status_url, timeout=self.timeout)
            r.raise_for_status()
            return r.text.strip()
        except Exception as exc:  # noqa: BLE001
            raise ESP32CamHttpError(f"Camera status failed: {exc}") from exc

    def ping(self) -> bool:
        try:
            text = self.status()
            return "ESP32" in text or "ESP32_CAM" in text or text.startswith("{")
        except ESP32CamHttpError:
            return False

    def capture_one(self, output_dir: str | Path, tag: str = "wifi") -> Path:
        out_dir = ensure_dir(output_dir)
        name = f"{tag}_{timestamp()}.jpg"
        path = out_dir / name
        try:
            r = requests.get(self.capture_url, timeout=self.timeout)
            r.raise_for_status()
        except Exception as exc:  # noqa: BLE001
            raise ESP32CamHttpError(f"HTTP capture failed from {self.capture_url}: {exc}") from exc

        content_type = r.headers.get("Content-Type", "")
        if "image" not in content_type.lower() and not r.content.startswith(b"\xff\xd8"):
            snippet = r.text[:180] if r.text else str(r.content[:80])
            raise ESP32CamHttpError(f"Camera did not return JPEG. Content-Type={content_type!r}. Body={snippet!r}")
        if len(r.content) < 1024:
            raise ESP32CamHttpError(f"Camera JPEG too small: {len(r.content)} bytes")

        path.write_bytes(r.content)
        return path

    def capture_burst(self, output_dir: str | Path, count: int, delay_sec: float, tag: str = "wifi") -> list[Path]:
        paths: list[Path] = []
        for i in range(max(1, count)):
            paths.append(self.capture_one(output_dir, tag=f"{tag}_{i + 1:02d}"))
            if i + 1 < count:
                time.sleep(max(0.0, delay_sec))
        return paths
