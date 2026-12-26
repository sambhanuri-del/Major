"""Combine precise format rules with local Presidio named-entity detection."""
from collections.abc import Iterator
from functools import lru_cache
import re

from presidio_analyzer.nlp_engine import SpacyNlpEngine
from presidio_analyzer.predefined_recognizers import SpacyRecognizer
from app.config import Settings
from app.schemas.document import Analysis, Finding, Page
from app.services.ocr_service import extract
from app.services.qi_service import RARITY, Span, quasi_identifiers
from app.utils.verhoeff import valid_aadhaar

RULES = {
    "EMAIL": r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}\b",
    "UPI": r"(?<![\w.-])[\w.-]{2,}@[a-z][a-z0-9]{1,30}\b(?!\.\w)",
    "AADHAAR": r"\b[2-9]\d{3}(?:[ -]?\d{4}){2}\b",
    "PAN": r"\b[A-Z]{5}\d{4}[A-Z]\b",
    "VOTER_ID": r"\b[A-Z]{3}\d{7}\b",
    "PASSPORT": r"\b[A-Z]\d{7}\b",
    "IFSC": r"\b[A-Z]{4}0[A-Z0-9]{6}\b",
    "MOBILE": r"(?<!\w)(?:\+?91[ -]?)?[6-9]\d{4}[ -]?\d{5}\b",
    "PHONE": r"(?<!\w)(?:0\d{2,4}[ -]?\d{6,8}|\+\d{1,3}[ -]\d{2,4}[ -]\d{3,4}[ -]\d{4})\b",
    "PIN": r"\b[1-9]\d{5}\b",
}
LABELS = {
    "PERSON": r"name|patient|employee name|applicant",
    "ADDRESS": r"(?:residential |postal )?address",
    "ORGANIZATION": r"organi[sz]ation",
    "PHONE": r"phone|tel|telephone|contact",
}


def regex_findings(text: str) -> Iterator[Span]:
    """Prefer complete identifiers over shorter substrings such as PINs."""
    occupied = set()
    for kind, pattern in RULES.items():
        for m in re.finditer(pattern, text, re.I):
            if kind == "AADHAAR" and not valid_aadhaar(m[0]):
                continue
            positions = range(*m.span())
            if occupied.isdisjoint(positions):
                occupied.update(positions)
                yield kind, *m.span(), .99 if kind == "AADHAAR" else .95
    for kind, label in LABELS.items():
        value = r"\+?\d[\d ()-]{6,18}\d" if kind == "PHONE" else r"[^;\n|]{2,160}"
        for m in re.finditer(rf"\b(?:{label}) *[:=-] *({value})", text, re.I):
            if kind != "PHONE" or occupied.isdisjoint(range(*m.span(1))):
                yield kind, *m.span(1), .92
    street = r"\b\d{1,5}[A-Z]?[,]? (?:[\w.-]+ ){1,5}(?:Street|Road|Lane|Avenue|Nagar)\b"
    for m in re.finditer(street, text, re.I):
        yield "ADDRESS", *m.span(), .8


@lru_cache(maxsize=1)
def recognizer() -> tuple[SpacyNlpEngine, SpacyRecognizer]:
    """Require the installed model so Presidio never needs to download one."""
    import en_core_web_sm
    engine = SpacyNlpEngine(models=[{"lang_code": "en", "model_name": "en_core_web_sm"}])
    engine.nlp = {"en": en_core_web_sm.load()}
    return engine, SpacyRecognizer()


def detect(page: Page) -> list[Finding]:
    """Map detections to all touched words, retaining PINs nested in addresses."""
    text = page.text
    spans = [*regex_findings(text), *quasi_identifiers(text)]
    engine, model = recognizer()
    artifacts = engine.process_text(text, "en")
    for hit in model.analyze(text, ["PERSON", "ORGANIZATION", "LOCATION"], artifacts):
        if any(a < hit.end and hit.start < b for _, a, b, _ in spans):
            continue
        kind = "LOCALITY" if hit.entity_type == "LOCATION" else hit.entity_type
        spans.append((kind, hit.start, hit.end, hit.score))
    results = []
    for kind, start, end, score in sorted(spans, key=lambda s: (s[1], -s[2], -s[3])):
        if any(f.kind == kind and f.start <= start and f.end >= end for f in results):
            continue
        boxes = [w.box for w in page.words if w.start < end and w.end > start]
        if boxes:
            results.append(Finding(kind=kind, page=page.number, value=text[start:end],
                                   start=start, end=end, boxes=boxes,
                                   confidence=score, rarity=RARITY.get(kind)))
    return results


def analyse(filename: str, raw: bytes, settings: Settings | None = None) -> Analysis:
    """Run local extraction and detection without creating a disclosure."""
    pages = extract(filename, raw, settings)
    return Analysis(pages=pages, findings=[f for page in pages for f in detect(page)])
