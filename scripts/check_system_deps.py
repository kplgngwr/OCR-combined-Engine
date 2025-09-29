from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str]) -> tuple[int, str, str]:
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        out, err = p.communicate(timeout=15)
        return p.returncode or 0, out.strip(), err.strip()
    except FileNotFoundError:
        return 127, "", f"Command not found: {cmd[0]}"
    except Exception as e:
        return 1, "", str(e)


def main() -> None:
    print(f"Python: {sys.version}")
    print(f"Platform: {platform.platform()}")

    # Tesseract CLI
    tesseract_path = shutil.which("tesseract")
    if not tesseract_path and os.name == "nt":
        # Common default install paths on Windows
        for p in [
            r"C:\\Program Files\\Tesseract-OCR\\tesseract.exe",
            r"C:\\Program Files (x86)\\Tesseract-OCR\\tesseract.exe",
        ]:
            if os.path.exists(p):
                tesseract_path = p
                break
    print(f"Tesseract path: {tesseract_path or 'NOT FOUND'}")
    if tesseract_path:
        code, out, err = run([tesseract_path, "--version"])
        # Newer versions print version in first stdout line
        ver_line = (out or err).splitlines()[0] if (out or err) else ""
        print(f"Tesseract --version: {ver_line} (exit={code})")
    else:
        print("Tesseract not found. Install it or add to PATH.")

    # Poppler (pdftoppm)
    pdftoppm_path = shutil.which("pdftoppm")
    print(f"pdftoppm path: {pdftoppm_path or 'NOT FOUND'}")
    if pdftoppm_path:
        code, out, err = run([pdftoppm_path, "-v"])  # prints to stderr sometimes
        ver_line = (out or err).splitlines()[0] if (out or err) else ""
        print(f"pdftoppm -v: {ver_line} (exit={code})")
    else:
        print("Poppler not found. Install and add its 'bin' folder to PATH.")

    # Python libraries
    try:
        import pytesseract  # type: ignore
        print("pytesseract import: OK")
        tcmd = getattr(pytesseract.pytesseract, "tesseract_cmd", None)
        print(f"pytesseract.tesseract_cmd: {tcmd}")
        try:
            ver = pytesseract.get_tesseract_version()
            print(f"pytesseract detected version: {ver}")
        except Exception as e:
            print(f"pytesseract version check failed: {e}")
    except Exception as e:
        print(f"pytesseract import failed: {e}")

    try:
        from pdf2image import convert_from_path  # type: ignore
        print("pdf2image import: OK")
        sample = Path("samples/claimformat.pdf")
        if sample.exists() and pdftoppm_path:
            try:
                pages = convert_from_path(str(sample), first_page=1, last_page=1)
                print(f"pdf2image conversion OK, pages rendered: {len(pages)}")
            except Exception as e:
                print(f"pdf2image conversion failed: {e}")
        else:
            print("Skipping pdf2image conversion (sample missing or Poppler not found).")
    except Exception as e:
        print(f"pdf2image import failed: {e}")

    print("Done.")


if __name__ == "__main__":
    main()
