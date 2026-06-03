from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .env_safety import apply_runtime_env
from .plate_normalizer import NormalizedPlate, normalize_plate

apply_runtime_env()


@dataclass(slots=True)
class OCRCandidate:
    image_path: Path
    raw_text: str
    confidence: float
    normalized: NormalizedPlate

    @property
    def final_score(self) -> float:
        return 0.70 * self.confidence + 0.30 * self.normalized.score


class PaddleOCREngine:
    def __init__(self, lang: str = "en", use_gpu: bool = False) -> None:
        self.lang = lang
        self.use_gpu = use_gpu
        self.ocr = self._create_engine()

    def _create_engine(self) -> Any:
        try:
            from paddleocr import PaddleOCR
        except Exception as exc:
            raise RuntimeError(
                "PaddleOCR is not installed. Run: pip install -r requirements.txt"
            ) from exc

        # We only OCR cropped license plates, so keep PaddleOCR as small/safe as
        # possible. New PaddleOCR 3.x options are tried first, then 2.x options.
        attempts = [
            # PaddleOCR 3.x safe CPU path. Disable document orientation/unwarp and
            # MKLDNN/oneDNN where supported; this avoids the 3.3.x PIR/oneDNN crash.
            dict(
                lang=self.lang,
                device="gpu" if self.use_gpu else "cpu",
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
                enable_mkldnn=False,
                cpu_threads=1,
            ),
            dict(
                lang=self.lang,
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
            ),
            # PaddleOCR 2.x compatible arguments.
            dict(use_angle_cls=False, lang=self.lang, use_gpu=self.use_gpu, show_log=False, enable_mkldnn=False),
            dict(use_angle_cls=True, lang=self.lang, use_gpu=self.use_gpu, show_log=False, enable_mkldnn=False),
            dict(use_angle_cls=False, lang=self.lang, show_log=False),
            dict(use_angle_cls=True, lang=self.lang, show_log=False),
            dict(lang=self.lang, use_gpu=self.use_gpu),
            dict(lang=self.lang),
        ]
        last_exc: Exception | None = None
        for kwargs in attempts:
            try:
                return PaddleOCR(**kwargs)
            except Exception as exc:
                last_exc = exc
        raise RuntimeError(f"Cannot initialize PaddleOCR: {last_exc}")

    def read_image(self, image_path: str | Path) -> OCRCandidate:
        p = Path(image_path)
        result = self._run_ocr(p)
        lines = self._extract_lines(result)
        if not lines:
            return OCRCandidate(p, "", 0.0, normalize_plate(""))
        lines.sort(key=lambda item: (item[0], item[1]))
        raw_text = "".join(text for _, _, text, _ in lines)
        conf_values = [conf for _, _, _, conf in lines if conf is not None]
        avg_conf = sum(conf_values) / len(conf_values) if conf_values else 0.0
        normalized = normalize_plate(raw_text)
        return OCRCandidate(p, raw_text, float(avg_conf), normalized)

    def read_best(self, image_paths: list[str | Path]) -> OCRCandidate:
        candidates = [self.read_image(p) for p in image_paths]
        candidates.sort(key=lambda c: c.final_score, reverse=True)
        return candidates[0] if candidates else OCRCandidate(Path(""), "", 0.0, normalize_plate(""))

    def _run_ocr(self, image_path: Path) -> Any:
        # PaddleOCR 2.x and some 3.x compatibility wrappers expose .ocr(). Since
        # the input is already a license-plate crop, try recognition-only first
        # (det=False) to bypass text detection, the part that triggers many
        # Windows CPU oneDNN/PIR crashes.
        if hasattr(self.ocr, "ocr"):
            attempts = [
                dict(det=False, cls=False),
                dict(det=False),
                dict(cls=False),
                dict(cls=True),
                {},
            ]
            last_exc: Exception | None = None
            for kwargs in attempts:
                try:
                    return self.ocr.ocr(str(image_path), **kwargs)
                except TypeError as exc:
                    last_exc = exc
                    continue
                except NotImplementedError:
                    # Do not hide Paddle runtime bugs; the caller will show the
                    # subprocess tail and the batch script will repair versions.
                    raise
                except Exception as exc:
                    # Some OCR versions fail on recognition-only but succeed on
                    # normal OCR. Keep trying other modes.
                    last_exc = exc
                    continue
            if last_exc:
                raise last_exc

        # PaddleOCR 3.x pipeline object.
        if hasattr(self.ocr, "predict"):
            try:
                return self.ocr.predict(input=str(image_path))
            except TypeError:
                return self.ocr.predict(str(image_path))
        raise RuntimeError("Unknown PaddleOCR object. Expected .ocr() or .predict().")

    def _extract_lines(self, result: Any) -> list[tuple[float, float, str, float]]:
        lines: list[tuple[float, float, str, float]] = []

        def add_line(box: Any, text: Any, conf: Any) -> None:
            if not isinstance(text, str) or not text.strip():
                return
            try:
                confidence = float(conf)
            except Exception:
                confidence = 0.0
            cx, cy = self._box_center(box)
            lines.append((cy, cx, text.strip(), confidence))

        def walk(node: Any) -> None:
            if node is None:
                return

            # PaddleOCR 3.x result objects often expose json/dict-like outputs.
            if hasattr(node, "json"):
                try:
                    maybe_json = node.json
                    if callable(maybe_json):
                        maybe_json = maybe_json()
                    walk(maybe_json)
                    return
                except Exception:
                    pass
            if hasattr(node, "res"):
                try:
                    walk(node.res)
                    return
                except Exception:
                    pass

            if isinstance(node, dict):
                # PaddleOCR 3.x commonly contains rec_texts/rec_scores/dt_polys.
                texts = node.get("rec_texts") or node.get("texts") or node.get("text")
                scores = node.get("rec_scores") or node.get("scores") or node.get("score")
                boxes = node.get("dt_polys") or node.get("rec_polys") or node.get("boxes")
                if isinstance(texts, list):
                    for i, text in enumerate(texts):
                        conf = scores[i] if isinstance(scores, list) and i < len(scores) else 0.0
                        box = boxes[i] if isinstance(boxes, list) and i < len(boxes) else None
                        add_line(box, text, conf)
                    return
                if isinstance(texts, str):
                    add_line(None, texts, scores if isinstance(scores, (int, float)) else 0.0)
                    return
                for value in node.values():
                    walk(value)
                return

            # PaddleOCR 2.x item: [box, (text, confidence)]
            if isinstance(node, (list, tuple)):
                if len(node) == 2 and isinstance(node[1], tuple) and len(node[1]) >= 2:
                    box = node[0]
                    text, conf = node[1][0], node[1][1]
                    add_line(box, text, conf)
                    return
                # PaddleOCR recognition-only item: (text, confidence)
                if len(node) == 2 and isinstance(node[0], str):
                    add_line(None, node[0], node[1])
                    return
                for item in node:
                    walk(item)

        walk(result)
        # De-duplicate repeated recursive extraction.
        unique: list[tuple[float, float, str, float]] = []
        seen: set[tuple[str, int]] = set()
        for cy, cx, text, conf in lines:
            key = (text, int(conf * 1000))
            if key not in seen:
                seen.add(key)
                unique.append((cy, cx, text, conf))
        return unique

    @staticmethod
    def _box_center(box: Any) -> tuple[float, float]:
        if box is None:
            return 0.0, 0.0
        try:
            pts = list(box)
            xs = [float(p[0]) for p in pts if len(p) >= 2]
            ys = [float(p[1]) for p in pts if len(p) >= 2]
            if xs and ys:
                return sum(xs) / len(xs), sum(ys) / len(ys)
        except Exception:
            pass
        return 0.0, 0.0
