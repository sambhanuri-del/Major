"""Greedy recommendations for the current document only."""
import re
from pydantic import BaseModel

from app.schemas.ledger import Entity, SavedShare
from app.services.population import CITIES
from app.services.risk_service import Population, Comparison, Risk


class Plan(BaseModel):
    warnings: list[str] = []
    before: Comparison
    after: Risk
    proposed: list[Entity]
    changed: list[int]
    utility: float
    threshold_met: bool
    explanation: str


def generalise(item: Entity) -> str | None:
    """Use half-open age bands. Never invent a city missing from an address."""
    value = item.value
    if item.kind == "AGE" and re.fullmatch(r"\d{1,3}", value):
        low = int(value) // 10 * 10
        return f"{low}-{low+10}"
    if item.kind == "PIN" and re.fullmatch(r"\d{6}", value):
        return value[:3] + "***"
    if item.kind == "DOB":
        year = re.search(r"\b(?:19|20)\d{2}\b", value)
        if year:
            return year[0]
    if item.kind == "ADDRESS":
        for city in CITIES:
            if re.search(rf"\b{city}\b", value, re.I):
                return city
    return None


LOSS = {"keep": 0, "generalise": .35, "pseudonymise": .5, "redact": 1}


def recommend(population: Population, person_id: str, current: list[Entity],
              shares: dict[int, SavedShare], threshold: int, folder_id: int | None = None) -> Plan:
    """Choose risk reduction per unit of lost utility, then undo redundant edits."""
    if not 0 <= threshold <= 100:
        raise ValueError("Threshold must be between 0 and 100")
    before = population.compare(person_id, current, shares, folder_id)
    proposed = current.copy()
    risk = before.cumulative
    groups: dict[tuple[str, str, str], list[int]] = {}
    for i, item in enumerate(current):
        if item.action != "redact":
            groups.setdefault((item.kind, item.value.casefold(), item.action), []).append(i)

    def evaluate(items: list[Entity]) -> Risk:
        return population.compare(person_id, items, shares, folder_id).cumulative

    edits = []
    possible = before.previous.score <= threshold
    while possible and risk.score > threshold:
        best = None
        for indices in groups.values():
            item = proposed[indices[0]]
            if item.action == "redact":
                continue
            replacement = generalise(item) if item.action == "keep" else None
            for action in (["generalise", "redact"] if replacement else ["redact"]):
                trial = proposed.copy()
                for i in indices:
                    trial[i] = proposed[i].model_copy(update={
                        "action": action, "replacement": replacement if action == "generalise" else None})
                result = evaluate(trial)
                cost = len(indices) * (LOSS[action] - LOSS[item.action])
                # Prefer one sufficient edit. On a plateau, keep making progress
                # until tied high-risk fields have all been handled.
                gain = risk.score - result.score
                rank = (result.score <= threshold, -cost if result.score <= threshold else gain / cost,
                        result.k, -cost)
                if best is None or rank > best[0]:
                    best = (rank, trial, result, indices)
        if best is None:
            break
        _, trial, risk, indices = best
        edits.append((indices, proposed))
        proposed = trial

    for indices, previous in reversed(edits):
        trial = proposed.copy()
        for i in indices:
            trial[i] = previous[i]
        restored = evaluate(trial)
        if restored.score <= threshold:
            proposed, risk = trial, restored

    changed = [i for i, item in enumerate(proposed) if item != current[i]]
    loss = sum(LOSS[e.action] for e in proposed)
    return Plan(before=before, after=risk, proposed=proposed, changed=changed,
                utility=round(100 * (1 - loss / max(1, len(proposed))), 1),
                threshold_met=risk.score <= threshold,
                explanation="Greedy estimate. Generalising costs 35% of a field, hiding costs 100%."
                if possible else "Earlier disclosures alone exceed the threshold. Withhold this document.")
