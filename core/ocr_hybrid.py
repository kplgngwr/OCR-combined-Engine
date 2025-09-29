from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Dict, List, Tuple

import numpy as np

# OpenCV is required
import cv2  # type: ignore

# External OCR engines
from paddleocr import PaddleOCR  # type: ignore
import pytesseract  # type: ignore
from pdf2image import convert_from_path  # type: ignore

# -------- Config --------
MAX_PAGES: int = 15
OCR_MIN_AVG_CONF: float = 0.65
OCR_MIN_TEXT_LEN: int = 40

# Tesseract language packs (eng, hin, ben, ori(=oriya=ory), tel)
TESS_LANGS = "eng+hin+ben+ori+tel"
TESS_PSM = "6"  # Assume a uniform block of text
def _resolve_paddle_lang() -> str:
    """Resolve PaddleOCR language, defaulting to latin when multi is requested."""
    lang_env = os.getenv("PADDLE_OCR_LANG", "latin")
    lang = (lang_env or "").strip().lower()
    if not lang:
        lang = "latin"
    if lang in {"multi", "multilang", "multilingual"}:
        return "latin"
    return lang


PADDLE_LANG = _resolve_paddle_lang()

@dataclass
class OCRResult:
    engine_used: str
    text: str
    avg_conf: float

    @property
    def text_len(self) -> int:
        return len(self.text.strip())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "engine_used": self.engine_used,
            "text": self.text,
            "avg_conf": float(self.avg_conf),
            "text_len": int(self.text_len),
        }


# -------- Paddle cache/singleton --------
@lru_cache(maxsize=1)
def get_paddle() -> PaddleOCR:
    """Create and cache a PaddleOCR instance for hybrid OCR.

    Defaults to a latin-language model but can be overridden with the
    PADDLE_OCR_LANG environment variable.
    """
    try:
        return PaddleOCR(lang=PADDLE_LANG, use_angle_cls=True, show_log=False)
    except AssertionError as exc:
        if PADDLE_LANG != "latin":
            return PaddleOCR(lang="latin", use_angle_cls=True, show_log=False)
        raise RuntimeError(
            "Unsupported PaddleOCR language; set PADDLE_OCR_LANG to a supported value."
        ) from exc


def warmup_paddle_once() -> None:
    """Run a tiny warmup to trigger model load at startup."""
    _ = get_paddle()


# Try to auto-configure Tesseract on Windows so PATH isn't mandatory
if os.name == "nt":  # pragma: no cover - environment dependent
    possible_paths = [
        r"C:\\Program Files\\Tesseract-OCR\\tesseract.exe",
        r"C:\\Program Files (x86)\\Tesseract-OCR\\tesseract.exe",
    ]
    for p in possible_paths:
        if os.path.exists(p):
            pytesseract.pytesseract.tesseract_cmd = p  # type: ignore[attr-defined]
            break


# -------- Preprocess --------
def preprocess(img_bgr: np.ndarray) -> np.ndarray:
    """Lightweight preprocessing: gray -> bilateral filter -> adaptive threshold -> return 3-channel.

    Keeps it simple and robust across scans/photos.
    """
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    # Denoise but preserve edges
    den = cv2.bilateralFilter(gray, d=7, sigmaColor=50, sigmaSpace=50)
    # Improve contrast locally
    thr = cv2.adaptiveThreshold(
        den, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 35, 10
    )
    # Back to 3 channels (some OCRs expect 3)
    pre = cv2.cvtColor(thr, cv2.COLOR_GRAY2BGR)
    return pre


# -------- Paddle OCR --------
def run_paddle(img_bgr: np.ndarray) -> Dict[str, Any]:
    """Run PaddleOCR and compute avg confidence and concatenated text.

    Returns a dict: {engine_used, text, avg_conf, text_len}
    """
    ocr = get_paddle()
    result = ocr.ocr(img_bgr, cls=True)
    texts: List[str] = []
    confs: List[float] = []
    # result may be [ [ (box, (text, conf)), ... ] ] depending on version
    for page in result:
        for line in page:
            try:
                text = line[1][0]
                conf = float(line[1][1])
                if text and isinstance(conf, float):
                    texts.append(text)
                    confs.append(conf)
            except Exception:
                continue
    text_concat = "\n".join(texts).strip()
    avg_conf = float(np.mean(confs)) if confs else 0.0
    return OCRResult("paddle", text_concat, avg_conf).to_dict()


# -------- Tesseract OCR --------
def run_tesseract(img_bgr: np.ndarray) -> Dict[str, Any]:
    """Run Tesseract OCR with selected languages and psm 6.

    Confidence: use mean over symbol confidences when available, else heuristic based on text length.
    """
    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    config = f"--psm {TESS_PSM}"
    try:
        text = pytesseract.image_to_string(img_rgb, lang=TESS_LANGS, config=config)
    except pytesseract.TesseractNotFoundError:
        raise RuntimeError(
            "Tesseract not found. Please install Tesseract OCR and ensure it's on PATH."
        )

    # Compute average confidence from detailed data if available
    try:
        data = pytesseract.image_to_data(img_rgb, lang=TESS_LANGS, config=config, output_type=pytesseract.Output.DICT)
        confs_raw = data.get("conf", [])
        confs = [float(c) for c in confs_raw if c not in (None, "-1", -1, "")]
        avg_conf = float(np.mean(confs)) / 100.0 if confs else 0.0
    except Exception:
        avg_conf = 0.0

    return OCRResult("tesseract", text.strip(), avg_conf).to_dict()


# -------- Choose best --------
def choose_best(paddle_res: Dict[str, Any], tess_res: Dict[str, Any]) -> Dict[str, Any]:
    """Pick best result prioritizing higher avg_conf; tie-breaker by text_len.
    """
    p_conf = float(paddle_res.get("avg_conf", 0.0))
    t_conf = float(tess_res.get("avg_conf", 0.0))
    if abs(p_conf - t_conf) > 1e-6:
        return paddle_res if p_conf > t_conf else tess_res
    # tie-breaker
    return paddle_res if int(paddle_res.get("text_len", 0)) >= int(tess_res.get("text_len", 0)) else tess_res


# -------- PDF handling --------
def _ensure_poppler_or_raise() -> None:
    try:
        # Quick call that will fail if poppler is missing on PATH (Windows needs path)
        _ = convert_from_path("__nonexistent__.pdf", first_page=1, last_page=1)
    except Exception as e:  # pragma: no cover - environment error path
        msg = (
            "Poppler is required for PDF conversion (pdf2image). "
            "Install Poppler and ensure 'pdftoppm' is on PATH."
        )
        # Don't raise on missing test PDF, but missing binaries raise a distinctive error
        if "[WinError" in str(e) or "poppler" in str(e).lower() or "pdftoppm" in str(e).lower():
            raise RuntimeError(msg)


def ocr_pdf(pdf_path: str) -> Dict[str, Any]:
    """Run hybrid OCR on the first MAX_PAGES of a PDF; return aggregation.

    Returns dict with keys: pages, per_page[]
    """
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    # Ensure poppler exists; Windows often needs explicit PATH setup
    try:
        _ensure_poppler_or_raise()
    except RuntimeError as e:
        raise RuntimeError(str(e))

    # Convert pages to images (RGB PIL images)
    try:
        pil_pages = convert_from_path(pdf_path, first_page=1, last_page=MAX_PAGES)
    except Exception as e:
        raise RuntimeError(f"Failed to render PDF pages: {e}")

    per_page: List[Dict[str, Any]] = []
    page_num = 0
    for pil in pil_pages:
        page_num += 1
        # PIL RGB -> OpenCV BGR
        bgr = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
        bgr_pre = preprocess(bgr)

        padd = run_paddle(bgr_pre)
        best = padd
        if padd["avg_conf"] < OCR_MIN_AVG_CONF or padd["text_len"] < OCR_MIN_TEXT_LEN:
            tess = run_tesseract(bgr_pre)
            best = choose_best(padd, tess)

        per_page.append({"page": page_num, **best})

    return {"pages": len(per_page), "per_page": per_page}





