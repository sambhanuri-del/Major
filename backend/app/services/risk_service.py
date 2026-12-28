"""Synthetic k counts and a monotone, illustrative risk scale."""
import math
import re
from collections import defaultdict
from collections.abc import Iterable

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import Database
from app.models.tables import Resident
from app.schemas.ledger import Entity, SavedShare
from app.services.entity_service import visible
from app.services.qi_service import RARITY


class Risk(BaseModel):
    k: int
    score: int
    explanation: str


class Comparison(BaseModel):
    document: Risk
    previous: Risk
    cumulative: Risk
    linked_documents: list[int]


def prior_fields(person_id: str, shares: dict[int, SavedShare]) -> dict[int, list[Entity]]:
    """Isolate this subject across recipients. Never undo an earlier disclosure."""
    result = {}
    for number, share in shares.items():
        items = [e for e in share.entities if e.person_id == person_id and visible(e) is not None]
        if items:
            result[number] = items
    return result


class Population:
    """Build inverted indexes once, then intersect sets during what-if reviews."""

    def __init__(self, db: Database) -> None:
        self.index: dict[tuple[str, str], set[int]] = defaultdict(set)
        self.people: set[int] = set()
        with Session(db.engine) as session:
            for row in session.scalars(select(Resident)):
                self.people.add(row.id)
                for kind, value in (("AGE", str(row.age)), ("LOCALITY", row.city),
                                    ("PIN", row.pin), ("PREFIX", row.pin[:3]),
                                    ("JOB_TITLE", row.occupation), ("EMPLOYER", row.employer)):
                    self.index[kind, value.casefold()].add(row.id)
        if not self.people:
            raise ValueError("Empty reference population")

    def candidates(self, kind: str, value: str) -> set[int] | None:
        """None denotes an unsupported attribute, not evidence of uniqueness."""
        if kind == "AGE" and re.fullmatch(r"\d{1,3} *[-–] *\d{1,3}", value):
            lower, upper = map(int, re.split("[-–]", value))
            if lower >= upper:
                raise ValueError("Invalid age band")
            return set().union(*(self.index.get(("AGE", str(i)), set()) for i in range(lower, upper)))
        if kind == "PIN" and re.fullmatch(r"\d{3}\**", value):
            kind, value = "PREFIX", value[:3]
        return self.index.get((kind, value.casefold()))

    def score(self, fields: Iterable[Entity], folder_id: int | None = None) -> Risk:
        """Intersection cannot increase k. Additional warning floors cannot decrease."""
        matches = self.people
        floors = [0]
        used, other = set(), set()
        for item in fields:
            if folder_id is not None and item.folder_id != folder_id:
                continue
            value = visible(item)
            if value is None:
                continue
            if item.action == "pseudonymise":
                floors.append(10)
                other.add("linkable token")
                continue
            kind = "LOCALITY" if item.kind == "ADDRESS" and item.action == "generalise" else item.kind
            group = self.candidates(kind, value)
            if group is not None:
                matches = matches & group
                used.add(kind)
            else:
                other.add(item.kind)
                # Direct IDs and unsupported values must not look safe just
                # because the reference data has no corresponding column.
                weight = RARITY.get(item.kind)
                floor = 100 if weight is None else round(79 * weight)
                if item.action == "generalise" and item.kind in ("DOB", "ADDRESS"):
                    floor = 28
                floors.append(floor)
        k = len(matches)
        uniqueness = 0 if not used else 100 if not k else round(92 / (1 + .46 * math.log(k)))
        score = max(uniqueness, *floors)
        labels = " + ".join(sorted(used)) or "No modelled filters"
        message = f"Synthetic estimate only. {labels} leaves {k:,} of {len(self.people):,} people."
        if not k:
            message += " No reference match. Maximum caution, not proof of identity."
        if other:
            message += " Separate heuristic warnings outside the count: " + ", ".join(sorted(other)) + "."
        return Risk(k=k, score=score, explanation=message)

    def compare(self, person_id: str, current: list[Entity],
                shares: dict[int, SavedShare], folder_id: int | None = None) -> Comparison:
        """Compare a single person's proposed release with their ledger."""
        if any(e.person_id not in (None, person_id) for e in current):
            raise ValueError("Review one person at a time")
        if folder_id is not None:
            shares = {i:s for i,s in shares.items() if s.folder_id == folder_id}
        prior = prior_fields(person_id, shares)
        old = [item for items in prior.values() for item in items]
        document = self.score(current, folder_id)
        cumulative = self.score(old + current, folder_id)
        if prior:
            ids = ", ".join(f"#{i}" for i in prior)
            cumulative.explanation += f" With document(s) {ids}, matches change from {document.k:,} to {cumulative.k:,}."
        return Comparison(document=document, previous=self.score(old, folder_id), cumulative=cumulative,
                          linked_documents=list(prior))
