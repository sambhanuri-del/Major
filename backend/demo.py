"""Run the teaching case in a temporary database without touching the website."""
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
from app.services.demo_service import documents


def run() -> None:
    with TemporaryDirectory() as directory:
        settings = Settings(data_dir=Path(directory), population_size=20000, seed=42)
        with TestClient(create_app(settings)) as client:
            folder = client.post("/api/folders", json=dict(name="Health Insurance",
                purpose="Claim review", recipient_type="Insurer", threshold=32)).raise_for_status().json()
            base = f"/api/folders/{folder['id']}"
            for name, content in documents():
                draft = client.post(base+"/documents", files={"file":(name,content)}).raise_for_status().json()
                plan = draft["plan"]
                actions = [e["action"] for e in plan["proposed"]]
                client.post(f"/api/drafts/{draft['id']}/share",
                    json=dict(actions=actions, recipient="Insurer")).raise_for_status()
            for point in client.get(base+"/risk-timeline").raise_for_status().json():
                print(point["filename"], "at upload", point["upload"], "saved", point["saved"])


if __name__ == "__main__":
    run()
