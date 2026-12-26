# MosaicGuard
**Share documents. Not identities.**

A local teaching project for exploring how several individually innocuous disclosures can identify one fictional person. The dashboard counts saved disclosures, including synthetic demos. No document is transmitted to a recipient.

## Running the prepared Windows workspace

After stopping any existing server on port 8000, double-click **Start-MosaicGuard.cmd** from the project folder. Wait for Uvicorn to report startup complete and open [MosaicGuard](http://127.0.0.1:8000/). Press Ctrl+C to stop it. Use one backend worker because pending drafts are in memory. The built React app is served by FastAPI when frontend/dist exists at startup.

## Fresh installation

Install Python 3.11, Node.js 22.12+ or 24, npm and Tesseract OCR with English trained data. On Windows the OCR package used for testing was UB-Mannheim.TesseractOCR. Confirm that tesseract --list-langs includes eng. If it isn't on PATH, the application checks C:/Program Files/Tesseract-OCR/tesseract.exe. For other locations copy backend/.env.example to backend/.env and set MOSAIC_TESSERACT_CMD.

Run from the project root in PowerShell. Initial setup downloads dependencies and the English spaCy model. After installation the application and document processing work locally without internet. The optional Swagger UI may request CDN assets. The schema is also available locally at /openapi.json.

~~~powershell
Set-Location backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
Set-Location ../frontend
npm.cmd ci
npm.cmd run build
Set-Location ..
.\Start-MosaicGuard.cmd
~~~

For Linux or macOS use python3.11 -m venv .venv, .venv/bin/python and npm instead of the Windows commands. After building, run the following from backend.

~~~sh
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
~~~

For frontend development keep the API running and run npm run dev -- --host 127.0.0.1 from frontend. Open http://127.0.0.1:5173. Vite proxies /api and /health to port 8000. Rebuild and restart the backend after frontend changes for single-server use. [Health](http://127.0.0.1:8000/health) should show 20,000 synthetic residents. [API reference](http://127.0.0.1:8000/docs) lists request bodies.

On first run SQLite and a local Fernet key are created under backend/data. Protect and back up the key separately. For external key management configure MOSAIC_FERNET_KEY before initialization. Losing the key prevents decryption. Changing population settings requires a different MOSAIC_DATA_DIR. For a clean classroom demonstration point it at a new empty folder before starting. Never distribute the data directory, .env, or downloaded private documents.

## Architecture

~~~mermaid
flowchart TD
    UI[React and TypeScript] --> API[FastAPI review workflow]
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

The first run samples ages 18–75, six cities with three PINs each, seven occupations and 30 synthetic employers. The server builds sets of resident IDs for supported attributes. Each disclosure adds constraints by intersecting those sets. For positive matching count k with modelled filters the illustrative score is round(92 / (1 + 0.55 × ln(k))). Without a modelled filter this component is zero. An empty intersection triggers 100 as a caution signal. Other warning scores can raise the result. A direct identifier can force 100. Redacted values are excluded and generalised values use their released representation.

The recommender tests changes to the current document only. It prefers a sufficient low-cost edit, otherwise it ranks score reduction per utility loss. It then tries to restore redundant edits. Each field starts with equal value. Generalisation costs 35%, pseudonymisation 50% and redaction 100%. Utility describes detected fields, not the whole document. With both bill findings hidden the demo shows 0% field utility while the payment message remains readable.

## Five-minute demonstration

| Time | Action and talking point |
|---|---|
| 0:00–0:40 | Open Dashboard. Ask whether hiding a name is enough if different organisations receive related documents. Explain the synthetic population and local-only run. |
| 0:40–1:25 | Click Load Demo Case once. Two generated letters are saved automatically. The hospital letter releases age 34 and the job reference releases occupation Accountant. Both hide the name. The bill is still a draft. |
| 1:25–2:15 | In Review point out the name variants and highlighted PIN. Expand Why this score. The PIN alone scores 19. Earlier age and occupation match 59 people and score 28. Adding PIN 500081 leaves one match and scores 92. |
| 2:15–3:10 | Leave threshold at 32. Apply the recommendation. The PIN changes from Keep to Redact and cumulative risk falls to 28. Change it back briefly to show live recalculation, then redact it again. Compare Before and After. |
| 3:10–4:00 | Enter Demo reviewer and Classroom demonstration. Select Verify & save locally. Open Reports and download the newest PDF. Point out the decisions, estimated risks, timestamp and output hash. |
| 4:00–4:40 | Search Ledger for utility and download the output. In Mosaic Graph move the timeline through the last three disclosures. Only released attributes appear, so the hidden PIN is absent. |
| 4:40–5:00 | Return to Dashboard. Explain why one synthetic match is evidence of potential uniqueness, not proof of a real identity. Mention OCR errors and human review. |

## Phases 5–7 study notes

### Phase 5 — interface and upload

Run npm run build in frontend and open the app. Toggle the theme. Upload a synthetic TXT containing Name, Age and PIN on separate labelled lines. Check that the review screen lists each field.

1. main.tsx handles navigation, active draft and theme.
2. style.css defines dark and light colours and responsive grids.
3. Mark.tsx draws the shield using small SVG tiles.
4. lib/api.ts defines the server data types and handles failed responses.
5. Dashboard.tsx groups saved entities by type and plots disclosure order.
6. Upload uses multipart form data and displays an animated workflow while the request runs.

**Viva**

- Why TypeScript? It catches mismatched field names and action types during compilation.
- Why use a proxy? The development browser can use relative API paths while Vite forwards them to FastAPI.
- Why separate upload from sharing? Analysing a private draft should not count as releasing its contents.

### Phase 6 — review, graph and records

Run the five-minute case. Test raising and lowering the threshold, searching by recipient, switching preview modes and moving the timeline. Check that an over-threshold release is blocked.

1. Review.tsx scales word boxes by original page dimensions.
2. A short debounce avoids a full risk request on every slider movement.
3. The server recomputes risk and validates choices at save time.
4. Records.tsx displays the ledger and reports using separate download routes.
5. NetworkX supplies subjects, documents and visible attributes to the force graph.
6. The timeline includes only nodes through the selected disclosure and edges whose endpoints exist.

**Viva**

- Why verify on the server? A browser can submit stale or modified choices.
- Why use a graph? A shared subject node connects disclosures that would otherwise look unrelated.
- Why use a stable token? It preserves continuity across releases, although that continuity itself permits linkage.

### Phase 7 — packaging and verification

Run the full pytest suite and production build as shown above. Verify the demo on a fresh data directory before presenting.

1. The Windows launcher starts a single local server for the compiled UI and API.
2. requirements.txt lists backend dependencies and the spaCy model.
3. package-lock.json records the frontend dependency tree used by npm ci.
4. Tests create synthetic documents and temporary databases.
5. The release tests exercise OCR, tampering checks, downloads and restart persistence.
6. The diagram traces a document from extraction to the encrypted record.

**Viva**

- Is the risk score a measured probability? No. It is a monotone teaching heuristic.
- Does greedy optimisation always find the minimum? No. One locally attractive edit can prevent a better combination.
- Does a matching hash certify privacy? No. It checks byte equality with the recorded output.

## Résumé bullets

- Built a local document privacy application with FastAPI, React and TypeScript for PDFs, screenshots and text files.
- Combined Presidio, spaCy, OCR and Indian identifier rules with fuzzy identity matching and a 20,000-record synthetic cohort.
- Implemented utility-aware redaction recommendations, an encrypted SQLite disclosure ledger, interactive graph replay and verified PDF reporting.

## Limitations and responsible use

- Use fictional documents for this educational prototype. No authentication or multi-user isolation is provided. Bind only to loopback. Anyone with local API access can read decrypted ledger data. A key stored beside the database does not protect against theft of the entire directory.
- The app supports one reviewed subject per document. Fuzzy names can merge unrelated people or split one person across records. Unnamed uploads need an existing subject selected to link them. The demo uses a known fictional subject as fallback.
- The sample is not representative of India. Exact counts depend on seed, population size and generator versions. Unsupported values receive heuristic warnings. The score is not a guarantee of anonymity or a formal k-anonymity certification.
- English OCR, regular expressions and the small language model can miss text or misclassify fields. Mixed image and text PDF pages may leave image text undetected. The after check searches for selected original values and can miss partial or misread leaks. Always inspect output visually.
- Exported PDFs are flattened and lose selectable text. JPEG inputs export as PNG. TXT spacing is normalised. Generalising addresses recognises the six modelled cities. Small boxes can make replacement text hard to read.
- Greedy search has no global optimality guarantee and many findings can be slow. An earlier disclosure cannot be undone. Thresholds are inclusive. Reports are review prompts, not legal certification.
- Drafts are held in memory, capped at 12 and lost on restart. Browser refresh loses the selected draft. Upload progress is illustrative. Dashboard statistics count recorded disclosures only. Results include any saved demos.
