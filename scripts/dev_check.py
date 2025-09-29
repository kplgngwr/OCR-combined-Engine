"""Quick dev check to verify PaddleOCR model loads once (warmup).

Run:
    python scripts/dev_check.py
"""
from __future__ import annotations

import sys
from pathlib import Path

# Ensure project root is on sys.path so `core` can be imported when running this file directly
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.ocr_hybrid import warmup_paddle_once, get_paddle


def main() -> None:
    warmup_paddle_once()
    ocr1 = get_paddle()
    # Call again to verify cache hit
    ocr2 = get_paddle()
    same = ocr1 is ocr2
    print(f"PaddleOCR loaded. Cached instance works: {same}")


if __name__ == "__main__":
    main()
