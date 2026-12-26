import { ReactNode } from "react";
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  PieChart,
  Pie,
  Cell,
} from "recharts";
import {
  FileText,
  ScanFace,
  ShieldAlert,
  EyeOff,
  Activity,
  History,
} from "lucide-react";
import { Mark } from "../components/Mark";
import { Ledger, Audit, date, label } from "../lib/api";
const colors = [
  "#8176ff",
  "#22d5bb",
  "#59abff",
  "#f7b955",
  "#f57294",
  "#a1acc2",
];
export function Dashboard({
  ledger,
  events,
  ready,
  upload,
  demo,
}: {
  ledger: Ledger;
  events: Audit[];
  ready: boolean;
  upload: ReactNode;
  demo: ReactNode;
}) {
  const rows = Object.entries(ledger),
    fields = Object.values(ledger).flatMap((s) => s.entities);
  const high = new Set(
    rows
      .filter(([, s]) => s.risk_after >= 70)
      .flatMap(([, s]) => s.entities.map((e) => e.person_id))
      .filter(Boolean),
  );
  const stats = [
    ["Documents shared", rows.length],
    ["Entities detected", fields.length],
    ["High-risk people", high.size],
    ["Redactions applied", fields.filter((e) => e.action === "redact").length],
  ];
  const counts: Record<string, number> = {};
  fields.forEach((e) => (counts[e.kind] = (counts[e.kind] || 0) + 1));
  const pie = Object.entries(counts)
    .map(([name, value]) => ({ name, value }))
    .sort((a, b) => b.value - a.value);
  const data = rows
    .slice(-12)
    .map(([id, s]) => ({
      id: "#" + id,
      Before: s.risk_before,
      After: s.risk_after,
    }));
  const feed = events
    .filter((e) => !["audit_read", "ledger_read"].includes(e.action))
    .reverse()
    .slice(0, 5);
  return (
    <>
      <section className="hero">
        <div>
          <small>Privacy workspace</small>
          <h2>
            Share documents. <span>Not identities.</span>
          </h2>
          <p>Detect sensitive details and see how shared documents connect.</p>
          <div className="row">
            {upload}
            {demo}
          </div>
        </div>
        <Mark hero />
      </section>
      <div className="stats">
        {stats.map(([n, v], i) => {
          const Icon = [FileText, ScanFace, ShieldAlert, EyeOff][i];
          return (
            <section
              key={n}
              className={"card stat " + (!ready ? "skeleton" : "")}
            >
              <div
                style={{
                  color: [colors[0], colors[2], colors[3], colors[1]][i],
                }}
              >
                <Icon size={21} />
              </div>
              <span>{n}</span>
              <b>{v}</b>
            </section>
          );
        })}
      </div>
      <div className="charts">
        <section className="card">
          <h3>Risk over time</h3>
          <div className="row legend">
            <span>● Before review</span>
            <span>● After review</span>
          </div>
          <div className="plot">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data} margin={{ right: 12, top: 10 }}>
                <defs>
                  {["#8276ff", "#22d5bb"].map((c, i) => (
                    <linearGradient
                      key={c}
                      id={"fill" + i}
                      x1="0"
                      y1="0"
                      x2="0"
                      y2="1"
                    >
                      <stop stopColor={c} stopOpacity=".34" />
                      <stop offset="100%" stopColor={c} stopOpacity="0" />
                    </linearGradient>
                  ))}
                </defs>
                <CartesianGrid
                  vertical={false}
                  stroke="var(--border)"
                  strokeDasharray="4 4"
                />
                <XAxis dataKey="id" tickLine={false} axisLine={false} />
                <YAxis
                  domain={[0, 100]}
                  width={34}
                  tickLine={false}
                  axisLine={false}
                />
                <Tooltip
                  contentStyle={{
                    background: "var(--card)",
                    borderColor: "var(--border)",
                  }}
                />
                {["Before", "After"].map((v, i) => (
                  <Area
                    key={v}
                    type="monotone"
                    dataKey={v}
                    stroke={i ? colors[1] : colors[0]}
                    strokeWidth={2.5}
                    dot={{ r: 3 }}
                    fill={"url(#fill" + i + ")"}
                  />
                ))}
              </AreaChart>
            </ResponsiveContainer>
            {!rows.length && (
              <div className="empty">
                <Activity />
                Share a document to start tracking risk
              </div>
            )}
          </div>
        </section>
        <section className="card">
          <h3>Entity types</h3>
          <div className="donut">
            <div className="relative">
              <PieChart width={166} height={166}>
                <Pie
                  data={pie.length ? pie : [{ value: 1 }]}
                  dataKey="value"
                  innerRadius={57}
                  outerRadius={78}
                  paddingAngle={pie.length > 1 ? 3 : 0}
                  stroke="none"
                >
                  {(pie.length ? pie : [null]).map((_, i) => (
                    <Cell
                      key={i}
                      fill={pie.length ? colors[i % 6] : "var(--border)"}
                    />
                  ))}
                </Pie>
              </PieChart>
              <div className="empty">
                <b>{fields.length}</b>Entities
              </div>
            </div>
            <div>
              {pie.map((p, i) => (
                <div className="type" key={p.name}>
                  <span style={{ color: colors[i % 6] }}>●</span>{" "}
                  {label(p.name)} <strong>{p.value}</strong>
                </div>
              ))}
              {!pie.length && <p>Findings appear here after sharing.</p>}
            </div>
          </div>
        </section>
      </div>
      <section className="card">
        <h3>Recent activity</h3>
        {feed.map((e, i) => (
          <div className="event" key={i}>
            <History size={16} />
            <span>
              {label(e.action)} {e.disclosure_id ? "#" + e.disclosure_id : ""}
            </span>
            <time>{date(e.timestamp)}</time>
          </div>
        ))}
        {!feed.length && (
          <p>
            No activity yet. Load the demo to explore three linked documents.
          </p>
        )}
      </section>
    </>
  );
}
