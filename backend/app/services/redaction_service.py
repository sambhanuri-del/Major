"""Produce fresh files with no original metadata or recoverable PDF layers."""
from hashlib import sha256
from io import BytesIO
import re

import pymupdf as pdf
from PIL import Image, ImageDraw, ImageFont, ImageOps

from app.config import Settings
from app.schemas.document import Analysis, Finding
from app.schemas.ledger import Entity
from app.services.ocr_service import MAX_PIXELS, image_page
from app.services.recommender_service import generalise

Edit = tuple[Finding, Entity]


def decisions(analysis: Analysis, actions: list[str], subject: str) -> list[Entity]:
    """An enclosing edit also removes nested fields such as an address's PIN."""
    if len(actions) != len(analysis.findings):
        raise ValueError("Supply one action per finding")
    fields = analysis.findings
    items = [decide(f, action, subject) for f, action in zip(fields, actions)]
    for i, outer in enumerate(fields):
        if items[i].action == "keep":
            continue
        for j, inner in enumerate(fields):
            if i == j or outer.page != inner.page:
                continue
            if outer.start <= inner.start and inner.end <= outer.end:
                if outer.start == inner.start and outer.end == inner.end and j < i:
                    continue
                if items[i].replacement and inner.value.casefold() in items[i].replacement.casefold():
                    continue
                items[j] = decide(inner, "redact", subject)
    return items


def decide(finding: Finding, action: str, subject: str) -> Entity:
    """Derive replacements server-side from a stable, random subject ID."""
    item = Entity(kind=finding.kind, value=finding.value, person_id=subject, action=action)
    if action == "generalise":
        item.replacement = generalise(item)
        if not item.replacement:
            raise ValueError(f"Cannot generalise {item.kind}")
    if action == "pseudonymise":
        item.replacement = "PERSON_" + sha256(subject.encode()).hexdigest()[:8].upper()
    return item


def burn(image: Image.Image, edits: list[Edit], scale: int) -> None:
    """Cover every selected word before painting replacement text."""
    draw = ImageDraw.Draw(image)
    for finding, _ in edits:
        for box in finding.boxes:
            x, y, r, b = [v * scale for v in box]
            draw.rectangle((x-1, y-1, r+1, b+1), fill="black")
    for finding, item in edits:
        if not item.replacement:
            continue
        x, y, r, b = [v * scale for v in finding.boxes[0]]
        for box in finding.boxes[1:]:
            if abs(box[1]*scale-y) < (b-y)/2:
                r = max(r, box[2]*scale)
        size = max(1, min(100, int(b-y)))
        while size > 0:
            font = ImageFont.load_default(size=size)
            bounds = draw.textbbox((0, 0), item.replacement, font=font)
            if bounds[2] <= r-x and bounds[3]-bounds[1] <= b-y:
                draw.text((x, y-bounds[1]), item.replacement, font=font, fill="white")
                break
            size -= 1
        if not size:
            raise ValueError("Replacement does not fit. Use redact instead.")


def png(image: Image.Image) -> bytes:
    """Encode pixels only, excluding EXIF and ancillary chunks."""
    out = BytesIO()
    image.info.clear()
    image.save(out, "PNG")
    return out.getvalue()


def render(raw: bytes, extension: str, analysis: Analysis, items: list[Entity]) -> tuple[bytes, str]:
    """Remove selected text and rebuild PDFs from sanitized page pixels."""
    edits = []
    for f, e in sorted(zip(analysis.findings, items, strict=True),
                       key=lambda pair: (pair[0].page, pair[0].start, -pair[0].end)):
        if e.action == "keep":
            continue
        if edits and edits[-1][0].page == f.page and edits[-1][0].end >= f.end:
            continue
        edits.append((f, e))
    if extension == "txt":
        text = analysis.pages[0].text
        boundary = len(text)
        for f, e in sorted(edits, key=lambda pair: -pair[0].start):
            if f.end > boundary:
                raise ValueError("Overlapping text edits. Select only the enclosing field.")
            text = text[:f.start] + (e.replacement or "[REDACTED]") + text[f.end:]
            boundary = f.start
        return text.encode(), "txt"
    if extension != "pdf":
        with Image.open(BytesIO(raw)) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            burn(image, edits, 1)
            return png(image), "png"
    with pdf.open(stream=raw, filetype="pdf") as source, pdf.open() as output:
        for page in source:
            rotation = page.rotation
            page.set_rotation(0)
            if page.rect.get_area()*9 > MAX_PIXELS or max(page.rect.width, page.rect.height) > 10000:
                raise ValueError("PDF page too large for safe rendering")
            selected = [(f, e) for f, e in edits if f.page == page.number]
            for finding, _ in selected:
                for box in finding.boxes:
                    page.add_redact_annot(pdf.Rect(box), fill=(0, 0, 0))
            if selected:
                page.apply_redactions()
            pix = page.get_pixmap(matrix=pdf.Matrix(3, 3), annots=False)
            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            burn(image, selected, 3)
            target = output.new_page(width=page.rect.width, height=page.rect.height)
            target.insert_image(target.rect, stream=png(image))
            target.set_rotation(rotation)
        return output.tobytes(garbage=4, deflate=True), "pdf"


def verify(raw: bytes, extension: str, items: list[Entity], settings: Settings) -> list[str]:
    """Reopen the exported bytes. Check selected originals, including visible PDF pixels."""
    if extension == "txt":
        texts = [raw.decode()]
    elif extension == "pdf":
        texts = []
        with pdf.open(stream=raw, filetype="pdf") as doc:
            for page in doc:
                page.set_rotation(0)
                pix = page.get_pixmap(matrix=pdf.Matrix(3, 3))
                image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                texts.extend([page.get_text(), image_page(image, settings).text])
    else:
        with Image.open(BytesIO(raw)) as image:
            texts = [image_page(image, settings).text]

    def normalize(text: str) -> str:
        return re.sub(r"[\W_]+", " ", text.casefold()).strip()

    failures = set()
    for item in items:
        if item.action == "keep":
            continue
        needle = normalize(item.value)
        for text in texts:
            if item.kind == "AGE" and item.action == "generalise" and item.replacement:
                text = text.replace(item.replacement, "")
            if f" {needle} " in f" {normalize(text)} ":
                failures.add(item.kind)
            if item.kind in {"AADHAAR", "PHONE", "MOBILE"}:
                if re.sub(r"\D", "", item.value) in re.sub(r"\D", "", text):
                    failures.add(item.kind)
    return sorted(failures)
