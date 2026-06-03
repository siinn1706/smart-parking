from __future__ import annotations

import sys
from pathlib import Path
import argparse
import time

# Allow running this tool from any working directory, including directly from tools/.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from server.http_gate_board import GateBoardHttp
from server.utils import get_env


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default=str(get_env("BOARD_BASE_URL", "http://192.168.1.61") or "http://192.168.1.61"))
    p.add_argument("--open", action="store_true", help="Open the servo once for testing")
    p.add_argument("--poll", type=float, default=8.0, help="Poll card for N seconds")
    args = p.parse_args()

    board = GateBoardHttp(args.url, timeout=3.0)
    print(f"[BOARD] URL={args.url}")
    print("[BOARD] status:")
    print(board.status())

    if args.open:
        print("[BOARD] testing servo open...")
        print(board.open_gate("TEST", "TEST", "0.00"))

    if args.poll > 0:
        print(f"[BOARD] polling /pop_card for {args.poll:.1f}s. Scan a card now...")
        deadline = time.time() + args.poll
        while time.time() < deadline:
            event = board.pop_card()
            if event:
                print(f"CARD|{event.uid}|{event.seq}")
                return 0
            time.sleep(0.2)
        print("No card detected during polling window.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
