from __future__ import annotations

import io
import os
import shutil
import tempfile
from typing import Any, Dict, List, Tuple

import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

try:
    import cv2  # type: ignore
except Exception as e:  # pragma: no cover
    raise

from core.ocr_hybrid import (
    MAX_PAGES,
    OCR_MIN_AVG_CONF,
    OCR_MIN_TEXT_LEN,
    choose_best,
    ocr_pdf,
    preprocess,
    run_paddle,
    run_tesseract,
    warmup_paddle_once,
)

app = FastAPI(title="FRA OCR API", version="0.1.0")

# CORS for local frontend (Vite default port)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup() -> None:
    """Warm up PaddleOCR once at startup to avoid first-request latency."""
    warmup_paddle_once()


@app.get("/health")
def health() -> Dict[str, bool]:
    return {"ok": True}


@app.post("/ocr")
async def ocr_endpoint(file: UploadFile = File(...)) -> Dict[str, Any]:
    """Perform OCR on uploaded PDF or image and return JSON per the spec.

    Behavior:
    - Save upload to a temporary file.
    - If PDF: convert first MAX_PAGES to images and OCR per page (Paddle primary, Tesseract fallback when weak).
    - If image: run the same hybrid OCR once.
    - Clean up temporary file.
    """
    if file is None or file.filename is None:
        raise HTTPException(status_code=400, detail="No file uploaded.")

    filename_lower = file.filename.lower()
    suffix = os.path.splitext(filename_lower)[1]

    # Write to temp file for consistent handling
    tmp_dir = tempfile.gettempdir()
    os.makedirs(tmp_dir, exist_ok=True)
    tmp_path = os.path.join(tmp_dir, next(tempfile._get_candidate_names()) + suffix)

    try:
        with open(tmp_path, "wb") as f:
            content = await file.read()
            f.write(content)

        per_page: List[Dict[str, Any]] = []

        if filename_lower.endswith(".pdf") or file.content_type == "application/pdf":
            # PDF path; delegate to core
            pages_data = ocr_pdf(tmp_path)
            per_page = pages_data["per_page"]
        elif filename_lower.endswith((".png", ".jpg", ".jpeg")) or (
            file.content_type in {"image/png", "image/jpeg"}
        ):
            # Decode image from bytes
            image_array = np.frombuffer(content, dtype=np.uint8)
            bgr = cv2.imdecode(image_array, cv2.IMREAD_COLOR)
            if bgr is None:
                raise HTTPException(status_code=400, detail="Failed to decode image bytes.")

            bgr_pre = preprocess(bgr)
            paddle_res = run_paddle(bgr_pre)
            best = paddle_res
            if paddle_res["avg_conf"] < OCR_MIN_AVG_CONF or paddle_res["text_len"] < OCR_MIN_TEXT_LEN:
                tess_res = run_tesseract(bgr_pre)
                best = choose_best(paddle_res, tess_res)

            best_page: Dict[str, Any] = {"page": 1, **best}
            per_page = [best_page]
        else:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Unsupported file type. Please upload a PDF, PNG, or JPG/JPEG."
                ),
            )

        # Aggregate
        pages = len(per_page)
        concatenated_text = "\n\n".join(p.get("text", "") for p in per_page)
        sample_text_first_500 = concatenated_text[:500]

        return {
            "pages": pages,
            "per_page": per_page,
            "sample_text_first_500": sample_text_first_500,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"OCR failed: {e}")
    finally:
        # best-effort cleanup
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass
