"""Keep each disclosure and its audit entry in one transaction."""
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database import Database
from app.models.tables import Audit, Disclosure, Export, Document
from app.schemas.ledger import Event, SavedShare, Share


def audit(db: Database, session: Session, event: Event) -> None:
    """Join the caller's transaction so a failed action leaves no success log."""
    session.add(Audit(folder_id=event.folder_id, payload=db.cipher.encrypt(event.model_dump_json().encode())))


def record_share(db: Database, share: Share, output: bytes | None = None, draft_key: str | None = None) -> int:
    """Store a validated snapshot, including original values and review choices."""
    saved = SavedShare(**share.model_dump(), shared_at=datetime.now(timezone.utc))
    with Session(db.engine) as session, session.begin():
        row = Disclosure(folder_id=share.folder_id, payload=db.cipher.encrypt(saved.model_dump_json().encode()))
        session.add(row)
        session.flush()
        if draft_key:
            doc = session.scalar(select(Document).where(Document.key == draft_key,
                                 Document.folder_id == share.folder_id, Document.payload.is_not(None)))
            if doc is None:
                raise ValueError("Draft already saved or missing")
            doc.disclosure_id, doc.payload = row.id, None
        if output is not None:
            session.add(Export(id=row.id, payload=db.cipher.encrypt(output)))
        audit(db, session, Event(action="shared", folder_id=share.folder_id, disclosure_id=row.id))
        return row.id


def history(db: Database, folder_id: int | None = None) -> dict[int, SavedShare]:
    """Return disclosures in chronological insertion order."""
    with Session(db.engine) as session, session.begin():
        query = select(Disclosure).order_by(Disclosure.id)
        if folder_id is not None:
            query = query.where(Disclosure.folder_id == folder_id)
        rows = session.scalars(query)
        result = {row.id: SavedShare.model_validate_json(db.cipher.decrypt(row.payload))
                  for row in rows}
        audit(db, session, Event(action="ledger_read", folder_id=folder_id))
        return result


def events(db: Database) -> list[Event]:
    """Decrypt the audit trail for reporting."""
    with Session(db.engine) as session:
        return [Event.model_validate_json(db.cipher.decrypt(row.payload))
                for row in session.scalars(select(Audit).order_by(Audit.id))]
