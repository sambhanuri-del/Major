"""HTTP boundary. Nothing in the frontend imports the backend or opens SQLite."""
import os
from datetime import datetime
from html import escape
from pathlib import Path

import requests
import streamlit as st

ROOT = Path(__file__).resolve().parent
BASE = os.getenv("MOSAIC_API", "http://127.0.0.1:8000").rstrip("/") + "/api/"
state = st.session_state


class ApiError(Exception):
    pass


def fetch(path, data=None, *, files=None, params=None, binary=False):
    try:
        with requests.Session() as session:
            session.trust_env = False
            response = session.request("POST" if data is not None or files else "GET",
                                       BASE + path, json=data, files=files, params=params,
                                       timeout=(5, 240), allow_redirects=False)
    except requests.Timeout as exc:
        raise ApiError("Request timed out. Check the folder before trying again.") from exc
    except requests.RequestException as exc:
        raise ApiError("Cannot reach the local FastAPI service. Check the launcher.") from exc
    if response.status_code != 200:
        try:
            reason = response.json()["detail"]
        except (ValueError, KeyError):
            reason = f"Local service returned HTTP {response.status_code}"
        raise ApiError(str(reason))
    return response.content if binary else response.json()


def go(page, folder=None, draft=None):
    state.page = page
    if folder is not None:
        state.folder = folder
    if draft:
        state.draft = draft


def stamp(value):
    return datetime.fromisoformat(value).astimezone().strftime("%d %b %Y · %H:%M")


def safe(value):
    return escape(str(value))


def tone(score, threshold=32):
    return "#f56882" if score >= 70 else "#eba534" if score > threshold else "#12b69e"


def folder_select(folders, required=False):
    options = {0: "Choose a folder" if required else "All folders"}
    options.update({f["id"]: f"{f['name']} · #{f['id']}" for f in folders})
    current = state.folder if state.folder in options else 0
    selected = st.selectbox("Folder", list(options), index=list(options).index(current),
                            format_func=options.get, key="filter_"+state.page)
    state.folder = selected
    return selected


def download(path, filename, label, key):
    # Fetch only on request. Listing the ledger must not log false downloads.
    st.download_button(label, lambda: fetch(path, binary=True), filename,
                       icon=":material/download:", key="save"+key, on_click="ignore")
