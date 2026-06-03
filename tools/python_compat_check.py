from __future__ import annotations

import argparse
import platform
import sys
from pathlib import Path

# Allow running this tool from any working directory, including directly from tools/.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
MIN_VERSION = (3, 9)
MAX_VERSION = (3, 12)  # Project-tested range for PaddleOCR + Ultralytics on Windows.


def main() -> int:
    parser = argparse.ArgumentParser(description="Check Python compatibility for Smart Parking LPR")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    version = sys.version_info[:2]
    arch = platform.architecture()[0]
    machine = platform.machine()
    executable = sys.executable

    ok_version = MIN_VERSION <= version <= MAX_VERSION
    ok_arch = arch == "64bit" and machine.lower() in {"amd64", "x86_64", "x64"}

    if not args.quiet:
        print(f"Python executable: {executable}")
        print(f"Python version   : {sys.version.split()[0]}")
        print(f"Architecture     : {arch} / {machine}")
        print("Required         : Python 3.9-3.12 x64")

    if not ok_version:
        if not args.quiet:
            print("ERROR: Unsupported Python version for this project.")
            print("       Python 3.14 currently breaks Paddle/PaddleOCR wheel installation on Windows.")
            print("       Install Python 3.11 or 3.12 x64, then run install_windows.bat again.")
        return 2

    if not ok_arch:
        if not args.quiet:
            print("ERROR: Python must be 64-bit x86_64/AMD64.")
        return 3

    if not args.quiet:
        print("OK: Compatible Python found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
