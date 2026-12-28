"""Single-user local review API. Only explicit shares enter the disclosure ledger."""
from base64 import b64encode
from datetime import datetime, timezone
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
from app.models.tables import Export, Document
from app.schemas.document import Analysis
from app.schemas.ledger import Event, Share
from app.services import ledger_service as ledger
from app.services import folders
from app.services.folders import Draft, FolderInput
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
cases = APIRouter()
Action = Literal["keep", "redact", "generalise", "pseudonymise"]
MIME = {"pdf": "application/pdf", "png": "image/png", "txt": "text/plain"}


class Review(BaseModel):
    actions: list[Action]
    include_other_folders: bool = False
    threshold: int | None = Field(None, ge=0, le=100)


class Release(Review):
    recipient: str = Field(min_length=1, max_length=200)
    purpose: str | None = None


class Workspace:
    """Keep draft files encrypted until verification and commit."""
    def __init__(self, db: Database, settings: Settings):
        self.db = db
        self.settings = settings
        self.population = Population(db)
        self.lock = RLock()

    def log(self, action: str, number: int | None = None, folder_id: int | None = None) -> None:
        with Session(self.db.engine) as session, session.begin():
            ledger.audit(self.db, session, Event(action=action, disclosure_id=number, folder_id=folder_id))

    def get(self, key: str) -> Draft:
        return folders.get_draft(self.db, key)

    def stage(self, folder_id: int, filename: str, raw: bytes, subject: str | None = None) -> dict:
        case = folders.get_case(self.db, folder_id)
        result = analyse(filename, raw, self.settings)
        names = [f.value for f in result.findings if f.kind == "PERSON"]
        if len(set(names)) > 1:
            raise ValueError("Review a single subject per document.")
        with self.lock:
            shares, _ = folders.snapshot(self.db, folder_id)
            link = resolve(names[0] if names else "", shares)
            if subject:
                if not any(e.person_id == subject for s in shares.values() for e in s.entities):
                    raise ValueError("Unknown subject in this folder")
                link = Link(person_id=subject, matched=True, confidence=1, reason="Selected by reviewer")
            initial = ["redact" if f.kind == "PERSON" else "keep" for f in result.findings]
            draft = Draft(folder_id=folder_id, filename=filename, content=b64encode(raw).decode(),
                          analysis=result, link=link, initial=initial)
            key = uuid4().hex
            plan = self.evaluate(key, draft, Review(actions=initial))
            with Session(self.db.engine) as session, session.begin():
                session.add(Document(folder_id=folder_id, key=key,
                    created=datetime.now(timezone.utc).isoformat(),
                    upload_score=plan.before.cumulative.score,
                    payload=self.db.cipher.encrypt(draft.model_dump_json().encode())))
                ledger.audit(self.db, session, Event(action="analysed", folder_id=folder_id))
            return {**draft.public(key, case), "plan":plan}

    def evaluate(self, key: str, draft: Draft, review: Review):
        fid = draft.folder_id
        case = folders.get_case(self.db, fid)
        subject = draft.link.person_id
        items = draft.items(review.actions)
        shares, _ = folders.snapshot(self.db, fid, key)
        warnings = []
        if review.include_other_folders:
            names = [e.value for e in items if e.kind == "PERSON"]
            shares, warnings = folders.cross_history(self.db, fid, subject, names, shares)
        limit = case.threshold if review.threshold is None else min(review.threshold, case.threshold)
        plan = recommend(self.population, subject, items, shares, limit, fid)
        plan.warnings = warnings
        return plan

    def finish(self, key: str, review: Review, release: bool) -> tuple[bytes, str, int | None]:
        """Commit in upload order so pending decisions cannot become false history."""
        with self.lock:
            draft = self.get(key)
            fid = draft.folder_id
            case = folders.get_case(self.db, fid)
            if release and any(row["draft"] for row in folders.snapshot(self.db, fid, key)[1]):
                raise HTTPException(409, "Review earlier pending documents in this folder first.")
            local = self.evaluate(key, draft, review.model_copy(update={"include_other_folders":False}))
            limit = min(case.threshold, review.threshold if review.threshold is not None else 100)
            if release and local.before.cumulative.score > limit:
                raise HTTPException(409, "Selected actions exceed the folder threshold.")
            items = draft.items(review.actions)
            data, ext = render(draft.raw, Path(draft.filename).suffix.lower()[1:], draft.analysis, items)
            failed = verify(data, ext, items, self.settings)
            self.log("verification_failed" if failed else "verified", folder_id=fid)
            if failed:
                raise HTTPException(422, {"original_values_still_detected": failed})
            if not release:
                self.log("previewed", folder_id=fid)
                return data, ext, None
            assert isinstance(review, Release)
            before = self.evaluate(key, draft, Review(actions=draft.initial)).before.cumulative.score
            share = Share(folder_id=fid, filename=draft.filename, recipient=review.recipient,
                          purpose=case.purpose, output_sha256=sha256(data).hexdigest(),
                          entities=items, verified=True, risk_before=before,
                          risk_after=local.before.cumulative.score)
            number = ledger.record_share(self.db, share, data, key)
            return data, ext, number


@cases.post("/folders")
def create_folder(request: Request, data: FolderInput):
    db = request.app.state.db
    return folders.summary(db, folders.create(db, data))


@cases.get("/folders")
def list_folders(request: Request):
    db = request.app.state.db
    return [folders.summary(db, fid) for fid in folders.ids(db)]


@cases.get("/folders/{folder_id}")
def folder(request: Request, folder_id: int):
    return folders.summary(request.app.state.db, folder_id)


@cases.post("/folders/{folder_id}/documents")
def upload(request: Request, folder_id: int, file: UploadFile, person_id: str | None = None):
    work = request.app.state.work
    return work.stage(folder_id, Path(file.filename or "").name,
                      file.file.read(work.settings.max_upload_mb*1024**2+1), person_id)


@cases.get("/folders/{folder_id}/risk-timeline")
def timeline(request: Request, folder_id: int):
    return folders.snapshot(request.app.state.db, folder_id)[1]


@cases.get("/folders/{folder_id}/graph")
def case_graph(request: Request, folder_id: int):
    request.app.state.work.log("graph_read", folder_id=folder_id)
    shares, _ = folders.snapshot(request.app.state.db, folder_id)
    return nx.node_link_data(mosaic_graph(shares), edges="links")


@cases.get("/folders/{folder_id}/report")
def case_report(request: Request, folder_id: int):
    data = folders.folder_report(request.app.state.db, folder_id)
    request.app.state.work.log("folder_report", folder_id=folder_id)
    return Response(data, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="folder-{folder_id}.pdf"'})


@router.get("/drafts/{key}")
def resume(request: Request, key: str):
    work = request.app.state.work
    draft = work.get(key)
    return draft.public(key, folders.get_case(work.db, draft.folder_id))


@router.get("/drafts/{key}/source")
def source(request: Request, key: str) -> Response:
    work = request.app.state.work
    draft = work.get(key)
    ext = Path(draft.filename).suffix.lower()[1:]
    work.log("viewed_source", folder_id=draft.folder_id)
    return Response(draft.raw, media_type=MIME.get(ext, "image/jpeg"))


@router.get("/drafts/{key}/page/{index}")
def page_image(request: Request, key: str, index: int) -> Response:
    """Match the unrotated coordinates used during extraction."""
    work = request.app.state.work
    draft = work.get(key)
    if not 0 <= index < len(draft.analysis.pages):
        raise HTTPException(404, "Unknown page")
    work.log("viewed_page", folder_id=draft.folder_id)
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
    draft = work.get(key)
    plan = work.evaluate(key, draft, review)
    work.log("simulated", folder_id=draft.folder_id)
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
def disclosures(request: Request, folder_id: int | None = None):
    return {i:s for i,s in ledger.history(request.app.state.db, folder_id).items() if not any((e.person_id or "").startswith("demo-") for e in s.entities)}


@router.get("/audit")
def events(request: Request):
    work = request.app.state.work
    work.log("audit_read")
    return ledger.events(work.db)


@router.get("/graph")
def graph(request: Request) -> dict:
    work = request.app.state.work
    work.log("graph_read")
    return nx.node_link_data(mosaic_graph(disclosures(request)), edges="links")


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
    work.log(kind+"_downloaded", number, saved.folder_id)
    return Response(data, media_type=MIME[ext], headers={
        "Content-Disposition": f'attachment; filename="mosaic-{kind}-{number}.{ext}"'})


router.include_router(cases)
