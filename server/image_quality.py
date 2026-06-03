from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass(slots=True)
class QualityScore:
    path: Path
    sharpness: float
    brightness: float
    contrast: float
    exposure_score: float
    normalized_sharpness: float
    quality_score: float


def read_image(path: str | Path) -> np.ndarray:
    img = cv2.imread(str(path))
    if img is None:
        raise ValueError(f"Cannot read image: {path}")
    return img


def exposure_score(brightness: float) -> float:
    # Score is best around middle brightness, low near black/white.
    score = 1.0 - abs(float(brightness) - 127.5) / 127.5
    return max(0.0, min(1.0, score))


def score_image(path: str | Path) -> QualityScore:
    p = Path(path)
    img = read_image(p)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(np.mean(gray))
    contrast = float(np.std(gray))
    exp_score = exposure_score(brightness)
    # 150+ is usually acceptable for a still license-plate crop/frame from ESP32-CAM.
    norm_sharp = max(0.0, min(1.0, sharpness / 450.0))
    norm_contrast = max(0.0, min(1.0, contrast / 80.0))
    quality = 0.60 * norm_sharp + 0.25 * exp_score + 0.15 * norm_contrast
    return QualityScore(
        path=p,
        sharpness=sharpness,
        brightness=brightness,
        contrast=contrast,
        exposure_score=exp_score,
        normalized_sharpness=norm_sharp,
        quality_score=quality,
    )
