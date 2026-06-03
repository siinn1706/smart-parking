from __future__ import annotations

import sys
from pathlib import Path
# Allow running this tool from any working directory, including directly from tools/.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
try:
    from serial.tools import list_ports
except Exception as exc:
    raise SystemExit(f"pyserial missing: {exc}")

ports = list(list_ports.comports())
if not ports:
    print("No COM ports found.")
else:
    for port in ports:
        print(f"{port.device:8s} {port.description}")
