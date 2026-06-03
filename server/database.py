from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from .result_types import ParkingSession
from .utils import ensure_dir, timestamp


class ParkingDatabase:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        ensure_dir(self.path.parent)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def close(self) -> None:
        self.conn.close()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS active_sessions (
                uid TEXT PRIMARY KEY,
                plate TEXT NOT NULL,
                entry_time TEXT NOT NULL,
                entry_confidence REAL NOT NULL,
                entry_image_path TEXT NOT NULL DEFAULT '',
                entry_crop_path TEXT NOT NULL DEFAULT '',
                vehicle_hint TEXT NOT NULL DEFAULT 'unknown'
            );

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid TEXT NOT NULL,
                direction TEXT NOT NULL,
                plate TEXT NOT NULL DEFAULT '',
                confidence REAL NOT NULL DEFAULT 0,
                time TEXT NOT NULL,
                status TEXT NOT NULL,
                message TEXT NOT NULL DEFAULT '',
                image_path TEXT NOT NULL DEFAULT '',
                crop_path TEXT NOT NULL DEFAULT '',
                linked_entry_time TEXT NOT NULL DEFAULT ''
            );
            """
        )
        self.conn.commit()

    def get_active(self, uid: str) -> ParkingSession | None:
        row = self.conn.execute("SELECT * FROM active_sessions WHERE uid = ?", (uid,)).fetchone()
        if row is None:
            return None
        return ParkingSession(
            uid=row["uid"],
            plate=row["plate"],
            entry_time=row["entry_time"],
            entry_confidence=float(row["entry_confidence"]),
            entry_image_path=row["entry_image_path"],
            entry_crop_path=row["entry_crop_path"],
            vehicle_hint=row["vehicle_hint"],
        )

    def create_entry(
        self,
        uid: str,
        plate: str,
        confidence: float,
        image_path: str,
        crop_path: str,
        vehicle_hint: str,
        status: str = "ENTRY_OK",
        message: str = "",
    ) -> ParkingSession:
        now = timestamp()
        self.conn.execute(
            """
            INSERT OR REPLACE INTO active_sessions
            (uid, plate, entry_time, entry_confidence, entry_image_path, entry_crop_path, vehicle_hint)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (uid, plate, now, confidence, image_path, crop_path, vehicle_hint),
        )
        self.add_event(
            uid=uid,
            direction="IN",
            plate=plate,
            confidence=confidence,
            status=status,
            message=message,
            image_path=image_path,
            crop_path=crop_path,
            linked_entry_time=now,
        )
        self.conn.commit()
        return ParkingSession(uid, plate, now, confidence, image_path, crop_path, vehicle_hint)

    def close_exit(
        self,
        session: ParkingSession,
        exit_plate: str,
        confidence: float,
        status: str,
        message: str,
        image_path: str = "",
        crop_path: str = "",
    ) -> None:
        self.add_event(
            uid=session.uid,
            direction="OUT",
            plate=exit_plate or session.plate,
            confidence=confidence,
            status=status,
            message=message,
            image_path=image_path,
            crop_path=crop_path,
            linked_entry_time=session.entry_time,
        )
        self.conn.execute("DELETE FROM active_sessions WHERE uid = ?", (session.uid,))
        self.conn.commit()

    def add_event(
        self,
        uid: str,
        direction: str,
        plate: str,
        confidence: float,
        status: str,
        message: str = "",
        image_path: str = "",
        crop_path: str = "",
        linked_entry_time: str = "",
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO events
            (uid, direction, plate, confidence, time, status, message, image_path, crop_path, linked_entry_time)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (uid, direction, plate, float(confidence), timestamp(), status, message, image_path, crop_path, linked_entry_time),
        )

    def list_active(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM active_sessions ORDER BY entry_time DESC").fetchall()
        return [dict(row) for row in rows]

    def list_events(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(row) for row in rows]

    def reset(self) -> None:
        self.conn.execute("DELETE FROM active_sessions")
        self.conn.execute("DELETE FROM events")
        self.conn.commit()
