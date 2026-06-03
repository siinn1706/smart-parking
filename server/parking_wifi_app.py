from __future__ import annotations

import argparse
import sys
import time
from difflib import SequenceMatcher
from pathlib import Path

from .config import AppConfig
from .database import ParkingDatabase
from .http_camera import ESP32CamHttp, ESP32CamHttpError
from .http_gate_board import GateBoardHttp, GateBoardHttpError
from .lpr_pipeline import LPRPipeline
from .result_types import ParkingSession, PlateResult
from .utils import get_env, print_json, resolve_path


def normalize_uid(uid: str) -> str:
    return "".join(ch for ch in uid.upper() if ch in "0123456789ABCDEF") or uid.strip().upper()


def plate_similarity(a: str, b: str) -> float:
    a = "".join(ch for ch in a.upper() if ch.isalnum())
    b = "".join(ch for ch in b.upper() if ch.isalnum())
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def accept_entry_result(result: PlateResult, cfg: AppConfig) -> tuple[bool, str]:
    if result.status == "OK" and result.confidence >= cfg.min_entry_confidence:
        return True, "OK"
    if cfg.accept_warn_entry and result.status == "WARN" and result.plate and result.confidence >= cfg.min_entry_confidence:
        return True, "WARN_ACCEPTED"
    if result.plate and result.confidence >= max(0.35, cfg.min_entry_confidence - 0.15):
        return True, "LOW_CONF_ACCEPTED_FOR_DEMO"
    return False, f"{result.status}:{result.confidence:.2f}"


class WiFiParkingController:
    def __init__(self, cfg: AppConfig) -> None:
        self.cfg = cfg
        self.camera_base_url = str(get_env("CAMERA_BASE_URL", "http://192.168.1.60") or "http://192.168.1.60")
        self.board_base_url = str(get_env("BOARD_BASE_URL", "http://192.168.1.61") or "http://192.168.1.61")
        self.poll_interval = float(get_env("BOARD_POLL_INTERVAL", "0.55") or "0.55")
        self.camera = ESP32CamHttp(self.camera_base_url, timeout=cfg.camera_timeout)
        self.board = GateBoardHttp(self.board_base_url, timeout=cfg.board_command_timeout)
        self.db = ParkingDatabase(cfg.database_path)
        self.pipeline = LPRPipeline(cfg)
        self.last_card_time: dict[str, float] = {}
        self.board_fail_count = 0

        print(f"[DATABASE] {cfg.database_path}")
        print(f"[CONFIG] camera={self.camera_base_url} | board={self.board_base_url}")
        print(
            f"[CONFIG] poll_interval={self.poll_interval}s | "
            f"entry_burst={cfg.entry_burst_count} | exit_burst={cfg.exit_burst_count} | "
            f"entry_ocr_variants={cfg.entry_ocr_variant_limit} | exit_ocr_variants={cfg.exit_ocr_variant_limit} | "
            f"exit_ocr={cfg.verify_plate_on_exit}"
        )

    def run(self) -> int:
        print("[CHECK] Testing WiFi devices...")
        if self.camera.ping():
            print(f"[CAMERA] OK: {self.camera_base_url}")
        else:
            print(f"[CAMERA][WARN] Cannot reach {self.camera_base_url}. Check ESP32-CAM IP/power/WiFi.")

        if self.board.ping():
            print(f"[BOARD] OK: {self.board_base_url}")
        else:
            print(f"[BOARD][WARN] Cannot reach {self.board_base_url}. Check NodeMCU IP/power/WiFi.")

        print("[SYSTEM] WiFi mode ready. Scan RFID card. Ctrl+C to stop.")
        try:
            while True:
                try:
                    event = self.board.pop_card()
                except GateBoardHttpError as exc:
                    self.board_fail_count += 1
                    if self.board_fail_count <= 2 or self.board_fail_count % 5 == 0:
                        print(f"[BOARD][WARN] pop_card failed x{self.board_fail_count}: {exc}")
                    time.sleep(max(0.8, self.poll_interval))
                    continue

                self.board_fail_count = 0
                if event is not None:
                    uid = normalize_uid(event.uid)
                    if uid:
                        self.handle_card(uid)
                time.sleep(self.poll_interval)
        except KeyboardInterrupt:
            print("\n[SYSTEM] Stopped by user.")
            return 0
        finally:
            try:
                if hasattr(self.pipeline.ocr, "close"):
                    self.pipeline.ocr.close()
            except Exception:
                pass
            self.db.close()

    def capture_and_read_wifi(self, tag: str, burst_count: int | None = None, ocr_variant_limit: int | None = None) -> PlateResult:
        count = self.cfg.burst_count if burst_count is None else burst_count
        print(f"[CAMERA] Capturing {count} frame(s) from {self.camera.capture_url}...")
        paths = self.camera.capture_burst(
            self.cfg.capture_raw_dir,
            count,
            self.cfg.burst_delay,
            tag=tag,
        )
        return self.pipeline.process_images(paths, tag=tag, ocr_variant_limit=ocr_variant_limit)

    def handle_card(self, uid: str) -> None:
        now = time.monotonic()
        last = self.last_card_time.get(uid, 0.0)
        if now - last < self.cfg.duplicate_card_window_sec:
            print(f"[CARD] duplicate ignored: {uid}")
            try:
                self.board.busy("DUPLICATE_CARD_WAIT")
            except GateBoardHttpError:
                pass
            return
        self.last_card_time[uid] = now

        session = self.db.get_active(uid)
        if session is None:
            self._handle_entry(uid)
        else:
            self._handle_exit(session)

    def _handle_entry(self, uid: str) -> None:
        print(f"\n[ENTRY] UID={uid} has no active record. Capturing plate...")
        try:
            self.board.busy("ENTRY_CAPTURE")
        except GateBoardHttpError as exc:
            print(f"[BOARD][WARN] busy signal failed: {exc}")

        try:
            result = self.capture_and_read_wifi(
                tag=f"in_{uid}",
                burst_count=self.cfg.entry_burst_count,
                ocr_variant_limit=self.cfg.entry_ocr_variant_limit,
            )
        except Exception as exc:  # noqa: BLE001
            reason = f"CAMERA_OR_OCR_ERROR:{exc}"
            print(f"[ENTRY][ERROR] {reason}")
            self.db.add_event(uid, "IN", "", 0.0, "ENTRY_DENIED", reason)
            self.db.conn.commit()
            try:
                self.board.deny("ENTRY_CAMERA_OCR_ERROR")
            except GateBoardHttpError:
                pass
            return

        print(f"[ENTRY][LPR] {result.serial_line()} | raw='{result.raw_text}' | image={result.image_path}")
        accepted, message = accept_entry_result(result, self.cfg)
        if not accepted:
            self.db.add_event(
                uid=uid,
                direction="IN",
                plate=result.plate,
                confidence=result.confidence,
                status="ENTRY_DENIED",
                message=message,
                image_path=result.image_path,
                crop_path=result.crop_path,
            )
            self.db.conn.commit()
            try:
                self.board.deny(f"ENTRY_NO_PLATE_{message}")
            except GateBoardHttpError:
                pass
            return

        session = self.db.create_entry(
            uid=uid,
            plate=result.plate,
            confidence=result.confidence,
            image_path=result.image_path,
            crop_path=result.crop_path,
            vehicle_hint=result.vehicle_hint,
            status="ENTRY_OK",
            message=message,
        )
        print(f"[ENTRY][SAVED] UID={session.uid} plate={session.plate} time={session.entry_time}")
        try:
            ack = self.board.open_gate("IN", result.plate, result.confidence)
            print(f"[BOARD] {ack}")
        except GateBoardHttpError as exc:
            print(f"[BOARD][ERROR] open failed: {exc}")

    def _handle_exit(self, session: ParkingSession) -> None:
        print(f"\n[EXIT] UID={session.uid} already active with plate={session.plate}. Closing record...")
        try:
            self.board.busy("EXIT_PROCESS")
        except GateBoardHttpError:
            pass

        status = "EXIT_OK"
        message = "DELETED_FROM_LAPTOP"
        exit_plate = session.plate
        confidence = session.entry_confidence
        image_path = ""
        crop_path = ""

        if self.cfg.verify_plate_on_exit:
            try:
                result = self.capture_and_read_wifi(
                    tag=f"out_{session.uid}",
                    burst_count=self.cfg.exit_burst_count,
                    ocr_variant_limit=self.cfg.exit_ocr_variant_limit,
                )
                print(f"[EXIT][LPR] {result.serial_line()} | raw='{result.raw_text}'")
                image_path = result.image_path
                crop_path = result.crop_path
                if result.plate:
                    exit_plate = result.plate
                    confidence = result.confidence
                    ratio = plate_similarity(session.plate, result.plate)
                    message = f"MATCH_RATIO={ratio:.2f}; STORED={session.plate}; EXIT={result.plate}"
                    if ratio < self.cfg.plate_match_min_ratio:
                        status = "EXIT_PLATE_MISMATCH"
                        if self.cfg.strict_plate_match_on_exit:
                            self.db.add_event(
                                uid=session.uid,
                                direction="OUT",
                                plate=result.plate,
                                confidence=result.confidence,
                                status="EXIT_DENIED_MISMATCH",
                                message=message,
                                image_path=image_path,
                                crop_path=crop_path,
                                linked_entry_time=session.entry_time,
                            )
                            self.db.conn.commit()
                            self.board.deny("EXIT_PLATE_MISMATCH")
                            return
                    else:
                        status = "EXIT_OK_VERIFIED"
                else:
                    status = "EXIT_OK_NO_OCR"
                    message = f"OCR_FAIL_BUT_CARD_ACTIVE; STORED={session.plate}; RESULT={result.status}"
                    if self.cfg.exit_capture_required:
                        self.db.add_event(
                            uid=session.uid,
                            direction="OUT",
                            plate=session.plate,
                            confidence=0.0,
                            status="EXIT_DENIED_NO_OCR",
                            message=message,
                            image_path=image_path,
                            crop_path=crop_path,
                            linked_entry_time=session.entry_time,
                        )
                        self.db.conn.commit()
                        self.board.deny("EXIT_NO_OCR")
                        return
            except Exception as exc:  # noqa: BLE001
                status = "EXIT_OK_CAMERA_ERROR"
                message = f"CAMERA_OR_OCR_ERROR_BUT_CARD_ACTIVE:{exc}; STORED={session.plate}"
                if self.cfg.exit_capture_required:
                    self.db.add_event(
                        uid=session.uid,
                        direction="OUT",
                        plate=session.plate,
                        confidence=0.0,
                        status="EXIT_DENIED_CAMERA_ERROR",
                        message=message,
                        linked_entry_time=session.entry_time,
                    )
                    self.db.conn.commit()
                    self.board.deny("EXIT_CAMERA_OCR_ERROR")
                    return

        self.db.close_exit(
            session=session,
            exit_plate=exit_plate,
            confidence=confidence,
            status=status,
            message=message,
            image_path=image_path,
            crop_path=crop_path,
        )
        print(f"[EXIT][DELETED] UID={session.uid} stored_plate={session.plate} status={status}")
        try:
            ack = self.board.open_gate("OUT", session.plate, confidence)
            print(f"[BOARD] {ack}")
        except GateBoardHttpError as exc:
            print(f"[BOARD][ERROR] open failed: {exc}")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="WiFi one-camera RFID smart parking controller")
    parser.add_argument("--camera-url", default=None, help="ESP32-CAM base URL, e.g. http://192.168.1.60")
    parser.add_argument("--board-url", default=None, help="ESP8266 gate board base URL, e.g. http://192.168.1.61")
    parser.add_argument("--burst-count", type=int, default=None)
    parser.add_argument("--model", default=None, help="Path to YOLO .pt license plate detector")
    parser.add_argument("--gpu", action="store_true")
    parser.add_argument("--no-exit-ocr", action="store_true")
    parser.add_argument("--strict-exit-match", action="store_true")
    parser.add_argument("--reset-db", action="store_true")
    parser.add_argument("--show-active", action="store_true")
    return parser.parse_args(argv)


def apply_args(cfg: AppConfig, args: argparse.Namespace) -> AppConfig:
    if args.burst_count:
        cfg.burst_count = args.burst_count
    if args.model:
        cfg.model_path = resolve_path(args.model)
    if args.gpu:
        cfg.use_gpu = True
        cfg.yolo_device = "0"
    if args.no_exit_ocr:
        cfg.verify_plate_on_exit = False
    if args.strict_exit_match:
        cfg.strict_plate_match_on_exit = True
    return cfg


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    cfg = apply_args(AppConfig.from_env(), args)

    if args.camera_url:
        import os
        os.environ["CAMERA_BASE_URL"] = args.camera_url
    if args.board_url:
        import os
        os.environ["BOARD_BASE_URL"] = args.board_url

    db = ParkingDatabase(cfg.database_path)
    if args.reset_db:
        db.reset()
        print(f"[DATABASE] reset: {cfg.database_path}")
    if args.show_active:
        print_json({"active": db.list_active(), "events": db.list_events(20)})
        db.close()
        return 0
    db.close()

    controller = WiFiParkingController(cfg)
    return controller.run()


if __name__ == "__main__":
    raise SystemExit(main())
