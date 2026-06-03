from __future__ import annotations

import os


def apply_runtime_env() -> None:
    """Set safe defaults before importing native ML libraries.

    This is intentionally tiny and import-safe. It is called from batch entry
    points, package import, and OCR subprocess worker.
    """
    # Torch/Ultralytics and Paddle can load competing OpenMP runtimes on Windows.
    os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    os.environ.setdefault("MKL_NUM_THREADS", "1")
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

    # Avoid slow model-source probing once PaddleOCR weights are cached.
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")

    # Extra safety for Paddle CPU inference. The real fix in this package is
    # pinning PaddlePaddle to 3.2.2, but these flags also prevent accidental
    # oneDNN/MKLDNN and PIR paths from being selected where Paddle honors them.
    os.environ.setdefault("FLAGS_use_mkldnn", "0")
    os.environ.setdefault("FLAGS_enable_pir_api", "0")
