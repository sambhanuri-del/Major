"""Phase 1 integration tests use isolated local databases."""
from pathlib import Path
import pytest
from cryptography.fernet import Fernet, InvalidToken
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import initialize
from app.main import create_app
from app.models.tables import Disclosure
from app.schemas.ledger import Share, Entity
from app.services import ledger_service as ledger
from app.services.population import CITIES, generate


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(_env_file=None, data_dir=tmp_path, population_size=50,
                    seed=42, fernet_key=None)


def sample() -> Share:
    return Share(filename="private.pdf", output_sha256="a" * 64,
                 recipient="Private Recipient", purpose="Confidential review",
                 entities=[Entity(kind="NAME", value="Example Person", action="redact")])


def test_startup(settings: Settings) -> None:
    settings.population_size = 20000
    for _ in range(2):
        with TestClient(create_app(settings)) as client:
            assert client.get("/health").json() == {"status": "ok", "synthetic_population": 20000}


def test_population() -> None:
    rows = list(generate(100, 42))
    assert rows == list(generate(100, 42))
    assert all(row["pin"] in CITIES[row["city"]] for row in rows)


def test_persistence(settings: Settings) -> None:
    db = initialize(settings)
    key = ledger.record_share(db, sample())
    db.engine.dispose()
    raw = (settings.directory / "mosaic.sqlite3").read_bytes()
    for secret in (b"Example Person", b"Private Recipient", b"private.pdf", b"Confidential review"):
        assert secret not in raw
    db = initialize(settings)
    saved = ledger.history(db)[key]
    assert saved.model_dump(exclude={"shared_at"}) == sample().model_dump()
    assert saved.shared_at.tzinfo
    assert [event.action for event in ledger.events(db)] == ["shared", "ledger_read"]
    db.engine.dispose()


def test_keys(settings: Settings) -> None:
    initialize(settings).engine.dispose()
    wrong = Settings(_env_file=None, data_dir=settings.directory, fernet_key=Fernet.generate_key().decode())
    with pytest.raises(RuntimeError, match="Invalid ledger key"):
        initialize(wrong)
    (settings.directory / "ledger.key").rename(settings.directory / "backup.key")
    with pytest.raises(RuntimeError, match="Missing ledger key"):
        initialize(settings)


def test_tampering(settings: Settings) -> None:
    db = initialize(settings)
    key = ledger.record_share(db, sample())
    with Session(db.engine) as session, session.begin():
        session.get(Disclosure, key).payload = b"modified"
    with pytest.raises(InvalidToken):
        ledger.history(db)
    db.engine.dispose()


def test_rollback(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    db = initialize(settings)

    def fail(*args: object) -> None:
        raise RuntimeError("audit failed")

    with monkeypatch.context() as patch:
        patch.setattr(ledger, "audit", fail)
        with pytest.raises(RuntimeError, match="audit failed"):
            ledger.record_share(db, sample())
    assert ledger.history(db) == {}
    db.engine.dispose()


def test_invalid_share() -> None:
    with pytest.raises(ValidationError):
        Share.model_validate({**sample().model_dump(), "recipient": "  "})
