from __future__ import annotations

import json
from dataclasses import asdict, dataclass


@dataclass(slots=True)
class PlateResult:
    status: str
    plate: str
    raw_text: str
    confidence: float
    vehicle_hint: str
    image_path: str
    crop_path: str
    detector_source: str

    @property
    def ok_like(self) -> bool:
        return self.status in {"OK", "WARN"} and bool(self.plate)

    def serial_line(self) -> str:
        if self.status == "OK":
            return f"OK|{self.plate}|{self.confidence:.2f}"
        if self.status == "WARN":
            return f"WARN|{self.plate}|{self.confidence:.2f}"
        return f"ERR|{self.status}|{self.confidence:.2f}"

    def to_dict(self) -> dict:
        return asdict(self)

    def json_payload(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)


@dataclass(slots=True)
class ParkingSession:
    uid: str
    plate: str
    entry_time: str
    entry_confidence: float
    entry_image_path: str
    entry_crop_path: str
    vehicle_hint: str


@dataclass(slots=True)
class ParkingEvent:
    event_id: int | None
    uid: str
    direction: str
    plate: str
    confidence: float
    time: str
    status: str
    message: str
    image_path: str = ""
    crop_path: str = ""
