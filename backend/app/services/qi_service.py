"""Heuristic rarity weights for review. These are not population probabilities."""
from collections.abc import Iterator
import re

RARITY = {"AGE": .35, "DATE": .8, "JOB_TITLE": .55, "EMPLOYER": .7,
          "LOCALITY": .5, "PIN": .65, "HOSPITAL": .75, "SCHOOL": .7,
          "ORGANIZATION": .6, "DOB": .95}
MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"
DATE = rf"\b(?:\d{{1,2}}[./-]\d{{1,2}}[./-]\d{{4}}|\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}} {MONTH} \d{{4}}|{MONTH} \d{{1,2}},? \d{{4}})\b"
FIELDS = {
    "AGE": r"\b(?:age[d]? *[:=-]? *)(\d{1,3})\b",
    "JOB_TITLE": r"\b(?:job(?: title)?|designation|occupation|role) *[:=-] *([^,;\n|]+)",
    "EMPLOYER": r"\b(?:employer|company|works at|employed by) *[:=-]? *\b([^,;\n|]+)",
    "LOCALITY": r"\b(?:locality|city|area|town|village) *[:=-] *([^,;\n|]+)",
    "HOSPITAL": r"\bhospital *[:=-] *([^,;\n|]+)",
    "SCHOOL": r"\bschool *[:=-] *([^,;\n|]+)",
}
Span = tuple[str, int, int, float]


def quasi_identifiers(text: str) -> Iterator[Span]:
    """Return offsets, keeping field labels outside the sensitive span."""
    for kind, pattern in FIELDS.items():
        for m in re.finditer(pattern, text, re.I):
            yield kind, *m.span(1), .92
    for m in re.finditer(DATE, text, re.I):
        prefix = text[max(0, m.start()-30):m.start()]
        dob = re.search(r"\b(?:dob|date of birth|born) *[:=-]? *$", prefix, re.I)
        yield "DOB" if dob else "DATE", *m.span(), .95
    for m in re.finditer(r"\b(\d{1,3})[ -](?:years? old|year-old|yrs)\b", text, re.I):
        yield "AGE", *m.span(1), .9
    for m in re.finditer(r"\b(?:[A-Z][\w.'-]* ){1,5}(Hospital|School)\b", text):
        yield m[1].upper(), *m.span(), .85
    jobs = r"\b(?:(?:senior|junior|chief) )?(?:(?:software|civil|data|systems) )?(?:engineer|teacher|nurse|accountant|analyst|manager|clerk|surgeon|doctor|professor)\b"
    for m in re.finditer(jobs, text, re.I):
        yield "JOB_TITLE", *m.span(), .8
