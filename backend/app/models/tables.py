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


class Disclosure(Base):
    __tablename__ = "disclosures"
    id: Mapped[int] = mapped_column(primary_key=True)
    payload: Mapped[bytes]


class Export(Base):
    __tablename__ = "exports"
    id: Mapped[int] = mapped_column(primary_key=True)
    payload: Mapped[bytes]


class Audit(Base):
    __tablename__ = "audit"
    id: Mapped[int] = mapped_column(primary_key=True)
    payload: Mapped[bytes]


class Installation(Base):
    __tablename__ = "installation"
    id: Mapped[int] = mapped_column(primary_key=True)
    key_check: Mapped[bytes]
    seed: Mapped[int]
    size: Mapped[int]
