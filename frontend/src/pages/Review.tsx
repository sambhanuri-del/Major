import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { ChevronLeft, ChevronRight, ShieldCheck, Check } from "lucide-react";
import { api, fetchLocal, Action, Draft, Plan, label, tone } from "../lib/api";

export function Review({
  draft,
  plan,
  notify,
  done,
}: {
  draft: Draft;
  plan: Plan;
  notify: (s: string) => void;
  done: () => void;
}) {
  const [actions, setActions] = useState(draft.actions),
    [threshold, setThreshold] = useState(draft.folder.threshold),
    [cross, setCross] = useState(false),
    [result, setResult] = useState(plan);
  const [page, setPage] = useState(0),
    [focus, setFocus] = useState(-1),
    [preview, setPreview] = useState(""),
    [working, setWorking] = useState(false);
  const [pending, setPending] = useState(false),
    [error, setError] = useState("");
  const [recipient, setRecipient] = useState(""),
    [purpose] = useState(draft.folder.purpose);
  const path = "drafts/" + draft.id,
    p = draft.analysis.pages[page],
    fields = draft.analysis.findings;
  const score = result.before.cumulative.score,
    txt = draft.filename.toLowerCase().endsWith(".txt"),
    pdf = draft.filename.toLowerCase().endsWith(".pdf");
  const body = { actions, threshold, include_other_folders: cross };
  useEffect(() => {
    let active = true;
    setPreview("");
    setPending(true);
    setError("");
    const timer = setTimeout(
      () =>
        api<Plan>(path + "/review", {
          actions,
          threshold,
          include_other_folders: cross,
        })
          .then((r) => {
            if (active) setResult(r);
          })
          .catch((e) => {
            if (active) setError(String(e));
          })
          .finally(() => {
            if (active) setPending(false);
          }),
      220,
    );
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [actions, threshold, cross]);
  useEffect(
    () => () => {
      if (preview) URL.revokeObjectURL(preview);
    },
    [preview],
  );
  async function run(share: boolean) {
    setWorking(true);
    try {
      if (share) {
        await api(path + "/share", { ...body, recipient, purpose });
        notify("Verified output and report saved locally");
        done();
      } else {
        const blob = await (await fetchLocal(path + "/preview", body)).blob();
        setPreview(URL.createObjectURL(blob));
        notify("Selected original values checked");
      }
    } catch (e) {
      notify(String(e));
    } finally {
      setWorking(false);
    }
  }
  function change(i: number, a: Action) {
    setActions(actions.map((prev, j) => (j === i ? a : prev)));
    setPage(fields[i].page);
    setFocus(i);
  }
  const color = (i: number) =>
    actions[i] === "generalise"
      ? "#368afe"
      : fields[i].rarity && fields[i].kind !== "DOB"
        ? "#ec9b08"
        : "#ee405b";
  return (
    <>
      <div className="row spread">
        <h2>{draft.filename}</h2>
        <span title={draft.link.reason}>
          {draft.link.matched
            ? "Linked · " +
              Math.round(draft.link.confidence * 100) +
              "% confidence"
            : draft.link.reason}
        </span>
      </div>
      <div className="review">
        <section className="card viewer">
          <div className="row spread">
            <div className="row">
              <button
                className={!preview ? "active" : ""}
                onClick={() => setPreview("")}
              >
                Before
              </button>
              <button
                disabled={working || pending || !!error}
                className={preview ? "active" : ""}
                onClick={() => run(false)}
              >
                {working ? "Checking…" : "After"}
              </button>
            </div>
            {!preview && (
              <div className="row">
                <button
                  aria-label="Previous page"
                  disabled={!page}
                  onClick={() => setPage(page - 1)}
                >
                  <ChevronLeft />
                </button>
                {page + 1} / {draft.analysis.pages.length}
                <button
                  aria-label="Next page"
                  disabled={page + 1 === draft.analysis.pages.length}
                  onClick={() => setPage(page + 1)}
                >
                  <ChevronRight />
                </button>
              </div>
            )}
          </div>
          <div className="paper">
            {preview ? (
              pdf || txt ? (
                <iframe title="Verified output" src={preview} />
              ) : (
                <img alt="Protected image" src={preview} />
              )
            ) : (
              <div
                className="sheet"
                style={{
                  aspectRatio: p.width + "/" + p.height,
                  minWidth: txt ? p.width : 0,
                }}
              >
                {txt ? (
                  <svg viewBox={`0 0 ${p.width} ${p.height}`}>
                    {p.words.map((w, i) => (
                      <text
                        key={i}
                        x={w.box[0]}
                        y={w.box[1] + 13}
                        fontFamily="monospace"
                        fontSize="13"
                      >
                        {w.text}
                      </text>
                    ))}
                  </svg>
                ) : (
                  <img
                    alt="Document page"
                    src={"/api/" + path + "/page/" + page}
                  />
                )}
                {fields.map(
                  (f, i) =>
                    f.page === page &&
                    f.boxes.map(([x, y, r, b], j) => (
                      <button
                        key={i + ":" + j}
                        aria-label={f.kind + " " + f.value}
                        className="box"
                        onClick={() => {
                          setFocus(i);
                          document
                            .getElementById("field" + i)
                            ?.scrollIntoView({ block: "nearest" });
                        }}
                        style={{
                          left: (x / p.width) * 100 + "%",
                          top: (y / p.height) * 100 + "%",
                          width: ((r - x) / p.width) * 100 + "%",
                          height: ((b - y) / p.height) * 100 + "%",
                          borderColor: color(i),
                          background: color(i) + (focus === i ? "77" : "36"),
                        }}
                      />
                    )),
                )}
              </div>
            )}
          </div>
          <div className="row legend">
            <span style={{ color: "var(--red)" }}>● Direct</span>
            <span style={{ color: "var(--gold)" }}>● Quasi-identifier</span>
            <span style={{ color: "#609fff" }}>● Generalised</span>
          </div>
          <p>
            After checks the selected values in the exported file. Inspect the
            result for anything detection missed.
          </p>
        </section>
        <div className="stack">
          <section className="card">
            <h3>What-if analysis</h3>
            <div className="row risk">
              <svg width="156" viewBox="0 0 180 108">
                <path
                  d="M12 91A78 78 0 0 1 168 91"
                  stroke="var(--border)"
                  strokeWidth="14"
                  fill="none"
                />
                <motion.path
                  d="M12 91A78 78 0 0 1 168 91"
                  strokeLinecap="round"
                  strokeWidth="14"
                  fill="none"
                  animate={{
                    pathLength: score / 100,
                    stroke:
                      score >= 70
                        ? "#ff728a"
                        : score > threshold
                          ? "#f6b750"
                          : "#20cbb0",
                  }}
                />
                <text
                  x="90"
                  y="77"
                  textAnchor="middle"
                  fill="currentColor"
                  fontSize="38"
                  fontWeight="700"
                >
                  {score}
                </text>
                <text
                  x="90"
                  y="101"
                  textAnchor="middle"
                  fill="var(--muted)"
                  fontSize="13"
                >
                  Cumulative risk
                </text>
              </svg>
              <div>
                Document alone <b>{result.before.document.score}</b>
                <p>
                  Prior disclosures <b>{result.before.previous.score}</b>
                </p>
                <strong style={{ color: tone(result.after.score) }}>
                  Proposed risk {result.after.score}
                </strong>
              </div>
            </div>
            <label>
              Risk threshold · {threshold}
              <input
                type="range"
                min="0"
                max={draft.folder.threshold}
                value={threshold}
                disabled={working}
                onChange={(e) => setThreshold(+e.target.value)}
              />
            </label>
            <p>Folder · {draft.folder.name}</p>
            <label className="row">
              <input
                type="checkbox"
                checked={cross}
                disabled={working}
                onChange={(e) => setCross(e.target.checked)}
              />
              Include other folders in risk check
            </label>
            {cross && !pending && (
              <p role="status" style={{ color: "var(--gold)" }}>
                {result.warnings.length
                  ? draft.folder.name +
                    " + " +
                    result.warnings.join(" + ") +
                    " may identify the same person. Combined risk is shown for this check only."
                  : "No additional name matches found."}
              </p>
            )}
            <details>
              <summary>Why this score?</summary>
              <p>{result.before.cumulative.explanation}</p>
              <p>{result.explanation}</p>
            </details>
            {error ? (
              <p className="error">{error}</p>
            ) : (
              <>
                <p>
                  {pending
                    ? "Updating…"
                    : !result.threshold_met
                      ? result.explanation
                      : result.changed.length
                        ? result.changed
                            .map(
                              (i) =>
                                label(result.proposed[i].action) +
                                " " +
                                fields[i].kind,
                            )
                            .join(", ")
                        : "Within the selected threshold."}
                </p>
                <p>Proposed field utility · {result.utility}%</p>
                {!!result.changed.length && (
                  <button
                    className="primary"
                    disabled={pending || working}
                    onClick={() =>
                      setActions(result.proposed.map((e) => e.action))
                    }
                  >
                    <Check size={17} />
                    Apply recommendation
                  </button>
                )}
              </>
            )}
          </section>
          <section className="card">
            <h3>Findings · {fields.length}</h3>
            {!fields.length && (
              <p>No findings detected. Check the original manually.</p>
            )}
            {fields.map((f, i) => (
              <div
                id={"field" + i}
                key={i}
                className={"finding " + (focus === i ? "selected" : "")}
              >
                <button
                  onClick={() => {
                    setFocus(i);
                    setPage(f.page);
                    setPreview("");
                  }}
                >
                  <small style={{ color: color(i) }}>
                    {label(f.kind)} · {Math.round(f.confidence * 100)}%
                  </small>
                  {f.value}
                </button>
                <select
                  aria-label={"Action for " + f.value}
                  disabled={working}
                  value={actions[i]}
                  onChange={(e) => change(i, e.target.value as Action)}
                >
                  <option value="keep">Keep</option>
                  <option value="redact">Redact</option>
                  {["AGE", "PIN", "ADDRESS", "DOB"].includes(f.kind) && (
                    <option value="generalise">Generalise</option>
                  )}
                  <option value="pseudonymise">Pseudonymise</option>
                </select>
              </div>
            ))}
          </section>
          <form
            className="card stack"
            onSubmit={(e) => {
              e.preventDefault();
              run(true);
            }}
          >
            <h3>Record disclosure</h3>
            <input
              placeholder="Recipient"
              aria-label="Recipient"
              required
              maxLength={200}
              value={recipient}
              onChange={(e) => setRecipient(e.target.value)}
            />
            <input
              placeholder="Purpose"
              aria-label="Purpose"
              required
              maxLength={1000}
              value={purpose}
              readOnly
            />
            <button
              className="primary"
              disabled={working || pending || !!error || score > threshold}
            >
              <ShieldCheck size={17} />
              Verify & save locally
            </button>
            <p>
              Creates a ledger entry and report. No file is sent externally.
            </p>
          </form>
        </div>
      </div>
    </>
  );
}
