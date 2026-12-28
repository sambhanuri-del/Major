"""Folder-scoped persistence, risk aggregation and optional name matching."""
from datetime import datetime, timezone
from typing import Literal
from base64 import b64decode
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
import pymupdf as pdf

from app.models.tables import Folder, Document
from app.schemas.document import Analysis
from app.schemas.ledger import Event, SavedShare, Entity
from app.services.entity_service import Link, resolve
from app.services.ledger_service import history, audit
from app.services.redaction_service import decisions
from app.database import Database


class FolderInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)
    purpose: str = Field(min_length=1, max_length=500)
    recipient_type: Literal["Insurer", "Employer", "Bank", "Public Portal", "Court", "Other"]
    threshold: int = Field(32, ge=0, le=100)


class Case(FolderInput):
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Draft(BaseModel):
    folder_id: int
    filename: str
    content: str
    analysis: Analysis
    link: Link
    initial: list[str]

    @property
    def raw(self) -> bytes:
        return b64decode(self.content)

    def items(self, actions: list[str]) -> list[Entity]:
        items = decisions(self.analysis, actions, self.link.person_id)
        for item in items:
            item.folder_id = self.folder_id
        return items

    def public(self, key: str, case: Case) -> dict:
        return dict(id=key, filename=self.filename, analysis=self.analysis, link=self.link,
                    actions=self.initial, folder_id=self.folder_id, folder=case)


def create(db: Database, data: FolderInput) -> int:
    case = Case(**data.model_dump())
    with Session(db.engine) as session, session.begin():
        row = Folder(payload=db.cipher.encrypt(case.model_dump_json().encode()))
        session.add(row)
        session.flush()
        audit(db, session, Event(action="folder_created", folder_id=row.id))
        return row.id


def get_case(db: Database, folder_id: int) -> Case:
    with Session(db.engine) as session:
        row = session.get(Folder, folder_id)
        if not row:
            raise HTTPException(404, "Folder not found")
        return Case.model_validate_json(db.cipher.decrypt(row.payload))


def ids(db: Database) -> list[int]:
    with Session(db.engine) as session:
        return list(session.scalars(select(Folder.id).order_by(Folder.id)))


def get_draft(db: Database, key: str) -> Draft:
    with Session(db.engine) as session:
        doc = session.scalar(select(Document).where(Document.key == key))
        if not doc or not doc.payload:
            raise HTTPException(404, "Draft missing or already saved")
        return Draft.model_validate_json(db.cipher.decrypt(doc.payload))


def snapshot(db: Database, folder_id: int, stop: str | None = None):
    """Earlier pending files participate in planning, never in the saved ledger."""
    case = get_case(db, folder_id)
    saved = history(db, folder_id)
    shares, timeline = {}, []
    released = 0
    with Session(db.engine) as session:
        docs = session.scalars(select(Document).where(Document.folder_id == folder_id).order_by(Document.id))
        for doc in docs:
            if doc.key == stop:
                break
            if doc.disclosure_id:
                share = saved[doc.disclosure_id]
                released = max(released, share.risk_after or 0)
            else:
                draft = Draft.model_validate_json(db.cipher.decrypt(doc.payload))
                share = SavedShare(folder_id=folder_id, filename=draft.filename,
                    recipient=case.recipient_type, purpose=case.purpose, shared_at=doc.created,
                    entities=draft.items(draft.initial), output_sha256="0"*64)
            shares[doc.id] = share
            timeline.append(dict(document_id=doc.id, filename=share.filename, created_at=doc.created,
                                 draft=None if doc.disclosure_id else doc.key, disclosure_id=doc.disclosure_id,
                                 upload=doc.upload_score, saved=released if doc.disclosure_id else None))
    return shares, timeline


def summary(db: Database, folder_id: int) -> dict:
    case = get_case(db, folder_id)
    _, timeline = snapshot(db, folder_id)
    risk = max((d["saved"] or 0 for d in timeline), default=0)
    return dict(id=folder_id, **case.model_dump(), risk=risk, documents=timeline)


def cross_history(db: Database, folder_id: int, subject: str, names: list[str],
                  local: dict[int, SavedShare]) -> tuple[dict[int, SavedShare], list[str]]:
    """Project matching people into a temporary view. Never reuse foreign tokens."""
    combined = local.copy()
    warnings = []
    names = names + [e.value for s in local.values() for e in s.entities
                     if e.kind == "PERSON" and e.person_id == subject]
    for other in ids(db):
        if other == folder_id:
            continue
        foreign, _ = snapshot(db, other)
        matches = [resolve(name, foreign) for name in set(names)]
        linked = {m.person_id for m in matches if m.matched}
        if len(linked) != 1:
            continue
        warnings.append(get_case(db, other).name)
        for number, share in foreign.items():
            items = [e.model_copy(update={"folder_id":folder_id, "person_id":subject})
                     for e in share.entities if e.person_id in linked]
            if items:
                combined[number] = share.model_copy(update={"entities":items, "folder_id":folder_id})
    return combined, warnings


def folder_report(db: Database, folder_id: int) -> bytes:
    """Use saved decisions for the checklist and label drafts explicitly."""
    info = summary(db, folder_id)
    saved = history(db, folder_id)
    rows = [info["name"], info["purpose"], info["recipient_type"], datetime.now(timezone.utc).isoformat(),
            f"Saved risk {info['risk']} / 100    Threshold {info['threshold']}",
            "Synthetic estimates only. Pending uploads are not disclosures.",
            "DPDP / GDPR review prompts (not certification)",
            "[ ] Confirm purpose and lawful basis.   [ ] Check retention and access.",
            "[ ] Inspect output for indirect identifiers and remaining sensitive data."]
    for d in info["documents"]:
        rows.append(f"{d['filename']}    Upload risk {d['upload']}    Saved risk {d['saved'] if d['saved'] is not None else 'Pending'}")
        if d["disclosure_id"]:
            s = saved[d["disclosure_id"]]
            rows.extend([f"Checked: {s.verified}    {s.shared_at.isoformat()}", s.output_sha256])
            rows.extend(f"{e.kind} / {e.action}" for e in s.entities)
    lines = [line[i:i+80] for row in rows for line in row.splitlines() for i in range(0,len(line),80)]
    with pdf.open() as output:
        for base in range(0,len(lines),36):
            page = output.new_page()
            page.insert_text((36,48), "MosaicGuard  /  Folder review", fontsize=18)
            for i,line in enumerate(lines[base:base+36]):
                page.insert_text((36,85+20*i),line,fontname="cour",fontsize=10)
        return output.tobytes()
