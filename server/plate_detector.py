from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np

from .utils import ensure_dir, timestamp


@dataclass(slots=True)
class PlateDetection:
    bbox_xyxy: tuple[int, int, int, int]
    confidence: float
    class_id: int = -1
    class_name: str = "plate"
    source: str = "yolo"

    @property
    def width(self) -> int:
        x1, _, x2, _ = self.bbox_xyxy
        return max(0, x2 - x1)

    @property
    def height(self) -> int:
        _, y1, _, y2 = self.bbox_xyxy
        return max(0, y2 - y1)

    @property
    def area(self) -> int:
        return self.width * self.height


class PlateDetector:
    def __init__(
        self,
        model_path: str | Path,
        conf: float = 0.25,
        imgsz: int = 640,
        device: str = "cpu",
        use_contour_fallback: bool = True,
    ) -> None:
        self.model_path = Path(model_path)
        self.conf = conf
        self.imgsz = imgsz
        self.device = device
        self.use_contour_fallback = use_contour_fallback
        self.model = None
        self.names: dict[int, str] = {}
        self._load_model()

    @property
    def available(self) -> bool:
        return self.model is not None

    def _load_model(self) -> None:
        if not self.model_path.exists():
            print(f"[WARN] YOLO model not found: {self.model_path}. Contour fallback will be used.")
            return
        try:
            from ultralytics import YOLO

            self.model = YOLO(str(self.model_path))
            raw_names = getattr(self.model, "names", {}) or {}
            self.names = {int(k): str(v) for k, v in raw_names.items()} if isinstance(raw_names, dict) else {}
        except Exception as exc:
            self.model = None
            print(f"[WARN] Cannot load YOLO model: {exc}. Contour fallback will be used.")

    def detect(self, image_path: str | Path) -> list[PlateDetection]:
        p = Path(image_path)
        detections: list[PlateDetection] = []
        if self.model is not None:
            try:
                results = self.model.predict(
                    source=str(p),
                    conf=self.conf,
                    imgsz=self.imgsz,
                    device=self.device,
                    verbose=False,
                )
                detections.extend(self._parse_yolo_results(results))
            except Exception as exc:
                print(f"[WARN] YOLO detection failed for {p.name}: {exc}")
        if not detections and self.use_contour_fallback:
            fallback = self._detect_by_contour(p)
            if fallback:
                detections.append(fallback)
        detections.sort(key=lambda d: (d.confidence, d.area), reverse=True)
        return detections

    def _parse_yolo_results(self, results: Iterable[object]) -> list[PlateDetection]:
        detections: list[PlateDetection] = []
        for result in results:
            boxes = getattr(result, "boxes", None)
            if boxes is None:
                continue
            for box in boxes:
                xyxy = getattr(box, "xyxy", None)
                conf = getattr(box, "conf", None)
                cls = getattr(box, "cls", None)
                if xyxy is None or conf is None:
                    continue
                arr = xyxy.detach().cpu().numpy()[0]
                x1, y1, x2, y2 = [int(round(float(v))) for v in arr]
                c = float(conf.detach().cpu().numpy()[0])
                class_id = int(cls.detach().cpu().numpy()[0]) if cls is not None else -1
                detections.append(
                    PlateDetection(
                        bbox_xyxy=(x1, y1, x2, y2),
                        confidence=c,
                        class_id=class_id,
                        class_name=self.names.get(class_id, "plate"),
                        source="yolo",
                    )
                )
        return detections

    def _detect_by_contour(self, image_path: Path) -> PlateDetection | None:
        img = cv2.imread(str(image_path))
        if img is None:
            return None
        h, w = img.shape[:2]
        scale = 1.0
        max_side = max(w, h)
        work = img
        if max_side > 1280:
            scale = 1280.0 / max_side
            work = cv2.resize(img, (int(w * scale), int(h * scale)))
        wh, ww = work.shape[:2]
        gray = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)
        gray = cv2.bilateralFilter(gray, 9, 75, 75)
        img_area = float(ww * wh)
        candidates: list[tuple[float, tuple[int, int, int, int]]] = []

        def add_candidates_from_mask(mask: np.ndarray, source_weight: float) -> None:
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for contour in contours:
                x, y, bw, bh = cv2.boundingRect(contour)
                if bw <= 0 or bh <= 0:
                    continue
                if x <= 3 or y <= 3 or x + bw >= ww - 3 or y + bh >= wh - 3:
                    continue
                area = bw * bh
                ratio = bw / float(bh)
                area_ratio = area / img_area
                ratio_ok = 0.55 <= ratio <= 6.8
                area_ok = 0.0012 <= area_ratio <= 0.20
                if not ratio_ok or not area_ok:
                    continue
                roi = gray[y:y + bh, x:x + bw]
                if roi.size == 0:
                    continue
                mean_brightness = float(np.mean(roi)) / 255.0
                if mean_brightness < 0.25:
                    continue
                edges = cv2.Canny(roi, 60, 180)
                edge_density = float(np.count_nonzero(edges)) / float(max(1, roi.size))
                contour_area = cv2.contourArea(contour)
                rectangularity = contour_area / float(area)
                if rectangularity < 0.25:
                    continue
                center_x = x + bw / 2
                center_y = y + bh / 2
                center_bonus = 1.0 - min(1.0, abs(center_x - ww / 2) / (ww / 2)) * 0.18
                lower_half_bonus = 0.18 if center_y > wh * 0.30 else 0.0
                two_line_bonus = 0.25 if 0.55 <= ratio <= 1.45 else 0.0
                wide_bonus = 0.18 if 1.8 <= ratio <= 5.8 else 0.0
                score = (
                    source_weight
                    + 2.2 * area_ratio
                    + 0.9 * rectangularity
                    + 0.8 * mean_brightness
                    + 1.6 * min(edge_density * 10.0, 1.0)
                    + center_bonus
                    + lower_half_bonus
                    + two_line_bonus
                    + wide_bonus
                )
                candidates.append((score, (x, y, x + bw, y + bh)))

        # 1) White-plate candidate mask. Works well for Vietnamese plates in demo lighting.
        clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8)).apply(gray)
        _, white_mask = cv2.threshold(clahe, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
        white_mask = cv2.morphologyEx(
            white_mask,
            cv2.MORPH_CLOSE,
            cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)),
            iterations=2,
        )
        add_candidates_from_mask(white_mask, source_weight=0.20)

        # 2) Blackhat/Sobel candidate mask for dark text on bright plate.
        blackhat_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (17, 5))
        blackhat = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, blackhat_kernel)
        grad = cv2.Sobel(blackhat, ddepth=cv2.CV_32F, dx=1, dy=0, ksize=-1)
        grad = np.absolute(grad)
        min_val, max_val = float(np.min(grad)), float(np.max(grad))
        if max_val - min_val > 0:
            grad = (255 * ((grad - min_val) / (max_val - min_val))).astype("uint8")
        else:
            grad = np.zeros_like(gray)
        grad = cv2.GaussianBlur(grad, (5, 5), 0)
        _, text_mask = cv2.threshold(grad, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
        text_mask = cv2.morphologyEx(
            text_mask,
            cv2.MORPH_CLOSE,
            cv2.getStructuringElement(cv2.MORPH_RECT, (15, 5)),
            iterations=2,
        )
        text_mask = cv2.dilate(text_mask, None, iterations=1)
        add_candidates_from_mask(text_mask, source_weight=0.05)

        if not candidates:
            return None
        candidates.sort(key=lambda item: item[0], reverse=True)
        x1, y1, x2, y2 = candidates[0][1]
        inv = 1.0 / scale
        bbox = (
            max(0, int(x1 * inv)),
            max(0, int(y1 * inv)),
            min(w, int(x2 * inv)),
            min(h, int(y2 * inv)),
        )
        return PlateDetection(bbox_xyxy=bbox, confidence=0.35, class_name="plate_contour", source="contour")

    def crop_detection(
        self,
        image_path: str | Path,
        detection: PlateDetection,
        output_dir: str | Path,
        padding_ratio: float = 0.08,
    ) -> Path:
        img = cv2.imread(str(image_path))
        if img is None:
            raise ValueError(f"Cannot read image: {image_path}")
        h, w = img.shape[:2]
        x1, y1, x2, y2 = detection.bbox_xyxy
        bw, bh = max(1, x2 - x1), max(1, y2 - y1)
        px, py = int(bw * padding_ratio), int(bh * padding_ratio)
        x1 = max(0, x1 - px)
        y1 = max(0, y1 - py)
        x2 = min(w, x2 + px)
        y2 = min(h, y2 + py)
        crop = img[y1:y2, x1:x2]
        out_dir = ensure_dir(output_dir)
        stem = Path(image_path).stem
        out_path = out_dir / f"{stem}_plate_{detection.source}_{timestamp()}.jpg"
        cv2.imwrite(str(out_path), crop)
        return out_path
