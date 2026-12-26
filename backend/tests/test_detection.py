"""Exercise local NLP and real OCR using generated documents."""
from io import BytesIO
import pytest
import pymupdf as pdf
from PIL import Image, ImageDraw, ImageFont

from app.config import Settings
from app.services.ocr_service import extract
from app.services.pii_service import analyse, regex_findings
from app.utils.verhoeff import valid_aadhaar, verhoeff


def test_checksum() -> None:
    assert verhoeff("2363")
    assert not verhoeff("2364")
    assert valid_aadhaar("2345 6789 0124")
    assert valid_aadhaar("2345-6789-0124")
    for bad in ("234567890125", "123456789012", "", "2345a67890124"):
        assert not valid_aadhaar(bad)
        assert "AADHAAR" not in [kind for kind, *_ in regex_findings(bad)]


@pytest.mark.parametrize("kind,value", [
    ("AADHAAR", "234567890124"), ("PAN", "ABCDE1234F"),
    ("VOTER_ID", "ABC1234567"), ("PASSPORT", "K1234567"),
    ("IFSC", "SBIN0001234"), ("UPI", "ravi.23@okicici"),
    ("MOBILE", "+91 98765 43210"), ("MOBILE", "9876543210"),
    ("PHONE", "040-23456789"), ("PIN", "500081"),
    ("EMAIL", "ravi.23@example.org"), ("ADDRESS", "25 Lake Road"),
])
def test_formats(kind: str, value: str) -> None:
    assert [(k, value[a:b]) for k, a, b, _ in regex_findings(value)] == [(kind, value)]


def test_fields() -> None:
    raw = b"""Name: Ravi Kumar Reddy
DOB: 14/05/1992
Age: 34
Job title: Senior Software Engineer
Employer: Northwind Labs
Locality: Madhapur
Address: 25 Lake Road, Hyderabad 500081
Visit: 2026-06-01
Sunrise Hospital
Lotus School"""
    result = analyse("fields.txt", raw)
    fields = {f.kind: f for f in result.findings}
    assert fields["PERSON"].value == "Ravi Kumar Reddy"
    assert len(fields["PERSON"].boxes) == 3
    assert fields["PERSON"].boxes[0] == (48, 0, 80, 16)
    assert fields["ADDRESS"].value.endswith("500081")
    for kind in ("DOB", "AGE", "JOB_TITLE", "EMPLOYER", "LOCALITY", "PIN", "DATE", "HOSPITAL", "SCHOOL"):
        assert fields[kind].rarity
    for f in result.findings:
        assert f.value == result.pages[0].text[f.start:f.end]
        assert f.boxes and 0 < f.confidence <= 1


def test_unlabelled_ner() -> None:
    result = analyse("letter.txt", b"Barack Obama worked at Microsoft in London.")
    assert ("PERSON", "Barack Obama") in [(f.kind, f.value) for f in result.findings]
    assert ("ORGANIZATION", "Microsoft") in [(f.kind, f.value) for f in result.findings]


def screenshot(fmt: str) -> bytes:
    image = Image.new("RGB", (900, 180), "white")
    ImageDraw.Draw(image).text((60, 45), "PIN 500081", font=ImageFont.load_default(size=65), fill="black")
    buffer = BytesIO()
    image.save(buffer, format=fmt)
    return buffer.getvalue()


@pytest.mark.parametrize("fmt", ["PNG", "JPEG"])
def test_screenshot(fmt: str) -> None:
    result = analyse("bill." + fmt, screenshot(fmt))
    pin = next(f for f in result.findings if f.kind == "PIN")
    assert pin.value == "500081"
    assert 120 < pin.boxes[0][0] < 250


def test_pdf_with_scan() -> None:
    with pdf.open() as doc:
        doc.new_page().insert_text((50, 90), "Name: Ravi Kumar Reddy")
        page = doc.new_page(width=300, height=60)
        page.insert_image(page.rect, stream=screenshot("PNG"))
        raw = doc.tobytes()
    result = analyse("case.pdf", raw)
    assert [p.source for p in result.pages] == ["pdf", "ocr"]
    assert result.findings[0].value == "Ravi Kumar Reddy"
    pin = next(f for f in result.findings if f.kind == "PIN")
    assert pin.page == 1 and 40 < pin.boxes[0][0] < 84
    with pytest.raises(ValueError):
        extract("case.pdf", raw, Settings(max_pages=1))


@pytest.mark.parametrize("name,raw", [
    ("empty.txt", b""), ("bad.txt", b"abc\0"), ("bad.png", b"bad"),
    ("bad.pdf", b"abc"), ("bad.exe", b"abc"), ("blank.txt", b"   "),
    ("oversize.txt", b"a"*50001),
])
def test_rejected(name: str, raw: bytes) -> None:
    with pytest.raises(ValueError):
        extract(name, raw)
