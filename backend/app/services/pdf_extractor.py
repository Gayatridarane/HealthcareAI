import os
import shutil
from io import BytesIO
from pathlib import Path

import pymupdf
import pytesseract
from PIL import Image, ImageOps


# =====================================================
# TESSERACT OCR CONFIGURATION
# =====================================================

DEFAULT_WINDOWS_TESSERACT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
OCR_DPI = 300
SPARSE_TEXT_ALNUM_THRESHOLD = 50


def _configure_tesseract() -> None:
    tesseract_path = shutil.which("tesseract")
    if not tesseract_path and os.path.isfile(DEFAULT_WINDOWS_TESSERACT):
        tesseract_path = DEFAULT_WINDOWS_TESSERACT
    if tesseract_path:
        pytesseract.pytesseract.tesseract_cmd = tesseract_path


_configure_tesseract()


def is_tesseract_available() -> bool:
    cmd = getattr(pytesseract.pytesseract, "tesseract_cmd", "") or ""
    if not cmd:
        return False
    return os.path.isfile(cmd) or bool(shutil.which(cmd))


def _alnum_count(text: str) -> int:
    return sum(1 for ch in text if ch.isalnum())


def _needs_ocr(page: pymupdf.Page, selectable_text: str) -> bool:
    if not selectable_text:
        return True
    has_images = bool(page.get_images())
    return has_images and _alnum_count(selectable_text) < SPARSE_TEXT_ALNUM_THRESHOLD


def _merge_texts(selectable_text: str, ocr_text: str) -> str:
    if not selectable_text:
        return ocr_text
    if not ocr_text:
        return selectable_text

    ocr_lines_norm = {
        line.strip().lower()
        for line in ocr_text.splitlines()
        if line.strip()
    }
    prefix_lines = [
        line.strip()
        for line in selectable_text.splitlines()
        if line.strip() and line.strip().lower() not in ocr_lines_norm
    ]
    if not prefix_lines:
        return ocr_text
    return "\n".join(prefix_lines) + "\n" + ocr_text


# =====================================================
# OCR FUNCTION
# =====================================================

def extract_text_using_ocr(page: pymupdf.Page) -> str:
    """
    Render a PDF page to a grayscale 300 DPI image, apply light contrast
    normalization, and extract text using Tesseract OCR.
    """
    if not is_tesseract_available():
        raise ValueError(
            "Tesseract OCR is not installed or its path is not configured."
        )

    pixmap = page.get_pixmap(
        dpi=OCR_DPI,
        colorspace=pymupdf.csGRAY,
        alpha=False,
    )

    image = Image.open(BytesIO(pixmap.tobytes("png")))
    image = ImageOps.autocontrast(image)

    text = pytesseract.image_to_string(
        image,
        lang="eng",
        config="--oem 3 --psm 6",
    )

    return text.strip()


# =====================================================
# MAIN PDF EXTRACTION FUNCTION
# =====================================================

def extract_pdf_pages(file_path: str | Path) -> list[dict]:
    """
    Extract text from a PDF page by page.

    Uses PyMuPDF selectable text first, and invokes Tesseract OCR when a page
    has no text or contains image(s) with sparse text (e.g. headers/watermarks).
    Per-page OCR failures are captured explicitly rather than silently skipped.
    """
    extracted_pages: list[dict] = []

    try:
        pdf_bytes = Path(file_path).read_bytes()
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
            if pdf.is_encrypted:
                raise ValueError("Encrypted PDFs are not supported.")

            if pdf.page_count == 0:
                raise ValueError("The PDF contains no pages.")

            for page_index, page in enumerate(pdf):
                page_number = page_index + 1
                selectable_text = page.get_text("text").strip()
                used_ocr = False
                error_message = None

                if _needs_ocr(page, selectable_text):
                    used_ocr = True
                    try:
                        ocr_text = extract_text_using_ocr(page)
                        text = _merge_texts(selectable_text, ocr_text)
                        if selectable_text and ocr_text:
                            method = "text+ocr"
                        elif ocr_text:
                            method = "ocr"
                        else:
                            method = "empty"
                    except Exception as ocr_error:
                        # Keep any selectable text and explicitly record OCR failure.
                        text = selectable_text
                        method = "ocr_failed"
                        error_message = f"OCR failed on page {page_number}: {ocr_error}"
                else:
                    text = selectable_text
                    method = "text"

                extracted_pages.append({
                    "page_number": page_number,
                    "extracted_text": text,
                    "extraction_method": method,
                    "used_ocr": used_ocr,
                    "char_count": len(text),
                    "error": error_message,
                })

        return extracted_pages

    except Exception as error:
        raise ValueError(
            f"PDF text extraction failed: {str(error)}"
        ) from error
