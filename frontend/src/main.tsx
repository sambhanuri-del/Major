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
  Play,
  Upload,
  X,
  LoaderCircle,
} from "lucide-react";
import "@fontsource-variable/inter";
import "./style.css";
import { api, Audit, Draft, Ledger, Plan } from "./lib/api";
import { Mark } from "./components/Mark";
import { Dashboard } from "./pages/Dashboard";
import { Review } from "./pages/Review";
import { Records, Graph } from "./pages/Records";

const names = [
  "Dashboard",
  "Upload & Analyse",
  "Review",
  "Mosaic Graph",
  "Ledger",
  "Reports",
];
const icons = [
  LayoutDashboard,
  CloudUpload,
  ScanSearch,
  Network,
  BookOpen,
  Files,
];
const steps = ["Extracting", "Detecting", "Linking", "Scoring", "Recommending"];
function App() {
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
  async function start(file?: File) {
    if (busy) return;
    setBusy(file?.name || "Preparing demo case");
    setStep(0);
    const timer = setInterval(() => setStep((s) => Math.min(4, s + 1)), 650);
    try {
      let d: Draft, p: Plan;
      if (file) {
        const form = new FormData();
        form.append("file", file);
        d = await api(
          "analyse" +
            (person ? "?person_id=" + encodeURIComponent(person) : ""),
          form,
        );
        p = await api("drafts/" + d.id + "/review", { actions: d.actions });
      } else {
        const demo = await api<{ draft: Draft; plan: Plan }>("demo", {});
        d = demo.draft;
        p = demo.plan;
      }
      setDraft(d);
      setPlan(p);
      setPerson("");
      go(2);
      notify(
        file
          ? "Analysis complete"
          : "Demo ready · Two letters recorded. Review the bill.",
      );
      await refresh();
    } catch (e) {
      notify(String(e));
    } finally {
      clearInterval(timer);
      setBusy("");
    }
  }
  const demo = (
    <button className="secondary" onClick={() => start()}>
      <Play size={16} />
      Load Demo Case
    </button>
  );
  const upload = (
    <button className="primary" onClick={() => go(1)}>
      <Upload size={16} />
      Upload document
    </button>
  );
  const subjects = new Map<string, string>();
  for (const s of Object.values(ledger))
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
              onClick={() => go(i)}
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
            <Dashboard {...{ ledger, events, ready, upload, demo }} />
          )}
          {page === 1 && (
            <section className="card centered">
              <h2>Analyse a document</h2>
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
              <div className="row justify-center mt-6">{demo}</div>
            </section>
          )}
          {page === 2 &&
            (draft && plan ? (
              <Review
                key={draft.id}
                {...{ draft, plan, notify }}
                done={() => {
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
                  {demo}
                </div>
              </section>
            ))}
          {page === 3 && <Graph notify={notify} />}
          {page >= 4 && <Records ledger={ledger} reports={page === 5} />}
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
