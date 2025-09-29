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

## Deploying on AWS App Runner
The Dockerfile in this repo also works on AWS App Runner. Steps to publish:

1. **Create an ECR repository (one-time):**
   ```bash
   aws ecr create-repository --repository-name fra-ocr-api
   ```
2. **Authenticate Docker to ECR:**
   ```bash
   aws ecr get-login-password --region <region> \
     | docker login --username AWS --password-stdin <account-id>.dkr.ecr.<region>.amazonaws.com
   ```
3. **Build and tag the image:**
   ```bash
   docker build -t fra-ocr-api .
   docker tag fra-ocr-api:latest <account-id>.dkr.ecr.<region>.amazonaws.com/fra-ocr-api:latest
   ```
4. **Push to ECR:**
   ```bash
   docker push <account-id>.dkr.ecr.<region>.amazonaws.com/fra-ocr-api:latest
   ```
5. **Create the App Runner service:**
   - Source: Container registry -> Amazon ECR -> select the pushed image.
   - Deployment trigger: Automatic (optional but recommended).
   - Instance configuration: at least 2 vCPU / 4 GB RAM.
   - Environment variables: set `PORT=8080` and `PADDLE_OCR_LANG=latin`.
   - Health check path: `/health` (optional, but aligns with the API).

App Runner will pull the image, provision HTTPS, and keep at least one instance running. New pushes to the `latest` tag will trigger a redeploy when using automatic deployments.

### GitHub Actions CI/CD
This repository includes `.github/workflows/ci-ecr.yml`, which builds the Docker image and pushes it to ECR on every push to `main` (or via manual dispatch). Configure it by:

1. Creating an IAM role that GitHub can assume (OIDC). Attach permissions `AmazonEC2ContainerRegistryPowerUser` or a custom policy allowing `ecr:*` for your repo.
2. In GitHub repo settings -> *Security* -> *Actions* -> *OIDC*, add the trust relationship for the IAM role.
3. Save the role ARN as repository secret `AWS_ROLE_ARN`.
4. Optional: adjust `AWS_REGION` and `ECR_REPOSITORY` in the workflow if you deploy to another region or repository name.

Once configured, every push to `main` builds the container in GitHub’s runners and publishes `latest` to your ECR registry. App Runner (with automatic deployments) will pick up the new image.
