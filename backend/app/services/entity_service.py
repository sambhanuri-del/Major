"""Explainable name matching for one reviewed subject at a time."""
import re
import unicodedata
from uuid import uuid4

import networkx as nx
from pydantic import BaseModel
from rapidfuzz.fuzz import ratio

from app.schemas.ledger import Entity, SavedShare


class Link(BaseModel):
    person_id: str
    confidence: float
    matched: bool
    reason: str


def parts(name: str) -> list[str]:
    """Normalize surname-first forms while preserving initials."""
    name = unicodedata.normalize("NFKD", name.casefold())
    name = "".join(c for c in name if not unicodedata.combining(c))
    if "," in name:
        surname, rest = name.split(",", 1)
        name = rest + " " + surname
    return [p for p in re.findall(r"[^\W\d_]+", name) if p not in {"mr", "mrs", "ms", "dr"}]


def similarity(left: str, right: str) -> float:
    """Give equal weight to first and last names. Conflicting middles veto."""
    a, b = parts(left), parts(right)
    if min(len(a), len(b)) < 2:
        return 0.0

    def compare(x: str, y: str) -> float:
        if min(len(x), len(y)) == 1:
            return .8 if x[0] == y[0] else 0
        return ratio(x, y) / 100

    first, last = compare(a[0], b[0]), compare(a[-1], b[-1])
    if min(first, last) < .72 or min(len(a[-1]), len(b[-1])) == 1:
        return 0.0
    if any(compare(x, y) < .72 for x, y in zip(a[1:-1], b[1:-1])):
        return 0.0
    penalty = .04 if len(a) != len(b) else 0
    return round((first + last) / 2 - penalty, 3)


def resolve(name: str, shares: dict[int, SavedShare]) -> Link:
    """Private names can support linkage even when removed from shared output."""
    scores: dict[str, float] = {}
    for share in shares.values():
        for item in share.entities:
            if item.kind == "PERSON" and item.person_id:
                key = item.person_id
                scores[key] = max(scores.get(key, 0), similarity(name, item.value))
    ranked = sorted(scores.items(), key=lambda pair: -pair[1])
    best = ranked[0][1] if ranked else 0
    ambiguous = len(ranked) > 1 and best - ranked[1][1] < .05
    if best >= .85 and not ambiguous:
        return Link(person_id=ranked[0][0], confidence=best, matched=True,
                    reason="Compatible first name or initial and surname, no conflicting middle name.")
    return Link(person_id=uuid4().hex, confidence=best, matched=False,
                reason="Ambiguous names. Review manually." if ambiguous else "No confident name match.")


def visible(item: Entity) -> str | None:
    """Only the public representation contributes to disclosure risk."""
    if item.action == "keep":
        return item.value
    if item.action == "redact":
        return None
    if not item.replacement:
        raise ValueError("A transformed field requires a replacement")
    return item.replacement


def mosaic_graph(shares: dict[int, SavedShare]) -> nx.Graph:
    """Build a timeline without putting removed names into node labels."""
    graph = nx.Graph()
    for number, share in shares.items():
        doc = f"doc:{number}"
        graph.add_node(doc, kind="document", label=f"Document {number}", step=number)
        for i, item in enumerate(share.entities):
            if not item.person_id:
                continue
            person = "person:" + item.person_id
            if person not in graph:
                graph.add_node(person, kind="person", label="Subject", step=number)
            graph.add_edge(person, doc, relation="appears in")
            value = visible(item)
            if value is not None:
                node = f"field:{number}:{i}"
                graph.add_node(node, kind="attribute", label=f"{item.kind}: {value}", step=number)
                graph.add_edge(doc, node, relation="contains")
                graph.add_edge(person, node, relation="linked to")
    return graph
