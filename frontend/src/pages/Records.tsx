import { useEffect, useState, useRef } from "react";
import ForceGraph from "react-force-graph-2d";
import { Download, FolderOpen } from "lucide-react";
import { api, Ledger, date, tone, label } from "../lib/api";
export function Records({
  ledger,
  reports,
}: {
  ledger: Ledger;
  reports: boolean;
}) {
  const [query, setQuery] = useState("");
  const rows = Object.entries(ledger)
    .reverse()
    .filter(([id, s]) =>
      [id, s.filename, s.recipient, s.purpose, date(s.shared_at)]
        .join(" ")
        .toLowerCase()
        .includes(query.toLowerCase()),
    );
  return (
    <section className="card">
      <div className="row spread">
        <h3>{reports ? "Disclosure reports" : "Disclosure history"}</h3>
        <input
          aria-label="Search records"
          placeholder="Search file, recipient, date…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      </div>
      {reports && (
        <p>
          PDF reports include field decisions, output SHA-256 and a DPDP / GDPR
          review checklist.
        </p>
      )}
      {!rows.length ? (
        <div className="centered">
          <FolderOpen size={45} />
          <p>No matching disclosures</p>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table>
            <thead>
              <tr>
                {["Document", "Recipient", "Risk", "Status", "Download"].map(
                  (t) => (
                    <th key={t}>{t}</th>
                  ),
                )}
              </tr>
            </thead>
            <tbody>
              {rows.map(([id, s]) => (
                <tr key={id}>
                  <td>
                    <details>
                      <summary>
                        #{id} · {s.filename}
                      </summary>
                      <p>{s.purpose}</p>
                      {s.entities.map((e, i) => (
                        <div key={i}>
                          {label(e.kind)} · {e.action}
                        </div>
                      ))}
                      <code>{s.output_sha256}</code>
                    </details>
                    <time>{date(s.shared_at)}</time>
                  </td>
                  <td>{s.recipient}</td>
                  <td>
                    {s.risk_before} →{" "}
                    <b style={{ color: tone(s.risk_after) }}>{s.risk_after}</b>
                  </td>
                  <td>{s.verified ? "Checked" : "Unverified"}</td>
                  <td>
                    <a
                      href={
                        "/api/ledger/" +
                        id +
                        "/" +
                        (reports ? "report" : "output")
                      }
                      download
                    >
                      <Download size={16} />
                      {reports ? "PDF report" : "Output"}
                    </a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
type Node = { id: string; kind: string; label: string; step: number };
type GraphData = { nodes: Node[]; links: { source: string; target: string }[] };
const palette: Record<string, string> = {
  person: "#9885ff",
  attribute: "#24ceae",
  document: "#579ffc",
};
export function Graph({
  notify,
  folder,
  mini = false,
}: {
  folder: number;
  mini?: boolean;
  notify: (s: string) => void;
}) {
  const [data, setData] = useState<GraphData>({ nodes: [], links: [] }),
    [step, setStep] = useState(0),
    [width, setWidth] = useState(500);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    api<GraphData>(folder ? "folders/" + folder + "/graph" : "graph")
      .then((g) => {
        setData(g);
        setStep(Math.max(0, ...g.nodes.map((n) => n.step)));
      })
      .catch((e) => notify(String(e)));
    const observer = new ResizeObserver(([entry]) =>
      setWidth(entry.contentRect.width),
    );
    observer.observe(ref.current!);
    return () => observer.disconnect();
  }, []);
  const nodes = data.nodes.filter((n) => n.step <= step).map((n) => ({ ...n }));
  const ids = new Set(nodes.map((n) => n.id)),
    links = data.links
      .filter((l) => ids.has(l.source) && ids.has(l.target))
      .map((l) => ({ ...l }));
  const max = Math.max(0, ...data.nodes.map((n) => n.step));
  return (
    <section className="card">
      <div className="row spread">
        <h3>Disclosure connections</h3>
        <div className="row">
          {Object.entries(palette).map(([k, c]) => (
            <span key={k} style={{ color: c }}>
              ● {k}
            </span>
          ))}
        </div>
      </div>
      <p>
        Drag to rearrange, scroll to zoom.{" "}
        {folder ? "Includes pending uploads." : "Saved disclosures only."}
      </p>
      <div ref={ref} className="graph">
        {max ? (
          <ForceGraph
            width={width}
            height={mini ? 190 : 455}
            graphData={{ nodes, links }}
            nodeLabel={(n) => n.label.replaceAll("<", "&lt;")}
            linkColor={() => "#6575a0"}
            linkWidth={1.6}
            nodeRelSize={7}
            nodeColor={(n) => palette[n.kind]}
            nodeCanvasObjectMode={() => "after"}
            nodeCanvasObject={(n, ctx, scale) => {
              ctx.font = 12 / scale + "px Inter Variable";
              ctx.fillStyle = "#d9e2ff";
              ctx.textAlign = "center";
              ctx.fillText(n.label.slice(0, 32), n.x!, n.y! + 8 + 12 / scale);
            }}
            onEngineStop={() => {}}
          />
        ) : (
          <div className="centered">
            Record a disclosure to see connections.
          </div>
        )}
      </div>
      {!!max && (
        <label>
          Timeline · through document #{step}
          <input
            type="range"
            min={Math.min(...data.nodes.map((n) => n.step))}
            max={max}
            value={step}
            onChange={(e) => setStep(+e.target.value)}
          />
        </label>
      )}
    </section>
  );
}
