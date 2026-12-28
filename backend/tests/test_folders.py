from pathlib import Path
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings


def test_folder_isolation_and_monotonicity(tmp_path: Path) -> None:
    app = create_app(Settings(data_dir=tmp_path, population_size=20000, seed=42))
    with TestClient(app) as client:
        def create(name):
            return client.post("/api/folders", json=dict(name=name, purpose="Review",
                               recipient_type="Other", threshold=100)).json()["id"]

        def upload(fid, field):
            raw = f"Name: Ravi Kumar Reddy\n{field}".encode()
            return client.post(f"/api/folders/{fid}/documents", files={"file": ("upload.txt", raw)}).json()

        def save(draft):
            response = client.post("/api/drafts/"+draft["id"]+"/share",
                json={"actions":draft["actions"], "recipient":"Reviewer"})
            assert response.is_success, response.text

        a, b = create("A"), create("B")
        first = upload(b, "PIN: 500081")
        save(first)
        original = client.get(f"/folders/{b}").json()
        age = upload(a, "Age: 34")
        assert first["link"]["person_id"] != age["link"]["person_id"]
        save(age)
        job = upload(a, "Occupation: Accountant")
        assert job["link"]["person_id"] == age["link"]["person_id"]
        path = "/api/drafts/"+job["id"]+"/review"
        combined = client.post(path, json=dict(actions=job["actions"], include_other_folders=True)).json()
        assert combined["warnings"] == ["B"]
        assert combined["before"]["cumulative"]["score"] == 92
        assert client.post(path,json=dict(actions=job["actions"])).json()["before"]["cumulative"]["score"] == 32
        save(job)
        save(upload(a,"PIN: 500081"))
        assert original == client.get(f"/folders/{b}").json()
        timeline = client.get(f"/folders/{a}/risk-timeline").json()
        for key in ("upload","saved"):
            scores = [row[key] for row in timeline]
            assert scores == sorted(scores) == [25,32,92]
        assert len(client.get(f"/api/ledger?folder_id={b}").json()) == 1
        assert client.get(f"/folders/{a}/report").content.startswith(b"%PDF")
        assert len(client.get(f"/folders/{b}/graph").json()["nodes"]) == 3
        assert client.post("/api/demo").status_code in (404,405)
