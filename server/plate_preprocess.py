from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .utils import ensure_dir, timestamp


@dataclass(slots=True)
class PreprocessOutput:
    original: Path
    variants: list[Path]


def _resize_for_ocr(img: np.ndarray, min_width: int = 360) -> np.ndarray:
    h, w = img.shape[:2]
    if w >= min_width:
        return img
    scale = min_width / max(1, w)
    return cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)


def _sharpen(img: np.ndarray) -> np.ndarray:
    kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]])
    return cv2.filter2D(img, -1, kernel)


def make_ocr_variants(crop_path: str | Path, output_dir: str | Path) -> PreprocessOutput:
    p = Path(crop_path)
    img = cv2.imread(str(p))
    if img is None:
        raise ValueError(f"Cannot read crop: {p}")
    out_dir = ensure_dir(output_dir)
    stem = f"{p.stem}_{timestamp()}"
    variants: list[Path] = []

    base = _resize_for_ocr(img)
    base_path = out_dir / f"{stem}_00_original.jpg"
    cv2.imwrite(str(base_path), base)
    variants.append(base_path)

    gray = cv2.cvtColor(base, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8)).apply(gray)
    clahe_bgr = cv2.cvtColor(clahe, cv2.COLOR_GRAY2BGR)
    clahe_path = out_dir / f"{stem}_01_clahe.jpg"
    cv2.imwrite(str(clahe_path), clahe_bgr)
    variants.append(clahe_path)

    sharp = _sharpen(clahe_bgr)
    sharp_path = out_dir / f"{stem}_02_sharpen.jpg"
    cv2.imwrite(str(sharp_path), sharp)
    variants.append(sharp_path)

    blur = cv2.GaussianBlur(clahe, (3, 3), 0)
    thresh = cv2.adaptiveThreshold(
        blur,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        31,
        5,
    )
    thresh_bgr = cv2.cvtColor(thresh, cv2.COLOR_GRAY2BGR)
    thresh_path = out_dir / f"{stem}_03_threshold.jpg"
    cv2.imwrite(str(thresh_path), thresh_bgr)
    variants.append(thresh_path)

    inv = cv2.bitwise_not(thresh)
    inv_bgr = cv2.cvtColor(inv, cv2.COLOR_GRAY2BGR)
    inv_path = out_dir / f"{stem}_04_threshold_inv.jpg"
    cv2.imwrite(str(inv_path), inv_bgr)
    variants.append(inv_path)

    return PreprocessOutput(original=p, variants=variants)
