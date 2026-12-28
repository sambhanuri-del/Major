"""Only synthetic attributes and internal IDs are searchable in plaintext."""
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Resident(Base):
    __tablename__ = "population"
    id: Mapped[int] = mapped_column(primary_key=True)
    age: Mapped[int]
    city: Mapped[str]
    pin: Mapped[str]
    occupation: Mapped[str]
    employer: Mapped[str]


class Folder(Base):
    __tablename__ = "folders"
    id: Mapped[int] = mapped_column(primary_key=True)
    payload: Mapped[bytes]


class Document(Base):
    """Encrypted pending upload, replaced by a disclosure reference on save."""
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    folder_id: Mapped[int] = mapped_column(index=True)
    key: Mapped[str] = mapped_column(unique=True)
    payload: Mapped[bytes | None]
    disclosure_id: Mapped[int | None]
    upload_score: Mapped[int]
    created: Mapped[str]


class Disclosure(Base):
    folder_id: Mapped[int | None]
    __tablename__ = "disclosures"
    id: Mapped[int] = mapped_column(primary_key=True)
    payload: Mapped[bytes]


class Export(Base):
    __tablename__ = "exports"
    id: Mapped[int] = mapped_column(primary_key=True)
    payload: Mapped[bytes]


class Audit(Base):
    folder_id: Mapped[int | None]
    __tablename__ = "audit"
    id: Mapped[int] = mapped_column(primary_key=True)
    payload: Mapped[bytes]


class Installation(Base):
    __tablename__ = "installation"
    id: Mapped[int] = mapped_column(primary_key=True)
    key_check: Mapped[bytes]
    seed: Mapped[int]
    size: Mapped[int]
