from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from .config import AppConfig
from .image_quality import QualityScore, score_image
from .paddle_ocr_engine import OCRCandidate, PaddleOCREngine
from .subprocess_ocr_engine import SubprocessPaddleOCREngine
from .persistent_ocr_engine import PersistentPaddleOCREngine
from .plate_detector import PlateDetection, PlateDetector
from .plate_preprocess import make_ocr_variants
from .result_types import PlateResult
from .utils import ensure_dir, timestamp


@dataclass(slots=True)
class ImageCandidate:
    path: Path
    quality: QualityScore
    detection: PlateDetection | None
    final_score: float


class LPRPipeline:
    def __init__(self, cfg: AppConfig) -> None:
        self.cfg = cfg
        for directory in [cfg.capture_raw_dir, cfg.capture_best_dir, cfg.crop_dir, cfg.debug_dir]:
            ensure_dir(directory)
        self.detector = PlateDetector(
            cfg.model_path,
            conf=cfg.yolo_conf,
            imgsz=cfg.yolo_imgsz,
            device=cfg.yolo_device,
            use_contour_fallback=cfg.use_contour_fallback,
        )
        print(
            f"[YOLO] model={cfg.model_path} | loaded={self.detector.available} | "
            f"fallback={cfg.use_contour_fallback} | conf={cfg.yolo_conf}"
        )
        if cfg.ocr_subprocess:
            print("[OCR] using PaddleOCR subprocess isolation to avoid Windows OpenMP DLL conflicts.")
            print("[OCR] First run may download model weights if not cached.")
            if getattr(cfg, "ocr_persistent_worker", True):
                self.ocr = PersistentPaddleOCREngine(lang=cfg.ocr_lang, use_gpu=cfg.use_gpu)
                print("[OCR] Persistent PaddleOCR worker ready. Subsequent OCR calls are faster.")
            else:
                self.ocr = SubprocessPaddleOCREngine(lang=cfg.ocr_lang, use_gpu=cfg.use_gpu)
                print("[OCR] PaddleOCR subprocess mode ready.")
        else:
            print("[OCR] initializing PaddleOCR in-process. First run may download model weights if not cached.")
            self.ocr = PaddleOCREngine(lang=cfg.ocr_lang, use_gpu=cfg.use_gpu)
            print("[OCR] PaddleOCR ready.")

    def process_images(self, paths: list[str | Path], tag: str = "vehicle", ocr_variant_limit: int | None = None) -> PlateResult:
        image_paths = [Path(p) for p in paths]
        if not image_paths:
            return PlateResult("NO_IMAGE", "", "", 0.0, "unknown", "", "", "none")

        candidates = self._rank_images(image_paths)
        print("\n[FRAME SCORES]")
        for index, c in enumerate(candidates, 1):
            det = c.detection
            det_info = f"{det.source}:{det.confidence:.2f}" if det else "none"
            print(
                f"{index:02d}. {c.path.name} | final={c.final_score:.3f} | "
                f"sharp={c.quality.sharpness:.1f} | bright={c.quality.brightness:.1f} | plate={det_info}"
            )

        best = candidates[0]
        best_dir = ensure_dir(self.cfg.capture_best_dir)
        safe_tag = "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in tag)
        best_copy = best_dir / f"best_{safe_tag}_{timestamp()}_{best.path.name}"
        shutil.copy2(best.path, best_copy)

        detection = best.detection
        if detection is None:
            return PlateResult("NO_PLATE", "", "", 0.0, "unknown", str(best_copy), "", "none")

        crop_path = self.detector.crop_detection(best.path, detection, self.cfg.crop_dir)
        variants = make_ocr_variants(crop_path, self.cfg.debug_dir)
        limit = self.cfg.ocr_variant_limit if ocr_variant_limit is None else ocr_variant_limit
        ocr_paths = variants.variants[: max(1, limit)]
        if len(variants.variants) > len(ocr_paths):
            print(f"[OCR] fast mode: using {len(ocr_paths)}/{len(variants.variants)} variant(s)")
        ocr = self.ocr.read_best(ocr_paths)
        return self._build_result(best_copy, crop_path, detection, ocr)

    def _rank_images(self, paths: list[Path]) -> list[ImageCandidate]:
        candidates: list[ImageCandidate] = []
        for path in paths:
            quality = score_image(path)
            detections = self.detector.detect(path)
            best_detection = detections[0] if detections else None
            plate_score = best_detection.confidence if best_detection else 0.0
            final_score = 0.45 * plate_score + 0.35 * quality.quality_score + 0.20 * quality.normalized_sharpness
            candidates.append(ImageCandidate(path, quality, best_detection, final_score))
        candidates.sort(key=lambda c: c.final_score, reverse=True)
        return candidates

    @staticmethod
    def _build_result(image_path: Path, crop_path: Path, detection: PlateDetection, ocr: OCRCandidate) -> PlateResult:
        normalized = ocr.normalized
        confidence = max(0.0, min(0.99, 0.55 * ocr.confidence + 0.25 * normalized.score + 0.20 * detection.confidence))
        if not normalized.plate:
            status = "NO_TEXT"
        elif confidence >= 0.65 and normalized.plausible:
            status = "OK"
        elif normalized.plate:
            status = "WARN"
        else:
            status = "OCR_LOW_CONF"
        return PlateResult(
            status=status,
            plate=normalized.plate,
            raw_text=ocr.raw_text,
            confidence=confidence,
            vehicle_hint=normalized.vehicle_hint,
            image_path=str(image_path),
            crop_path=str(crop_path),
            detector_source=detection.source,
        )
