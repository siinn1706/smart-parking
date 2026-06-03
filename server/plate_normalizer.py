from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(slots=True)
class NormalizedPlate:
    raw_text: str
    cleaned_text: str
    plate: str
    plausible: bool
    vehicle_hint: str
    score: float


_TO_DIGIT = {
    "O": "0",
    "Q": "0",
    "D": "0",
    "I": "1",
    "L": "1",
    "T": "1",
    "Z": "2",
    "S": "5",
    "G": "6",
    "B": "8",
}
_TO_LETTER = {
    "0": "O",
    "1": "I",
    "2": "Z",
    "5": "S",
    "6": "G",
    "8": "B",
}


def _as_digit(ch: str) -> str:
    return ch if ch.isdigit() else _TO_DIGIT.get(ch, ch)


def _as_letter(ch: str) -> str:
    return ch if ch.isalpha() else _TO_LETTER.get(ch, ch)


def clean_text(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def normalize_plate(raw_text: str) -> NormalizedPlate:
    cleaned = clean_text(raw_text)
    if len(cleaned) < 6:
        return NormalizedPlate(raw_text, cleaned, cleaned, False, "unknown", 0.0)

    chars = list(cleaned)
    # Vietnamese plate usually starts with two province digits.
    for i in range(min(2, len(chars))):
        chars[i] = _as_digit(chars[i])

    if len(chars) >= 3:
        chars[2] = _as_letter(chars[2])

    # Common motorbike pattern: 30B1xxxxx, 59G1xxxxx.
    # If char 3 is a digit-like series suffix, keep it as digit. Otherwise keep it as letter if it looks like letter.
    if len(chars) >= 4:
        if chars[3].isdigit() or chars[3] in _TO_DIGIT:
            chars[3] = _as_digit(chars[3])
        elif len(chars) >= 9:
            chars[3] = _as_letter(chars[3])

    # The tail is numeric for normal demo plates.
    tail_start = 4 if len(chars) >= 8 and chars[3].isdigit() else 3
    for i in range(tail_start, len(chars)):
        chars[i] = _as_digit(chars[i])

    plate = "".join(chars)
    patterns = [
        (r"^\d{2}[A-Z]\d{4,6}$", "car_or_motorbike"),
        (r"^\d{2}[A-Z]\d\d{4,5}$", "motorbike"),
        (r"^\d{2}[A-Z]{2}\d{4,6}$", "special_car"),
    ]
    plausible = False
    vehicle_hint = "unknown"
    for pattern, hint in patterns:
        if re.match(pattern, plate):
            plausible = True
            vehicle_hint = hint
            break

    length_score = 1.0 if 7 <= len(plate) <= 9 else max(0.0, 1.0 - abs(len(plate) - 8) * 0.25)
    pattern_score = 1.0 if plausible else 0.35
    score = max(0.0, min(1.0, 0.65 * pattern_score + 0.35 * length_score))
    return NormalizedPlate(raw_text, cleaned, plate, plausible, vehicle_hint, score)


def format_plate_for_display(plate: str) -> str:
    p = clean_text(plate)
    if len(p) >= 7 and p[:2].isdigit():
        if len(p) >= 8 and p[3].isdigit():
            return f"{p[:3]}-{p[3:]}"
        return f"{p[:3]}-{p[3:]}"
    return p
