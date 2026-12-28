"""Validate the complete disclosure before encryption."""
from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)


class Entity(Record):
    folder_id: int | None = None
    kind: str
    value: str
    person_id: str | None = None
    action: Literal["keep", "redact", "generalise", "pseudonymise"]
    replacement: str | None = None


class Share(Record):
    folder_id: int | None = None
    risk_before: int | None = Field(None, ge=0, le=100)
    risk_after: int | None = Field(None, ge=0, le=100)
    verified: bool = False
    filename: str
    output_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    recipient: str = Field(max_length=200)
    purpose: str = Field(max_length=1000)
    entities: list[Entity]


class SavedShare(Share):
    shared_at: datetime


class Event(Record):
    folder_id: int | None = None
    action: str
    disclosure_id: int | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
