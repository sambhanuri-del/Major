"""Keep each disclosure and its audit entry in one transaction."""
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database import Database
from app.models.tables import Audit, Disclosure, Export
from app.schemas.ledger import Event, SavedShare, Share


def audit(db: Database, session: Session, event: Event) -> None:
    """Join the caller's transaction so a failed action leaves no success log."""
    session.add(Audit(payload=db.cipher.encrypt(event.model_dump_json().encode())))


def record_share(db: Database, share: Share, output: bytes | None = None) -> int:
    """Store a validated snapshot, including original values and review choices."""
    saved = SavedShare(**share.model_dump(), shared_at=datetime.now(timezone.utc))
    with Session(db.engine) as session, session.begin():
        row = Disclosure(payload=db.cipher.encrypt(saved.model_dump_json().encode()))
        session.add(row)
        session.flush()
        if output is not None:
            session.add(Export(id=row.id, payload=db.cipher.encrypt(output)))
        audit(db, session, Event(action="shared", disclosure_id=row.id))
        return row.id


def history(db: Database) -> dict[int, SavedShare]:
    """Return disclosures in chronological insertion order."""
    with Session(db.engine) as session, session.begin():
        rows = session.scalars(select(Disclosure).order_by(Disclosure.id))
        result = {row.id: SavedShare.model_validate_json(db.cipher.decrypt(row.payload))
                  for row in rows}
        audit(db, session, Event(action="ledger_read"))
        return result


def events(db: Database) -> list[Event]:
    """Decrypt the audit trail for reporting."""
    with Session(db.engine) as session:
        return [Event.model_validate_json(db.cipher.decrypt(row.payload))
                for row in session.scalars(select(Audit).order_by(Audit.id))]
