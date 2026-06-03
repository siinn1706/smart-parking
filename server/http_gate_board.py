from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote, urljoin

import requests


class GateBoardHttpError(RuntimeError):
    pass


@dataclass(slots=True)
class CardEvent:
    uid: str
    seq: str = ""


class GateBoardHttp:
    """HTTP client for the WiFi ESP8266 RFID + servo board firmware."""

    def __init__(self, base_url: str, timeout: float = 3.0) -> None:
        self.base_url = base_url.rstrip("/") + "/"
        self.timeout = timeout

    def _get_text(self, path: str) -> str:
        url = urljoin(self.base_url, path)
        try:
            r = requests.get(url, timeout=(2.0, self.timeout), headers={"Connection": "close"})
            r.raise_for_status()
            return r.text.strip()
        except Exception as exc:  # noqa: BLE001
            raise GateBoardHttpError(f"Board request failed: {url}: {exc}") from exc

    def status(self) -> str:
        return self._get_text("status")

    def ping(self) -> bool:
        try:
            text = self.status()
            return "ESP8266" in text or "RFID" in text or text.startswith("{")
        except GateBoardHttpError:
            return False

    def pop_card(self) -> CardEvent | None:
        text = self._get_text("pop_card")
        if not text or text == "NONE":
            return None
        parts = text.split("|")
        if len(parts) >= 2 and parts[0] == "CARD":
            return CardEvent(uid=parts[1].strip().upper(), seq=parts[2].strip() if len(parts) > 2 else "")
        raise GateBoardHttpError(f"Unexpected /pop_card response: {text!r}")

    def open_gate(self, direction: str, plate: str, confidence: float | str) -> str:
        conf = f"{float(confidence):.2f}" if not isinstance(confidence, str) else confidence
        path = f"open?dir={quote(direction)}&plate={quote(plate or 'UNKNOWN')}&conf={quote(conf)}"
        return self._get_text(path)

    def deny(self, reason: str) -> str:
        return self._get_text(f"deny?reason={quote(reason[:80])}")

    def busy(self, message: str) -> str:
        return self._get_text(f"busy?msg={quote(message[:80])}")
