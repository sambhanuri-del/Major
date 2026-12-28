"""Exercise real redaction, export integrity and the local REST workflow."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pymupdf as pdf
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.main import create_app
from app.services.demo_service import documents
from app.services.pii_service import analyse
from app.services.redaction_service import decide, decisions, render, verify


def test_nested_fields() -> None:
    raw = b"Address: 25 Lake Road, Hyderabad 500081\nAge: 30"
    analysis = analyse("address.txt", raw)
    actions = ["keep" if f.kind == "PIN" else "generalise" for f in analysis.findings]
    items = decisions(analysis, actions, "one")
    assert next(e for e in items if e.kind == "PIN").action == "redact"
    output, ext = render(raw, "txt", analysis, items)
    assert output == b"Address: Hyderabad\nAge: 30-40"
    assert not verify(output, ext, items, Settings())


def test_pdf_removes_content_and_metadata() -> None:
    with pdf.open() as doc:
        page = doc.new_page(width=420, height=200)
        page.insert_text((24, 60), "Email: alice@example.org", fontsize=18)
        page.insert_text((24, 120), "Public message", fontsize=18)
        page.add_text_annot((15, 145), "secret note")
        doc.embfile_add("private.txt", b"secret bytes")
        doc.set_metadata({"author": "private author"})
        raw = doc.tobytes()
    result = analyse("sample.pdf", raw)
    items = [decide(f, "redact", "one") for f in result.findings]
    assert "EMAIL" in verify(raw, "pdf", items, Settings())
    output, ext = render(raw, "pdf", result, items)
    assert not verify(output, ext, items, Settings())
    with pdf.open(stream=output, filetype="pdf") as clean:
        assert not clean.metadata["author"] and not clean.embfile_count()
        assert not clean[0].get_text() and not list(clean[0].annots())
    assert "Public message" in analyse("clean.pdf", output).pages[0].text


def test_image_and_scan() -> None:
    name, raw = documents()[-1]
    image = Image.open(BytesIO(raw))
    exif = Image.Exif()
    exif[315] = "private author"
    buffer = BytesIO()
    image.save(buffer, "PNG", exif=exif)
    raw = buffer.getvalue()
    result = analyse(name, raw)
    items = [decide(f, "redact", "one") for f in result.findings]
    assert "PIN" in verify(raw, "png", items, Settings())
    output, ext = render(raw, "png", result, items)
    clean = Image.open(BytesIO(output))
    assert not clean.getexif()
    assert clean.getpixel((200, 270)) == (0, 0, 0)
    assert not verify(output, ext, items, Settings())
    with pdf.open() as doc:
        page = doc.new_page(width=500, height=240)
        page.insert_image(page.rect, stream=raw)
        scan = doc.tobytes()
    result = analyse("scan.pdf", scan)
    assert result.pages[0].source == "ocr"
    items = [decide(f, "redact", "one") for f in result.findings]
    cleaned, ext = render(scan, "pdf", result, items)
    assert not verify(cleaned, ext, items, Settings())


def test_demo(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, population_size=20000, seed=42)
    with TestClient(create_app(settings)) as client:
        assert client.get("/openapi.json").is_success
        fid = client.post("/folders", json=dict(name="Health Insurance",purpose="Claim",recipient_type="Insurer")).json()["id"]
        for filename, raw in documents():
            response = client.post(f"/folders/{fid}/documents", files={"file":(filename,raw)})
            assert response.is_success, response.text
            draft = response.json()
            case = dict(draft=draft, plan=draft["plan"])
            if filename.endswith(".pdf"):
                receipt = client.post("/api/drafts/"+draft["id"]+"/share", json=dict(
                    actions=[e["action"] for e in draft["plan"]["proposed"]],recipient="Reviewer"))
                assert receipt.is_success, receipt.text
        assert case["draft"]["link"]["confidence"] == .96
        assert case["plan"]["before"]["cumulative"]["score"] == 92
        assert case["plan"]["after"]["score"] == 32
        assert [r["upload"] for r in client.get(f"/folders/{fid}/risk-timeline").json()] == [25,55,92]
        path = "/api/drafts/" + case["draft"]["id"]
        payload = dict(actions=case["draft"]["actions"], recipient="Reviewer", purpose="Test")
        assert client.post(path+"/share", json=payload).status_code == 409
        payload["actions"] = [e["action"] for e in case["plan"]["proposed"]]
        assert client.post(path+"/preview", json=payload).is_success
        assert len(client.get("/api/ledger").json()) == 2
        receipt = client.post(path+"/share", json=payload).json()
        assert receipt["verified"]
        assert client.post(path+"/share", json=payload).status_code == 404
        assert len(client.get("/api/graph").json()["nodes"]) >= 6
        assert client.get("/api/audit").is_success
    with TestClient(create_app(settings)) as client:
        path = f"/api/ledger/{receipt['id']}"
        output = client.get(path+"/output").content
        digest = sha256(output).hexdigest()
        assert digest == receipt["sha256"]
        with pdf.open(stream=client.get(path+"/report").content, filetype="pdf") as report:
            text = report[0].get_text()
            assert digest in text and "92 before / 32 after" in text
            assert "500081" not in text and "PIN" in text


def test_txt(tmp_path: Path) -> None:
    with TestClient(create_app(Settings(data_dir=tmp_path, population_size=50))) as client:
        fid = client.post("/folders", json=dict(name="Private",purpose="Review",recipient_type="Other",threshold=100)).json()["id"]
        assert client.post(f"/folders/{fid}/documents", files={"file": ("bad.exe", b"no")}).status_code == 422
        tokens = []
        for name in ("Ravi Kumar Reddy", "R. K. Reddy"):
            draft = client.post(f"/folders/{fid}/documents", files={"file": ("a.txt", f"Name: {name}\nAge: 34")}).json()
            path = "/api/drafts/" + draft["id"]
            payload = dict(actions=["pseudonymise", "generalise"], threshold=100,
                           recipient="Reviewer", purpose="Test")
            assert client.post(path+"/review", json=payload).is_success
            preview = client.post(path+"/preview", json=payload).text
            assert "PERSON_" in preview and "30-40" in preview and "Reddy" not in preview
            tokens.append(preview)
            assert client.post(path+"/share", json=payload).is_success
        assert tokens[0] == tokens[1]
        file = ("a.txt", b"user@example.org\nuser@example.org")
        draft = client.post(f"/folders/{fid}/documents", files={"file": file}).json()
        payload["actions"] = ["keep", "redact"]
        response = client.post("/api/drafts/"+draft["id"]+"/share", json=payload)
        assert response.status_code == 422
        assert "original_values_still_detected" in response.text
        assert len(client.get("/api/ledger").json()) == 2
