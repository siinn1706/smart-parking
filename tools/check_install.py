from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

# Allow running as: python tools\check_install.py
# Allow running this tool from any working directory, including directly from tools/.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.python_compat_check import main as compat_main

REQUIRED = [
    ("cv2", "opencv-python"),
    ("numpy", "numpy"),
    ("serial", "pyserial"),
    ("ultralytics", "ultralytics"),
    ("paddle", "paddlepaddle"),
    ("paddleocr", "paddleocr"),
]


def _safe_env() -> dict[str, str]:
    env = os.environ.copy()
    env.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
    env.setdefault("OMP_NUM_THREADS", "1")
    env.setdefault("MKL_NUM_THREADS", "1")
    env.setdefault("OPENBLAS_NUM_THREADS", "1")
    env.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
    env.setdefault("FLAGS_use_mkldnn", "0")
    env.setdefault("FLAGS_enable_pir_api", "0")
    return env


def check_module(module: str) -> tuple[bool, str]:
    # Check every native module in a fresh process. Importing torch/ultralytics
    # and paddle in the same process can trigger duplicate OpenMP runtime errors
    # on Windows, even when both packages are correctly installed.
    code = (
        "import importlib; "
        f"m=importlib.import_module({module!r}); "
        "print(getattr(m, '__version__', 'unknown'))"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=_safe_env(),
        check=False,
        timeout=120,
    )
    return proc.returncode == 0, (proc.stdout or "").strip()


def main() -> int:
    print("[CHECK] Python compatibility")
    if compat_main() != 0:
        return 1

    missing: list[str] = []
    versions: dict[str, str] = {}
    print("\n[CHECK] Python packages, isolated imports")
    for module, package in REQUIRED:
        ok, out = check_module(module)
        version = out.splitlines()[-1] if out else "unknown"
        versions[module] = version
        if ok:
            print(f"OK {module:12s} version={version}")
        else:
            print(f"MISSING {module:12s} package={package}\n{out}")
            missing.append(package)

    if missing:
        print("\nMissing or broken packages. Re-run repair_dll_error.bat.")
        return 1

    numpy_ver = versions.get("numpy", "")
    try:
        major = int(str(numpy_ver).split(".")[0])
    except Exception:
        major = 0
    if major >= 2:
        print("\n[ERROR] NumPy 2.x detected. Torch/Ultralytics or PaddleOCR Windows wheels may fail with _ARRAY_API not found.")
        print("Run: fix_numpy2_error.bat")
        return 1

    paddle_ver = versions.get("paddle", "")
    if paddle_ver.startswith("3.3."):
        print("\n[ERROR] paddlepaddle 3.3.x detected.")
        print("This version can crash Windows CPU PaddleOCR with ConvertPirAttribute2RuntimeAttribute.")
        print("Run: fix_paddle_pir_error.bat")
        return 1

    print("\n[CHECK] Paddle runtime, isolated")
    code = "import paddle; print('paddle', paddle.__version__); paddle.utils.run_check()"
    proc = subprocess.run(
        [sys.executable, "-c", code],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=_safe_env(),
        check=False,
        timeout=180,
    )
    print(proc.stdout)
    if proc.returncode != 0:
        print("WARN: paddle runtime check failed, but isolated imports may still be usable for OCR demo.")

    print("\nAll required Python packages are importable in isolated processes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
