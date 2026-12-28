# MosaicGuard
**Share documents. Not identities.**

A local teaching project for exploring how several individually innocuous disclosures can identify one fictional person. The dashboard counts saved disclosures and shows one card per purpose folder. No sample records are added by default. No document is transmitted to a recipient.

## Running the prepared Windows workspace

Open the root **main.py** in VS Code and click **Run Python File**. The launcher uses both project environments, starts missing services and opens the local website automatically. If both services are already running it opens the website and exits. Use Ctrl+C in the original terminal to stop the services.

Double-click **Start-MosaicGuard.cmd** and open [Streamlit](http://127.0.0.1:8501/). The launcher reuses a running MosaicGuard API on port 8000 or starts it from backend/.venv. Keep the launcher open while using the site. Both services bind to the local machine. Stop the launcher with Ctrl+C.

## Fresh installation

Install Python 3.11 and Tesseract OCR with English language data. On Windows Tesseract is detected under C:/Program Files/Tesseract-OCR. For another path set MOSAIC_TESSERACT_CMD in backend/.env. Installation downloads packages and the English spaCy model. Node.js is optional and only needed to rebuild the archived React client.

From the project root in Windows PowerShell run the following once.

~~~powershell
py -3.11 -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
py -3.11 -m venv streamlit_ui/.venv
streamlit_ui/.venv/Scripts/python.exe -m pip install -r streamlit_ui/requirements.txt
.\Start-MosaicGuard.cmd
~~~

On Linux or macOS create both environments with python3.11 -m venv and use bin/python in place of Scripts/python.exe. Run streamlit_ui/.venv/bin/python streamlit_ui/launch.py from the project root.

Run backend/.venv/Scripts/python.exe -m pytest -q from the backend directory using the relative path .venv/Scripts/python.exe. Run streamlit_ui/.venv/Scripts/python.exe streamlit_ui/check.py from the project root to test the UI against an isolated temporary database. Keep Sample-uploads available for this check.

## React backup

The previous client remains in frontend. FastAPI still serves its compiled bundle at http://127.0.0.1:8000/ when frontend/dist exists at startup. To rebuild the backup use npm ci and npm run build inside frontend and restart FastAPI. React-backup.zip contains a standalone copy of the original client, original launcher and README. Both frontends share the same backend. Refresh an open tab to see changes made in the other one. Avoid saving the same draft twice.

[Health](http://127.0.0.1:8000/health) should show 20,000 synthetic residents. [API reference](http://127.0.0.1:8000/docs) lists request bodies.

On first run SQLite and a local Fernet key are created under backend/data. Protect and back up the key separately. For external key management configure MOSAIC_FERNET_KEY before initialization. Losing the key prevents decryption. Changing population settings requires a different MOSAIC_DATA_DIR. For a clean classroom demonstration point it at a new empty folder before starting. Never distribute the data directory, .env, or downloaded private documents.

## Architecture

~~~mermaid
flowchart TD
    UI[Streamlit interface] --> API[FastAPI review workflow]
    API --> OCR[PyMuPDF or Tesseract and Pillow]
    OCR --> Detection[Presidio, spaCy and format rules]
    Detection --> Link[RapidFuzz subject resolution]
    Link --> Risk[Intersect synthetic population matches]
    DB[(SQLite)] -->|Synthetic rows| Risk
    DB -->|Encrypted disclosures| Ledger[Fernet ledger]
    Ledger --> Link
    Ledger --> Risk
    Risk --> Greedy[Greedy utility and risk comparison]
    Greedy --> UI
    UI -->|Reviewer decisions| Render[Redact and rebuild]
    Render --> Verify[Reopen and verify selected values]
    Verify -->|Pass and within threshold| Ledger
    Ledger --> DB
    Ledger --> Graph[NetworkX graph]
    Ledger --> Report[PDF report and SHA-256]
    Graph --> UI
    Report --> UI
~~~

## How the estimate works

The first run samples ages 18–75, six cities with three PINs each, seven occupations and 30 synthetic employers. The server builds sets of resident IDs for supported attributes. Each disclosure adds constraints by intersecting those sets. For positive matching count k with modelled filters the illustrative score is round(92 / (1 + 0.46 × ln(k))). Without a modelled filter this component is zero. An empty intersection triggers 100 as a caution signal. The scale and heuristic warnings were adjusted for the teaching case. An unmodelled quasi-identifier adds a score floor of round(79 × rarity), so an unknown employer raises the minimum to 55. Other warning scores can raise the result. A direct identifier can force 100. Redacted values are excluded and generalised values use their released representation.

The recommender tests changes to the current document only. It prefers a sufficient low-cost edit, otherwise it ranks score reduction per utility loss. It then tries to restore redundant edits. Each field starts with equal value. Generalisation costs 35%, pseudonymisation 50% and redaction 100%. Utility describes detected fields, not the whole document. With both bill findings hidden the demo shows 0% field utility while the payment message remains readable.

## Purpose folders

Open Folders, choose New folder, and enter the name, purpose, recipient type and threshold. A folder must be selected before uploading. Choose Add document on its detail page. Names are preselected for redaction, but the private spelling is used for entity matching. Pseudonyms derive from a random subject ID scoped to the folder. Choose an existing subject before uploading when a name is absent. Check the match before saving.

The upload line records the new person's cumulative risk at ingestion with the initial decisions. Subsequent decisions do not rewrite that snapshot. The saved line shows the highest cumulative risk across people in the folder after each verified save. It cannot decrease as disclosures are added. Different people and intervening redactions can produce a lower estimate at a later upload. For pending files, the chart shows no saved point. Earlier pending files participate using their initial choices. Finish files in order. Use the folder document list to reopen an unfinished upload. Changes to a pending review are not retained until save.

Include other folders in risk check is off by default. In Review it matches names in other folders, shows matching folder names and includes their fields in a temporary estimate. Turning it off restores the local view. Saved history, thresholds, linkage IDs, reports and folder charts remain isolated. Disclosures predating folders are unassigned. Old synthetic demo entries are excluded from the dashboard and global ledger. A folder graph includes pending files and released values. The all-folder graph contains saved disclosures only.

The folder endpoints are available under both /folders and /api/folders. Use POST to create a folder or upload multipart file to /folders/{id}/documents. GET the folder list, a folder by ID, or append /risk-timeline, /graph or /report. GET /api/ledger?folder_id=1 filters saved entries.

## Five-minute demonstration

The website has no demo control. The optional backend/demo.py script uses a temporary database and is run from backend with .\\.venv\\Scripts\\python.exe demo.py. For manual testing, use the three fictional files in Sample-uploads. Use the default 20,000-person population and seed 42.

| Time | Action |
|---|---|
| 0:00–0:45 | Create Health Insurance, set a claim review purpose, choose Insurer and threshold 32. |
| 0:45–1:30 | Upload 01-hospital-letter.pdf. The name is preselected for removal. Keep age 34, enter a recipient and save. Risk is 25. |
| 1:30–2:30 | Return to the folder and add 02-job-reference.pdf. The unmodelled employer brings the upload estimate to 55. Apply the recommendation to remove the employer, then save. Age and occupation remain, scoring 32. |
| 2:30–3:30 | Add 03-utility-bill.png. Age, occupation and PIN together leave one match. Explain the rise to 92 and apply the suggested PIN redaction. Inspect After and save. |
| 3:30–4:30 | Open the folder. Compare the upload series 25, 55, 92 with saved risk 25, 32, 32. Explore the graph and download the folder report. |
| 4:30–5:00 | Explain why redacting the third file cannot reverse previous disclosures. Discuss the synthetic cohort and OCR limitations. |

## Frontend study notes

- **app.py** handles navigation, folders, uploads, the dashboard, searches and downloads.
- **client.py** sends local HTTP requests to FastAPI. The browser session holds widget choices. The backend handles encrypted persistence.
- **design.py** and **style.css** supply the original shield, local Inter font, theme toggle, responsive layout and sidebar.
- **review.py** maps the backend word coordinates to clickable overlays with a small Streamlit browser component. It asks the API for a new estimate when the review changes. PyMuPDF renders the verified PDF preview one page at a time.
- **charts.py** draws Plotly charts and uses the local vis-network assets distributed with PyVis. The graph timeline limits nodes and edges to the selected document step.
- **launch.py** starts Streamlit in its own environment and connects to FastAPI. **check.py** runs the integration test.

Streamlit reruns Python when a control changes. That can make transitions and progress updates feel different from React. Uploading requires clicking Analyse document after choosing a file. The page theme and unsaved field choices belong to the current browser session. Saved documents, pending uploads and compliance reports remain in the backend.

## Résumé bullets

- Built a local document privacy application with FastAPI, Streamlit and Plotly for PDFs, screenshots and text files.
- Combined Presidio, spaCy, OCR and Indian identifier rules with fuzzy identity matching and a 20,000-record synthetic cohort.
- Implemented utility-aware redaction recommendations, an encrypted SQLite disclosure ledger, interactive graph replay and verified PDF reporting.

## Limitations and responsible use

- Use fictional documents for this educational prototype. No authentication or multi-user isolation is provided. Bind only to loopback. Anyone with local API access can read decrypted ledger data. A key stored beside the database does not protect against theft of the entire directory.
- The app supports one reviewed subject per document. Fuzzy names can merge unrelated people or split one person across records. Unnamed uploads need an existing subject selected to link them. Name matching is approximate.
- The sample is not representative of India. Exact counts depend on seed, population size and generator versions. Unsupported values receive heuristic warnings. The score is not a guarantee of anonymity or a formal k-anonymity certification.
- English OCR, regular expressions and the small language model can miss text or misclassify fields. Mixed image and text PDF pages may leave image text undetected. The after check searches for selected original values and can miss partial or misread leaks. Always inspect output visually.
- Exported PDFs are flattened and lose selectable text. JPEG inputs export as PNG. TXT spacing is normalised. Generalising addresses recognises the six modelled cities. Small boxes can make replacement text hard to read.
- Greedy search has no global optimality guarantee and many findings can be slow. An earlier disclosure cannot be undone. Thresholds are inclusive. Reports are review prompts, not legal certification.
- Pending uploads are encrypted in the local database and remain until saved. Refreshing the browser resets unsaved review choices. Upload progress is illustrative. Dashboard statistics count recorded disclosures only. The optional script runs outside your workspace.
