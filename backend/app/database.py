"""Create and validate the database on application startup."""
from dataclasses import dataclass
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import Engine, URL, create_engine, func, insert, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models.tables import Base, Installation, Resident, Disclosure, Audit
from app.services.population import generate
from app.utils.encryption import load_cipher


@dataclass
class Database:
    engine: Engine
    cipher: Fernet


def initialize(settings: Settings) -> Database:
    """Seed once and refuse to mix keys or change the reference cohort."""
    settings.directory.mkdir(parents=True, exist_ok=True)
    path = settings.directory / "mosaic.sqlite3"
    cipher = load_cipher(settings, path.exists() and path.stat().st_size > 0)
    engine = create_engine(URL.create("sqlite", database=str(path)))
    try:
        Base.metadata.create_all(engine)
        # Older disclosures remain unassigned and cannot enter a new case.
        with engine.begin() as conn:
            for table in ("disclosures", "audit"):
                columns = conn.exec_driver_sql(f"PRAGMA table_info({table})")
                if "folder_id" not in {column[1] for column in columns}:
                    conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN folder_id INTEGER")
        with Session(engine) as session, session.begin():
            state = session.get(Installation, 1)
            count = session.scalar(select(func.count()).select_from(Resident))
            if state is None:
                if count or session.scalar(select(Disclosure.id)) or session.scalar(select(Audit.id)):
                    raise RuntimeError("Missing installation record. Restore the database.")
                session.execute(insert(Resident), list(generate(settings.population_size, settings.seed)))
                session.add(Installation(id=1, key_check=cipher.encrypt(b"MosaicGuard"),
                                         seed=settings.seed, size=settings.population_size))
            else:
                try:
                    if cipher.decrypt(state.key_check) != b"MosaicGuard":
                        raise InvalidToken
                except InvalidToken as error:
                    raise RuntimeError("Invalid ledger key or damaged key check.") from error
                if count != state.size or state.size != settings.population_size or state.seed != settings.seed:
                    raise RuntimeError("Population mismatch. Restore settings or use a new data directory.")
        return Database(engine, cipher)
    except Exception:
        engine.dispose()
        raise
