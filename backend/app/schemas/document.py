"""Zero-based page numbers. Boxes are (left, top, right, bottom)."""
from typing import Literal
from pydantic import BaseModel, Field

Box = tuple[float, float, float, float]


class Word(BaseModel):
    text: str
    start: int
    end: int
    box: Box


class Page(BaseModel):
    number: int
    source: Literal["pdf", "ocr", "text"]
    width: float
    height: float
    text: str
    words: list[Word]


class Finding(BaseModel):
    kind: str
    value: str
    page: int
    start: int
    end: int
    boxes: list[Box] = Field(min_length=1)
    confidence: float = Field(ge=0, le=1)
    rarity: float | None = Field(default=None, ge=0, le=1)


class Analysis(BaseModel):
    pages: list[Page]
    findings: list[Finding]
