import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { motion } from "framer-motion";
import {
  LayoutDashboard,
  CloudUpload,
  ScanSearch,
  Network,
  BookOpen,
  Files,
  Sun,
  Moon,
  LockKeyhole,
  Menu,
  FolderClosed,
  Upload,
  X,
  LoaderCircle,
} from "lucide-react";
import "@fontsource-variable/inter";
import "./style.css";
import { api, Audit, Draft, Ledger, Plan, Folder } from "./lib/api";
import { Mark } from "./components/Mark";
import { Dashboard } from "./pages/Dashboard";
import { Review } from "./pages/Review";
import { Records, Graph } from "./pages/Records";

import { Folders, FolderCards } from "./pages/Folders";
const names = [
  "Dashboard",
  "Upload & Analyse",
  "Review",
  "Mosaic Graph",
  "Ledger",
  "Reports",
  "Folders",
];
const icons = [
  LayoutDashboard,
  CloudUpload,
  ScanSearch,
  Network,
  BookOpen,
  Files,
  FolderClosed,
];
const steps = ["Extracting", "Detecting", "Linking", "Scoring", "Recommending"];
function App() {
  const [folders, setFolders] = useState<Folder[]>([]),
    [selected, select] = useState(0);
  const choose = (id: number) => {
    select(id);
    setPerson("");
  };
  const open = (id: number) => {
    choose(id);
    go(6);
  };
  async function resume(key: string) {
    try {
      const d = await api<Draft>("drafts/" + key);
      const p = await api<Plan>("drafts/" + key + "/review", {
        actions: d.actions,
      });
      setDraft(d);
      setPlan(p);
      go(2);
    } catch (e) {
      notify(String(e));
    }
  }
  const [page, setPage] = useState(0),
    [drawer, setDrawer] = useState(false),
    [light, setLight] = useState(localStorage.theme === "light");
  const [ledger, setLedger] = useState<Ledger>({}),
    [events, setEvents] = useState<Audit[]>([]),
    [ready, setReady] = useState(false);
  const [draft, setDraft] = useState<Draft>(),
    [plan, setPlan] = useState<Plan>(),
    [toast, notify] = useState(""),
    [busy, setBusy] = useState(""),
    [step, setStep] = useState(0),
    [person, setPerson] = useState("");
  const go = (i: number) => {
    setPage(i);
    setDrawer(false);
    window.scrollTo(0, 0);
  };
  async function refresh() {
    try {
      setFolders(await api("folders"));
      setLedger(await api("ledger"));
      setEvents(await api("audit"));
      setReady(true);
    } catch {
      notify("Cannot reach the local backend. Start FastAPI and refresh.");
    }
  }
  useEffect(() => {
    refresh();
  }, []);
  useEffect(() => {
    if (toast) {
      const t = setTimeout(() => notify(""), 5500);
      return () => clearTimeout(t);
    }
  }, [toast]);
  useEffect(() => {
    localStorage.theme = light ? "light" : "dark";
    document.documentElement.classList.toggle("light", light);
  }, [light]);
  async function start(file: File) {
    if (busy) return;
    if (!selected) return notify("Choose a folder first");
    setBusy(file.name);
    setStep(0);
    const timer = setInterval(() => setStep((s) => Math.min(4, s + 1)), 650);
    try {
      const form = new FormData();
      form.append("file", file);
      const d = await api<Draft & { plan: Plan }>(
        "folders/" +
          selected +
          "/documents" +
          (person ? "?person_id=" + encodeURIComponent(person) : ""),
        form,
      );
      const p = d.plan;
      setDraft(d);
      setPlan(p);
      setPerson("");
      go(2);
      notify("Analysis complete");
      await refresh();
    } catch (e) {
      notify(String(e));
    } finally {
      clearInterval(timer);
      setBusy("");
    }
  }
  const manage = (
    <button className="secondary" onClick={() => open(0)}>
      <FolderClosed size={16} />
      Folders
    </button>
  );
  const filter = (
    <label className="row">
      Folder{" "}
      <select
        aria-label="Folder"
        value={selected}
        onChange={(e) => choose(+e.target.value)}
      >
        <option value="">
          {page === 1 ? "Choose a folder" : "All folders"}
        </option>
        {folders.map((f) => (
          <option key={f.id} value={f.id}>
            {f.name}
          </option>
        ))}
      </select>
    </label>
  );
  const scoped = Object.fromEntries(
    Object.entries(ledger).filter(
      ([, s]) => !selected || s.folder_id === selected,
    ),
  );
  const upload = (
    <button className="primary" onClick={() => go(1)}>
      <Upload size={16} />
      Upload document
    </button>
  );
  const subjects = new Map<string, string>();
  for (const s of Object.values(scoped))
    for (const e of s.entities)
      if (e.person_id && !e.person_id.startsWith("demo-"))
        subjects.set(
          e.person_id,
          (e.kind === "PERSON" ? e.value : subjects.get(e.person_id)) ||
            s.filename,
        );
  return (
    <>
      {drawer && (
        <button
          aria-label="Close menu"
          className="veil"
          onClick={() => setDrawer(false)}
        />
      )}
      <aside className={drawer ? "open" : ""}>
        <div className="wordmark">
          <Mark />
          Mosaic<span>Guard</span>
        </div>
        <small>Workspace</small>
        {names.map((n, i) => {
          const Icon = icons[i];
          return (
            <button
              key={n}
              className={page === i ? "active" : ""}
              onClick={() => (i === 6 ? open(0) : go(i))}
            >
              <Icon size={19} />
              {n}
              {i === 2 && draft && <i />}
            </button>
          );
        })}
        <div className="local">
          <LockKeyhole size={18} />
          Local only<p>Documents stay on this device.</p>
        </div>
      </aside>
      <main>
        <header>
          <button
            className="mobile"
            aria-label="Open menu"
            onClick={() => setDrawer(true)}
          >
            <Menu />
          </button>
          <h1>{names[page]}</h1>
          <span className="status">
            <i />
            {ready ? "Local workspace" : "Connecting"}
          </span>
          <button
            title="Toggle theme"
            className="icon"
            onClick={() => setLight(!light)}
          >
            {light ? <Moon /> : <Sun />}
          </button>
        </header>
        <motion.div
          className="workspace"
          key={page}
          initial={{ opacity: 0, y: 7 }}
          animate={{ opacity: 1, y: 0 }}
        >
          {page === 0 && (
            <Dashboard
              {...{
                ledger,
                events: events.filter((e) => e.folder_id),
                ready,
                upload,
                manage,
              }}
              cards={<FolderCards folders={folders} open={open} />}
            />
          )}
          {page === 1 && (
            <section className="card centered">
              <h2>Analyse a document</h2>
              {filter}
              <p>
                Review one person at a time. Uploading does not create a
                disclosure.
              </p>
              <label
                className="drop"
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  if (e.dataTransfer.files[0]) start(e.dataTransfer.files[0]);
                }}
              >
                <CloudUpload size={52} />
                <strong>Drop a file here or browse</strong>
                <p>PDF, PNG, JPG or TXT · Up to 10 MB by default</p>
                <input
                  className="sr-only"
                  type="file"
                  disabled={!selected}
                  accept=".pdf,.jpg,.jpeg,.png,.txt"
                  onChange={(e) => {
                    if (e.target.files?.[0]) start(e.target.files[0]);
                    e.target.value = "";
                  }}
                />
              </label>
              <label>
                Subject for this upload{" "}
                <select
                  value={person}
                  onChange={(e) => setPerson(e.target.value)}
                >
                  <option value="">Match by name automatically</option>
                  {[...subjects].map(([id, n]) => (
                    <option key={id} value={id}>
                      {n} · {id.slice(0, 6)}
                    </option>
                  ))}
                </select>
              </label>
              <div className="row justify-center mt-6">{manage}</div>
            </section>
          )}
          {page === 2 &&
            (draft && plan ? (
              <Review
                key={draft.id}
                {...{ draft, plan, notify }}
                done={() => {
                  choose(draft.folder_id);
                  setDraft(undefined);
                  refresh();
                  go(5);
                }}
              />
            ) : (
              <section className="card centered">
                <ScanSearch size={44} />
                <h2>No document in review</h2>
                <div className="row justify-center">
                  {upload}
                  {manage}
                </div>
              </section>
            ))}
          {[3, 4, 5].includes(page) && filter}
          {page === 3 && (
            <Graph key={selected} folder={selected} notify={notify} />
          )}
          {(page === 4 || page === 5) && (
            <Records ledger={scoped} reports={page === 5} />
          )}
          {page === 6 && (
            <Folders
              {...{ folders, selected, open, refresh, notify, resume }}
              upload={() => go(1)}
            />
          )}
          <footer>
            Risk scores are estimates from a synthetic population. They cannot
            guarantee anonymity.
          </footer>
        </motion.div>
      </main>
      {toast && (
        <button className="toast" role="status" onClick={() => notify("")}>
          {toast}
          <X size={17} />
        </button>
      )}
      {busy && (
        <div className="overlay">
          <section className="card centered" role="status">
            <LoaderCircle className="animate-spin" />
            <h2>{busy}</h2>
            <p>Analysis workflow</p>
            <div className="row">
              {steps.map((s, i) => (
                <span
                  key={s}
                  style={{ color: i <= step ? "var(--mint)" : "var(--muted)" }}
                >
                  {s}
                </span>
              ))}
            </div>
          </section>
        </div>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
