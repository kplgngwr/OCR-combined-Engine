# FRA OCR Mini API

Minimal FastAPI service to OCR Indian FRA forms using a hybrid approach: PaddleOCR (primary) with a Tesseract fallback.

## Features
- `POST /ocr`: upload PDF/JPG/PNG (first 15 pages processed)
- PaddleOCR with angle classifier; falls back to Tesseract when confidence or text length is low
- JSON per page: `engine_used`, `avg_conf`, `text_len`, `text`, plus `sample_text_first_500`
- `GET /health`
- CORS allowed for `http://localhost:5173`

## System requirements
- Python 3.10 (recommended)
- Tesseract OCR with language packs: eng, hin, ben, ori, tel
- Poppler (for pdf2image)

### Windows setup
1. Install Tesseract (choose one):
   - `winget install --id UB-Mannheim.TesseractOCR -e`
   - Or download from https://github.com/UB-Mannheim/tesseract/wiki (select the language packs above)
2. Install Poppler from https://github.com/oschwartz10612/poppler-windows/releases/ and add its `bin` directory to PATH.
3. Create a virtual env and install deps (repo root):
   ```cmd
   py -3.10 -m venv .venv
   .venv\Scripts\activate
   pip install --upgrade pip
   pip install -r requirements.txt
   ```
4. Run server:
   ```cmd
   uvicorn api.main:app --reload
   ```
5. Test:
   ```cmd
   curl -X POST http://127.0.0.1:8000/ocr -H "Content-Type: multipart/form-data" -F "file=@samples/claimformat.pdf"
   ```

### Linux (Ubuntu/Debian) setup
1. Install system packages:
   ```bash
   sudo apt-get update
   sudo apt-get install -y tesseract-ocr poppler-utils \
     tesseract-ocr-eng tesseract-ocr-hin tesseract-ocr-ben tesseract-ocr-ori tesseract-ocr-tel
   ```
2. Create a virtual env and install deps:
   ```bash
   python3.10 -m venv .venv
   source .venv/bin/activate
   pip install --upgrade pip
   pip install -r requirements.txt
   ```
3. Run server:
   ```bash
   uvicorn api.main:app --reload
   ```
4. Test:
   ```bash
   curl -X POST http://127.0.0.1:8000/ocr -H "Content-Type: multipart/form-data" -F "file=@samples/claimformat.pdf"
   ```

## Deploying on Render
Render supports Docker deployments, which is the easiest path for this project because we need Tesseract, Poppler, and OpenCV libraries.

1. Build and test the container locally:
   ```bash
   docker build -t fra-ocr-api .
   docker run --rm -p 8080:8080 fra-ocr-api
   ```
2. Push the repo to GitHub.
3. In Render, create a **Web Service**, pick "Deploy from repo", choose this repository, and select **Docker** for the runtime.
4. Render will read `Dockerfile` (and optionally `render.yaml`) to build and run the service. Ensure the environment variables are set:
   - `PORT=8080` (Render provides this automatically but we pin it in `render.yaml`)
   - `PADDLE_OCR_LANG=latin` (default model; change if needed)
5. Choose an instance size with at least 2 GB RAM so PaddleOCR can load comfortably.

Render handles HTTPS, auto-deploy on git pushes, scaling, and logs out of the box.

## Project structure
- `api/main.py` – FastAPI app (health + OCR endpoints)
- `core/ocr_hybrid.py` – OCR pipeline (preprocess, Paddle, Tesseract, PDF handler)
- `requirements.txt` – Python dependencies
- `Dockerfile`, `.dockerignore`, `render.yaml` – container and deployment config for Render
- `scripts/` – helper scripts (warmup, checks)
- `tests/` – basic smoke tests (require sample files)

## Notes
- If pdf2image complains about Poppler, ensure the `bin` directory containing `pdftoppm` is on PATH.
- If Tesseract is missing, add `tesseract.exe` to PATH or set `pytesseract.pytesseract.tesseract_cmd`.
- PaddleOCR downloads model weights on first run; startup warmup mitigates the initial latency.