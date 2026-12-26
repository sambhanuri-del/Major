"""Linkage, disclosure boundaries and recommendation regression cases."""
from pathlib import Path
from itertools import permutations
import pytest

from app.config import Settings
from app.database import initialize
from app.schemas.ledger import Entity, Share
from app.services.ledger_service import record_share, history
from app.services.entity_service import resolve, similarity, mosaic_graph
from app.services.risk_service import Population
from app.services.recommender_service import recommend, generalise


def field(kind: str, value: str, person: str = "p") -> Entity:
    return Entity(kind=kind, value=value, action="keep", person_id=person)


@pytest.fixture(scope="module")
def population(tmp_path_factory: pytest.TempPathFactory) -> Population:
    db = initialize(Settings(data_dir=tmp_path_factory.mktemp("cohort"), seed=42, population_size=20000))
    result = Population(db)
    db.engine.dispose()
    return result


@pytest.mark.parametrize("alias", ["R. K. Reddy", "Reddy, Ravi", "Ravi Kumar Reddi", "Ravii Kumar Reddy"])
def test_names(alias: str) -> None:
    assert similarity("Ravi Kumar Reddy", alias) >= .85


def test_conflicts() -> None:
    for name in ("Reddy", "Raj Kumar Reddy", "Ravi S Reddy", "Ravi Kumar Rao"):
        assert similarity("Ravi Kumar Reddy", name) < .85


def test_monotone(population: Population) -> None:
    items = [field("AGE", "34"), field("PIN", "500081"), field("JOB_TITLE", "Accountant"),
             field("HOSPITAL", "Example Hospital"), field("EMAIL", "test@example.org")]
    for sequence in permutations(items):
        risks = [population.score(sequence[:i]) for i in range(6)]
        assert all(a.score <= b.score and a.k >= b.k for a, b in zip(risks, risks[1:]))
        assert risks[-1].score == 100


def test_ledger_scenario(population: Population, tmp_path: Path) -> None:
    db = initialize(Settings(data_dir=tmp_path, population_size=50))
    name = field("PERSON", "Ravi Kumar Reddy")
    name.action = "redact"
    for item in (field("AGE", "34"), field("JOB_TITLE", "Accountant")):
        record_share(db, Share(filename="case.pdf", recipient="review", purpose="testing",
                               output_sha256="a"*64, entities=[name, item]))
    shares = history(db)
    assert resolve("R. K. Reddy", shares).person_id == "p"
    graph = mosaic_graph(shares)
    assert graph.has_edge("person:p", "doc:2")
    assert "Ravi" not in str(list(graph.nodes(data=True)))
    current = [field("PIN", "500081")]
    plan = recommend(population, "p", current, shares, 32)
    assert plan.before.document.score < 30
    assert plan.before.cumulative.k == 1 and plan.before.cumulative.score == 92
    assert plan.threshold_met and plan.changed == [0]
    assert plan.after.score <= 32
    assert current[0].action == "keep"
    blocked = recommend(population, "p", current, shares, 5)
    assert not blocked.threshold_met and not blocked.changed
    assert population.compare("other", [], shares).cumulative.score == 0
    second = field("PERSON", "Raj Kumar Reddy", "other")
    shares[1].entities.append(second)
    assert not resolve("R. K. Reddy", shares).matched
    db.engine.dispose()


def test_repeated_and_tied(population: Population) -> None:
    email = field("EMAIL", "a@example.org")
    items = [email, email, field("PAN", "ABCDE1234F"), field("AGE", "34")]
    plan = recommend(population, "p", items, {}, 30)
    assert plan.changed == [0, 1, 2]
    assert plan.threshold_met and plan.utility == 25


def test_generalisation(population: Population) -> None:
    assert generalise(field("DOB", "23/05/1992")) == "1992"
    assert generalise(field("ADDRESS", "22 Road, Pune")) == "Pune"
    assert generalise(field("PIN", "500081")) == "500***"
    age = field("AGE", "34")
    plan = recommend(population, "p", [age], {}, 19)
    assert plan.proposed[0].replacement == "30-40"
    assert plan.utility == 65 and plan.after.k > plan.before.cumulative.k
    assert recommend(population, "p", [age], {}, 100).changed == []
    with pytest.raises(ValueError):
        recommend(population, "p", [age], {}, -1)


def test_unsupported_and_inconsistent(population: Population) -> None:
    unsupported = population.score([field("EMPLOYER", "Unknown firm")])
    assert unsupported.k == 20000 and "heuristic" in unsupported.explanation
    impossible = population.score([field("AGE", "34"), field("AGE", "35")])
    assert impossible.k == 0 and impossible.score == 100
