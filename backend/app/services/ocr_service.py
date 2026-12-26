"""Extract word positions without writing original documents to disk."""
import re
from io import BytesIO
from pathlib import Path
from collections.abc import Iterable
from typing import Literal

import pymupdf as pdf
import pytesseract
from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import Settings
from app.schemas.document import Box, Page, Word

MAX_PIXELS = 20_000_000
Token = tuple[str, Box, tuple[int, ...]]


def build_page(number: int, source: Literal["pdf", "ocr", "text"],
               width: float, height: float, tokens: Iterable[Token]) -> Page:
    """Map character offsets to words so a multi-word match keeps every box."""
    parts, words = [], []
    previous = None
    offset = 0
    for value, box, line in tokens:
        if not value.strip():
            continue
        if words:
            parts.append(" " if previous == line else "\n")
            offset += 1
        words.append(Word(text=value, start=offset, end=offset + len(value), box=box))
        parts.append(value)
        offset += len(value)
        previous = line
        if offset > 50000:
            raise ValueError("Page exceeds 50,000 characters")
    return Page(number=number, source=source, width=width, height=height,
                text="".join(parts), words=words)


def image_page(image: Image.Image, settings: Settings, number: int = 0,
               scale: float = 1) -> Page:
    """Convert OCR pixels back to original PDF points when rasterizing."""
    local = Path("C:/Program Files/Tesseract-OCR/tesseract.exe")
    command = settings.tesseract_cmd
    if command == "tesseract" and local.exists():
        command = str(local)
    pytesseract.pytesseract.tesseract_cmd = command
    try:
        data = pytesseract.image_to_data(image, lang="eng", config="--psm 6",
                                         output_type=pytesseract.Output.DICT, timeout=30)
    except pytesseract.TesseractNotFoundError as exc:
        raise RuntimeError("Set MOSAIC_TESSERACT_CMD to the Tesseract executable") from exc
    tokens = []
    for i, value in enumerate(data["text"]):
        x, y, w, h = (data[key][i] / scale for key in ("left", "top", "width", "height"))
        line = tuple(data[key][i] for key in ("block_num", "par_num", "line_num"))
        tokens.append((value, (x, y, x+w, y+h), line))
    return build_page(number, "ocr", image.width / scale, image.height / scale, tokens)


def pdf_pages(raw: bytes, settings: Settings) -> list[Page]:
    """Use embedded words first. Render image-only pages at 216 dpi."""
    if b"%PDF-" not in raw[:1024]:
        raise ValueError("Invalid PDF header")
    pages = []
    with pdf.open(stream=raw, filetype="pdf") as doc:
        if doc.needs_pass or not 1 <= len(doc) <= settings.max_pages:
            raise ValueError("Encrypted PDF or invalid page count")
        for page in doc:
            # PyMuPDF redaction coordinates are unrotated.
            page.set_rotation(0)
            width, height = page.rect.width, page.rect.height
            words = page.get_text("words", sort=True)
            if words:
                tokens = ((w[4], tuple(w[:4]), (w[5], w[6])) for w in words)
                result = build_page(page.number, "pdf", width, height, tokens)
            else:
                if width * height * 9 > MAX_PIXELS or max(width, height) > 10000:
                    raise ValueError("Scanned page is too large")
                pix = page.get_pixmap(matrix=pdf.Matrix(3, 3), alpha=False)
                image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                result = image_page(image, settings, page.number, 3)
                result.width, result.height = width, height
            pages.append(result)
    return pages


def extract(filename: str, raw: bytes, settings: Settings | None = None) -> list[Page]:
    """Validate contents as well as extension, and reject unreadable input."""
    settings = settings or Settings()
    if not raw or len(raw) > settings.max_upload_mb * 1024**2:
        raise ValueError("Empty file or upload size exceeded")
    ext = Path(filename).suffix.lower()
    try:
        if ext == ".pdf":
            pages = pdf_pages(raw, settings)
        elif ext in {".png", ".jpg", ".jpeg"}:
            with Image.open(BytesIO(raw)) as image:
                expected = "PNG" if ext == ".png" else "JPEG"
                if (image.format != expected or image.width * image.height > MAX_PIXELS
                        or getattr(image, "n_frames", 1) != 1):
                    raise ValueError("Image format, dimensions or frame count invalid")
                pages = [image_page(ImageOps.exif_transpose(image).convert("RGB"), settings)]
        elif ext == ".txt":
            text = raw.decode("utf-8-sig")
            if "\0" in text or len(text) > 50000:
                raise ValueError("Expected UTF-8 text up to 50,000 characters")
            lines = text.expandtabs(4).splitlines()
            tokens = ((m[0], (8*m.start(), 18*i, 8*m.end(), 18*i+16), (i,))
                      for i, line in enumerate(lines) for m in re.finditer(r"\S+", line))
            pages = [build_page(0, "text", 8*max(map(len, lines), default=0), 18*len(lines), tokens)]
        else:
            raise ValueError("Supported files: PDF, PNG, JPG, JPEG and TXT")
    except (pdf.FileDataError, UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise ValueError("Unreadable or damaged document") from exc
    if not any(page.words for page in pages):
        raise ValueError("No readable text found. Manual review required.")
    return pages
