"""Launch the two isolated environments and reuse a running MosaicGuard API."""
import subprocess
from pathlib import Path
import os
import sys
import time
import urllib.request
import json

UI = Path(__file__).resolve().parent
BACKEND = UI.parent/"backend"
PYTHON = BACKEND/".venv"/("Scripts/python.exe" if os.name=="nt" else "bin/python")
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def available():
    try:
        with opener.open("http://127.0.0.1:8000/openapi.json",timeout=2) as response:
            spec = json.load(response)
            if spec["info"]["title"]!="MosaicGuard" or "/api/folders" not in spec["paths"]:
                raise RuntimeError("A different service is using port 8000.")
            return True
    except urllib.error.URLError:
        return False


URL = "http://127.0.0.1:8501"


def ui_ready():
    try:
        with opener.open(URL + "/_stcore/health", timeout=2) as response:
            if response.read(64).strip() != b"ok":
                raise RuntimeError("Another service is using port 8501.")
            return True
    except urllib.error.HTTPError as error:
        raise RuntimeError("Another service is using port 8501.") from error
    except urllib.error.URLError:
        return False


def main(frontend=sys.executable, open_browser=None):
    child = None
    ui = None
    try:
        if not available():
            child = subprocess.Popen([str(PYTHON),"-m","uvicorn","app.main:app",
                                      "--host","127.0.0.1","--port","8000"],cwd=BACKEND)
            for _ in range(90):
                if child.poll() is not None:
                    raise RuntimeError("Backend startup failed. Check the logs above.")
                if available():
                    break
                time.sleep(1)
            else:
                raise RuntimeError("Timed out waiting for FastAPI.")
        if not ui_ready():
            ui = subprocess.Popen([str(frontend), "-m", "streamlit", "run", "app.py"],
                                  cwd=UI, env={**os.environ,"MOSAIC_API":"http://127.0.0.1:8000"})
            for _ in range(90):
                if ui.poll() is not None:
                    raise RuntimeError("Streamlit startup failed. Check the logs above.")
                if ui_ready():
                    break
                time.sleep(0.5)
            else:
                raise RuntimeError("Timed out waiting for Streamlit.")
        print(f"MosaicGuard is ready at {URL}", flush=True)
        if open_browser and not open_browser(URL):
            print("Open the link above in your browser.")
        if ui is None and child is None:
            return 0
        print("Press Ctrl+C to stop services started by this run.", flush=True)
        return (ui or child).wait()
    except KeyboardInterrupt:
        return 0
    finally:
        for process in (ui, child):
            if process and process.poll() is None:
                process.terminate()
                process.wait()


if __name__ == "__main__":
    sys.exit(main())
