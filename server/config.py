from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .utils import get_env, resolve_path


def _bool_env(name: str, default: bool) -> bool:
    value = get_env(name, str(default))
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


@dataclass(slots=True)
class AppConfig:
    # HTTP camera timeout in seconds.
    camera_timeout: float = 15.0

    # Capture / OCR.
    burst_count: int = 3
    entry_burst_count: int = 3
    exit_burst_count: int = 2
    burst_delay: float = 0.04
    model_path: Path = resolve_path("models/license_plate_detector.pt")
    capture_raw_dir: Path = resolve_path("captures/raw")
    capture_best_dir: Path = resolve_path("captures/best")
    crop_dir: Path = resolve_path("captures/crops")
    debug_dir: Path = resolve_path("captures/debug")
    yolo_conf: float = 0.25
    yolo_imgsz: int = 384
    yolo_device: str = "cpu"
    use_contour_fallback: bool = True
    ocr_lang: str = "en"
    use_gpu: bool = False
    ocr_subprocess: bool = True
    ocr_persistent_worker: bool = True
    ocr_variant_limit: int = 1
    entry_ocr_variant_limit: int = 1
    exit_ocr_variant_limit: int = 1
    min_entry_confidence: float = 0.50
    accept_warn_entry: bool = True

    # Parking behavior.
    database_path: Path = resolve_path("data/parking.db")
    verify_plate_on_exit: bool = True
    strict_plate_match_on_exit: bool = True
    exit_capture_required: bool = True
    duplicate_card_window_sec: float = 4.0
    plate_match_min_ratio: float = 0.70

    # Servo/board protocol.
    board_command_timeout: float = 5.0

    @classmethod
    def from_env(cls) -> "AppConfig":
        cfg = cls()
        cfg.camera_timeout = float(get_env("CAMERA_TIMEOUT", str(cfg.camera_timeout)) or cfg.camera_timeout)
        cfg.burst_count = int(get_env("BURST_COUNT", str(cfg.burst_count)) or cfg.burst_count)
        cfg.entry_burst_count = int(get_env("ENTRY_BURST_COUNT", str(cfg.burst_count)) or cfg.burst_count)
        cfg.exit_burst_count = int(get_env("EXIT_BURST_COUNT", str(cfg.exit_burst_count)) or cfg.exit_burst_count)
        cfg.burst_delay = float(get_env("BURST_DELAY", str(cfg.burst_delay)) or cfg.burst_delay)
        cfg.model_path = resolve_path(get_env("MODEL_PATH", str(cfg.model_path)) or cfg.model_path)
        cfg.yolo_conf = float(get_env("YOLO_CONF", str(cfg.yolo_conf)) or cfg.yolo_conf)
        cfg.yolo_imgsz = int(get_env("YOLO_IMGSZ", str(cfg.yolo_imgsz)) or cfg.yolo_imgsz)
        cfg.yolo_device = str(get_env("YOLO_DEVICE", cfg.yolo_device) or cfg.yolo_device)
        cfg.use_contour_fallback = _bool_env("USE_CONTOUR_FALLBACK", cfg.use_contour_fallback)
        cfg.ocr_lang = str(get_env("OCR_LANG", cfg.ocr_lang) or cfg.ocr_lang)
        cfg.use_gpu = _bool_env("USE_GPU", cfg.use_gpu)
        cfg.ocr_subprocess = _bool_env("OCR_SUBPROCESS", cfg.ocr_subprocess)
        cfg.ocr_persistent_worker = _bool_env("OCR_PERSISTENT_WORKER", cfg.ocr_persistent_worker)
        cfg.ocr_variant_limit = int(get_env("OCR_VARIANT_LIMIT", str(cfg.ocr_variant_limit)) or cfg.ocr_variant_limit)
        cfg.entry_ocr_variant_limit = int(get_env("ENTRY_OCR_VARIANT_LIMIT", str(cfg.ocr_variant_limit)) or cfg.ocr_variant_limit)
        cfg.exit_ocr_variant_limit = int(get_env("EXIT_OCR_VARIANT_LIMIT", str(cfg.ocr_variant_limit)) or cfg.ocr_variant_limit)
        if cfg.ocr_variant_limit < 1:
            cfg.ocr_variant_limit = 1
        if cfg.entry_ocr_variant_limit < 1:
            cfg.entry_ocr_variant_limit = 1
        if cfg.exit_ocr_variant_limit < 1:
            cfg.exit_ocr_variant_limit = 1
        cfg.min_entry_confidence = float(get_env("MIN_ENTRY_CONFIDENCE", str(cfg.min_entry_confidence)) or cfg.min_entry_confidence)
        cfg.accept_warn_entry = _bool_env("ACCEPT_WARN_ENTRY", cfg.accept_warn_entry)
        cfg.database_path = resolve_path(get_env("DATABASE_PATH", str(cfg.database_path)) or cfg.database_path)
        cfg.verify_plate_on_exit = _bool_env("VERIFY_PLATE_ON_EXIT", cfg.verify_plate_on_exit)
        cfg.strict_plate_match_on_exit = _bool_env("STRICT_PLATE_MATCH_ON_EXIT", cfg.strict_plate_match_on_exit)
        cfg.exit_capture_required = _bool_env("EXIT_CAPTURE_REQUIRED", cfg.exit_capture_required)
        cfg.duplicate_card_window_sec = float(get_env("DUPLICATE_CARD_WINDOW_SEC", str(cfg.duplicate_card_window_sec)) or cfg.duplicate_card_window_sec)
        cfg.plate_match_min_ratio = float(get_env("PLATE_MATCH_MIN_RATIO", str(cfg.plate_match_min_ratio)) or cfg.plate_match_min_ratio)
        cfg.board_command_timeout = float(get_env("BOARD_COMMAND_TIMEOUT", str(cfg.board_command_timeout)) or cfg.board_command_timeout)
        return cfg
