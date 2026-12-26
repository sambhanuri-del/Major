"""Reproducible teaching data, not census statistics."""
from collections.abc import Iterator
from faker import Faker

# Keep each PIN tied to a city. Shared employers allow non-unique matches.
CITIES = {
    "Hyderabad": ("500001", "500032", "500081"),
    "Bengaluru": ("560001", "560034", "560066"),
    "Mumbai": ("400001", "400050", "400076"),
    "Chennai": ("600001", "600020", "600042"),
    "Delhi": ("110001", "110016", "110019"),
    "Pune": ("411001", "411004", "411045"),
}
JOBS = ("Teacher", "Engineer", "Nurse", "Accountant", "Analyst", "Manager", "Clerk")


def generate(size: int, seed: int) -> Iterator[dict[str, str | int]]:
    """Sample with replacement so combinations can match several people."""
    fake = Faker("en_IN")
    fake.seed_instance(seed)
    employers = [fake.unique.company() for _ in range(30)]
    for _ in range(size):
        city = fake.random_element(tuple(CITIES))
        yield dict(age=fake.random_int(18, 75), city=city,
                   pin=fake.random_element(CITIES[city]),
                   occupation=fake.random_element(JOBS),
                   employer=fake.random_element(employers))
