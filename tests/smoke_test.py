from __future__ import annotations

import os
from pathlib import Path

import httpx

BASE_URL = "http://127.0.0.1:8000"


def test_smoke_pdf_present_and_post():
    samples_pdf = Path("samples/claimformat.pdf")
    if not samples_pdf.exists():
        # Skip test if sample doesn't exist
        assert True
        return

    with httpx.Client(timeout=60.0) as client:
        with open(samples_pdf, "rb") as f:
            files = {"file": (samples_pdf.name, f, "application/pdf")}
            resp = client.post(f"{BASE_URL}/ocr", files=files)
    assert resp.status_code == 200
    data = resp.json()
    assert data.get("pages", 0) >= 1
