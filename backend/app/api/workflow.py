"""Single-user local review API. Only explicit shares enter the disclosure ledger."""
from collections import OrderedDict
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from threading import RLock
from typing import Literal
from uuid import uuid4

import networkx as nx
from fastapi import APIRouter, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import Database
from app.models.tables import Export
from app.schemas.document import Analysis
from app.schemas.ledger import Event, Share
from app.services import ledger_service as ledger
from app.services.demo_service import documents
from app.services.entity_service import Link, mosaic_graph, resolve
from app.services.pii_service import analyse
from app.services.recommender_service import recommend
from app.services.redaction_service import decisions, render, verify, png
import pymupdf as pdf
from PIL import Image, ImageOps
from io import BytesIO
from app.services.report_service import report
from app.services.risk_service import Population

router = APIRouter(prefix="/api")
Action = Literal["keep", "redact", "generalise", "pseudonymise"]
MIME = {"pdf": "application/pdf", "png": "image/png", "txt": "text/plain"}


class Review(BaseModel):
    actions: list[Action]
    threshold: int = Field(32, ge=0, le=100)


class Release(Review):
    recipient: str = Field(min_length=1, max_length=200)
    purpose: str = Field(min_length=1, max_length=1000)


@dataclass
class Draft:
    filename: str
    raw: bytes
    analysis: Analysis
    link: Link
    initial: list[Action]


class Workspace:
    """Bound in-memory uploads. Persistent outputs are encrypted separately."""
    def __init__(self, db: Database, settings: Settings):
        self.db = db
        self.settings = settings
        self.population = Population(db)
        self.drafts: OrderedDict[str, Draft] = OrderedDict()
        self.lock = RLock()

    def log(self, action: str, number: int | None = None) -> None:
        with Session(self.db.engine) as session, session.begin():
            ledger.audit(self.db, session, Event(action=action, disclosure_id=number))

    def get(self, key: str) -> Draft:
        with self.lock:
            if key not in self.drafts:
                raise HTTPException(404, "Draft expired or already shared")
            return self.drafts[key]

    def stage(self, filename: str, raw: bytes, subject: str | None = None,
              demo: bool = False) -> dict:
        result = analyse(filename, raw, self.settings)
        names = [f.value for f in result.findings if f.kind == "PERSON"]
        shares = ledger.history(self.db)
        if subject and not demo and not any(e.person_id == subject for s in shares.values() for e in s.entities):
            raise ValueError("Unknown subject")
        if len(set(names)) > 1 and not demo:
            raise ValueError("Multiple names detected. Review a single subject per document.")
        candidates = {i: s for i, s in shares.items() if any(
            e.person_id == subject if demo else not (e.person_id or "").startswith("demo-")
            for e in s.entities)}
        link = resolve(names[0] if names else "", candidates)
        if subject and not (demo and link.matched):
            link = Link(person_id=subject, matched=True, confidence=1,
                        reason="Known fictional subject" if demo else "Subject selected by reviewer")
        initial = ["redact" if demo and f.kind not in {"AGE", "JOB_TITLE", "PIN"} else "keep"
                   for f in result.findings]
        key = uuid4().hex
        with self.lock:
            self.drafts[key] = Draft(filename, raw, result, link, initial)
            if len(self.drafts) > 12:
                self.drafts.popitem(last=False)
        self.log("analysed")
        return {"id": key, "filename": filename, "analysis": result, "link": link, "actions": initial}

    def evaluate(self, draft: Draft, review: Review):
        subject = draft.link.person_id
        items = decisions(draft.analysis, review.actions, subject)
        return recommend(self.population, subject, items, ledger.history(self.db), review.threshold)

    def finish(self, key: str, review: Review, release: bool) -> tuple[bytes, str, int | None]:
        """Serialize risk checks and commits to avoid stale ledger decisions."""
        with self.lock:
            draft = self.get(key)
            plan = self.evaluate(draft, review)
            if release and plan.before.cumulative.score > review.threshold:
                raise HTTPException(409, "Selected actions exceed threshold. Review recommendations.")
            items = decisions(draft.analysis, review.actions, draft.link.person_id)
            data, ext = render(draft.raw, Path(draft.filename).suffix.lower()[1:], draft.analysis, items)
            failed = verify(data, ext, items, self.settings)
            self.log("verification_failed" if failed else "verified")
            if failed:
                raise HTTPException(422, {"original_values_still_detected": failed})
            if not release:
                self.log("previewed")
                return data, ext, None
            assert isinstance(review, Release)
            before = self.evaluate(draft, Review(actions=draft.initial)).before.cumulative.score
            share = Share(filename=draft.filename, recipient=review.recipient, purpose=review.purpose,
                          output_sha256=sha256(data).hexdigest(), entities=items, verified=True,
                          risk_before=before, risk_after=plan.before.cumulative.score)
            number = ledger.record_share(self.db, share, data)
            del self.drafts[key]
            return data, ext, number


@router.post("/analyse")
def upload(request: Request, file: UploadFile, person_id: str | None = None) -> dict:
    """Optionally link an anonymous document to a previously reviewed subject."""
    work = request.app.state.work
    return work.stage(Path(file.filename or "").name, file.file.read(work.settings.max_upload_mb*1024**2+1),
                      person_id)


@router.get("/drafts/{key}/source")
def source(request: Request, key: str) -> Response:
    work = request.app.state.work
    draft = work.get(key)
    ext = Path(draft.filename).suffix.lower()[1:]
    work.log("viewed_source")
    return Response(draft.raw, media_type=MIME.get(ext, "image/jpeg"))


@router.get("/drafts/{key}/page/{index}")
def page_image(request: Request, key: str, index: int) -> Response:
    """Match the unrotated coordinates used during extraction."""
    work = request.app.state.work
    draft = work.get(key)
    if not 0 <= index < len(draft.analysis.pages):
        raise HTTPException(404, "Unknown page")
    work.log("viewed_page")
    if draft.filename.lower().endswith(".pdf"):
        with pdf.open(stream=draft.raw, filetype="pdf") as doc:
            page = doc[index]
            page.set_rotation(0)
            scale = min(2, 2200/max(page.rect.width, page.rect.height))
            data = page.get_pixmap(matrix=pdf.Matrix(scale, scale)).tobytes("png")
    elif draft.filename.lower().endswith(".txt"):
        raise HTTPException(400, "Use the extracted text layout")
    else:
        with Image.open(BytesIO(draft.raw)) as source:
            data = png(ImageOps.exif_transpose(source).convert("RGB"))
    return Response(data, media_type="image/png")


@router.post("/drafts/{key}/review")
def simulate(request: Request, key: str, review: Review):
    work = request.app.state.work
    plan = work.evaluate(work.get(key), review)
    work.log("simulated")
    return plan


@router.post("/drafts/{key}/preview")
def preview(request: Request, key: str, review: Review) -> Response:
    data, ext, _ = request.app.state.work.finish(key, review, False)
    return Response(data, media_type=MIME[ext])


@router.post("/drafts/{key}/share")
def share(request: Request, key: str, review: Release) -> dict:
    data, _, number = request.app.state.work.finish(key, review, True)
    return {"id": number, "sha256": sha256(data).hexdigest(), "verified": True}


@router.get("/ledger")
def disclosures(request: Request):
    return ledger.history(request.app.state.db)


@router.get("/audit")
def events(request: Request):
    work = request.app.state.work
    work.log("audit_read")
    return ledger.events(work.db)


@router.get("/graph")
def graph(request: Request) -> dict:
    work = request.app.state.work
    work.log("graph_read")
    return nx.node_link_data(mosaic_graph(ledger.history(work.db)), edges="links")


@router.get("/ledger/{number}/{kind}")
def download(request: Request, number: int, kind: Literal["report", "output"]) -> Response:
    work = request.app.state.work
    saved = ledger.history(work.db).get(number)
    if not saved:
        raise HTTPException(404, "Unknown disclosure")
    if kind == "report":
        data, ext = report(number, saved), "pdf"
    else:
        with Session(work.db.engine) as session:
            row = session.get(Export, number)
            if not row:
                raise HTTPException(404, "No stored export")
            data = work.db.cipher.decrypt(row.payload)
        if sha256(data).hexdigest() != saved.output_sha256:
            raise HTTPException(409, "Output digest mismatch")
        ext = Path(saved.filename).suffix.lower()[1:]
        if ext in ("jpeg", "jpg"):
            ext = "png"
    work.log(kind+"_downloaded", number)
    return Response(data, media_type=MIME[ext], headers={
        "Content-Disposition": f'attachment; filename="mosaic-{kind}-{number}.{ext}"'})


@router.post("/demo")
def demo(request: Request) -> dict:
    """Record two synthetic releases, leaving the third open for human review."""
    work = request.app.state.work
    subject = "demo-" + uuid4().hex
    opened = []
    for filename, raw in documents():
        draft = work.stage(filename, raw, subject, demo=True)
        if filename.endswith(".pdf"):
            release = Release(actions=draft["actions"], recipient="MosaicGuard demo",
                              purpose="Synthetic training case", threshold=100)
            opened.append(work.finish(draft["id"], release, True)[2])
    plan = work.evaluate(work.get(draft["id"]), Review(actions=draft["actions"]))
    work.log("demo_loaded")
    return {"disclosures": opened, "draft": draft, "plan": plan}
