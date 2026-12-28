import { useState } from "react";
import {
  FolderClosed,
  Plus,
  Download,
  ArrowLeft,
  ChevronRight,
} from "lucide-react";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Legend,
  ReferenceLine,
} from "recharts";
import { api, Folder, date, tone } from "../lib/api";
import { Graph } from "./Records";

export function FolderCards({
  folders,
  open,
}: {
  folders: Folder[];
  open: (id: number) => void;
}) {
  return (
    <div className="folderGrid">
      {folders.map((f) => (
        <button className="caseTile" key={f.id} onClick={() => open(f.id)}>
          <div className="row spread">
            <FolderClosed color="var(--accent)" />
            <span style={{ color: tone(f.risk) }}>{f.risk} / 100</span>
          </div>
          <h3>{f.name}</h3>
          <p>
            {f.recipient_type} · {f.documents.length} documents
          </p>
          <div className="track">
            <div style={{ width: f.risk + "%", background: tone(f.risk) }} />
          </div>
          <div className="row spread">
            <span>Saved risk · Limit {f.threshold}</span>
            <ChevronRight size={16} />
          </div>
        </button>
      ))}
    </div>
  );
}

export function Folders({
  folders,
  selected,
  open,
  refresh,
  notify,
  upload,
  resume,
}: {
  folders: Folder[];
  selected: number;
  open: (n: number) => void;
  refresh: () => Promise<void>;
  notify: (s: string) => void;
  upload: () => void;
  resume: (key: string) => void;
}) {
  const [creating, setCreating] = useState(false),
    [limit, setLimit] = useState(32),
    [saving, setSaving] = useState(false);
  const folder = folders.find((f) => f.id === selected);
  if (!folder)
    return (
      <>
        <div className="row spread">
          <h2>Purpose folders</h2>
          <button className="primary" onClick={() => setCreating(true)}>
            <Plus size={16} />
            New folder
          </button>
        </div>
        {creating && (
          <form
            className="card stack folderForm"
            onSubmit={async (e) => {
              e.preventDefault();
              const values = Object.fromEntries(new FormData(e.currentTarget));
              setSaving(true);
              try {
                const saved = await api<Folder>("folders", {
                  ...values,
                  threshold: limit,
                });
                await refresh();
                setCreating(false);
                open(saved.id);
                notify("Folder created");
              } catch (error) {
                notify(String(error));
              } finally {
                setSaving(false);
              }
            }}
          >
            <label>
              Folder name
              <input required name="name" maxLength={100} />
            </label>
            <label>
              Sharing purpose
              <input required name="purpose" maxLength={500} />
            </label>
            <label>
              Recipient type
              <select name="recipient_type" required defaultValue="">
                <option disabled value="">
                  Choose recipient type
                </option>
                {[
                  "Insurer",
                  "Employer",
                  "Bank",
                  "Public Portal",
                  "Court",
                  "Other",
                ].map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </select>
            </label>
            <label>
              Risk threshold · {limit}
              <input
                type="range"
                min="0"
                max="100"
                value={limit}
                onChange={(e) => setLimit(+e.target.value)}
              />
            </label>
            <div className="row">
              <button disabled={saving} className="primary">
                Create folder
              </button>
              <button type="button" onClick={() => setCreating(false)}>
                Cancel
              </button>
            </div>
          </form>
        )}
        {!folders.length && !creating && (
          <section className="card centered">
            <FolderClosed size={45} />
            <h3>Create a folder to start reviewing documents</h3>
            <p>Each folder keeps its own history and risk threshold.</p>
          </section>
        )}
        <FolderCards {...{ folders, open }} />
      </>
    );
  const timeline = folder.documents.map((d, i) => ({
    ...d,
    step: "Doc " + (i + 1),
  }));
  return (
    <>
      <div className="row spread">
        <button onClick={() => open(0)}>
          <ArrowLeft size={16} />
          All folders
        </button>
        <div className="row">
          <a href={"/api/folders/" + folder.id + "/report"} download>
            <Download size={16} />
            Folder report
          </a>
          <button className="primary" onClick={upload}>
            <Plus size={16} />
            Add document
          </button>
        </div>
      </div>
      <div className="card row spread">
        <div>
          <h2>{folder.name}</h2>
          <p>{folder.purpose}</p>
          <p>
            {folder.recipient_type} · Created {date(folder.created_at)} · Limit{" "}
            {folder.threshold}
          </p>
        </div>
        <div
          className="ring"
          style={{
            background:
              "conic-gradient(" +
              tone(folder.risk) +
              " " +
              folder.risk +
              "%,var(--border) 0)",
          }}
        >
          <div>
            <b>{folder.risk}</b>Saved risk
          </div>
        </div>
      </div>
      <div className="charts">
        <section className="card">
          <h3>Folder risk timeline</h3>
          <p>
            Upload estimates include earlier files. Saved risk tracks the
            highest cumulative exposure for any one person.
          </p>
          {timeline.length ? (
            <ResponsiveContainer width="100%" height={250}>
              <LineChart data={timeline} margin={{ right: 25, top: 12 }}>
                <CartesianGrid stroke="var(--border)" vertical={false} />
                <XAxis dataKey="step" />
                <YAxis width={34} domain={[0, 100]} />
                <Tooltip contentStyle={{ background: "var(--card)" }} />
                <Legend />
                <ReferenceLine
                  y={folder.threshold}
                  stroke="#efa854"
                  strokeDasharray="4 4"
                />
                <Line
                  dataKey="upload"
                  name="At upload"
                  stroke="#9786ff"
                  strokeWidth={3}
                />
                <Line
                  dataKey="saved"
                  name="Saved"
                  stroke="#21c8aa"
                  strokeWidth={3}
                />
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <p>No documents yet.</p>
          )}
        </section>
        <Graph key={folder.id} folder={folder.id} mini notify={notify} />
      </div>
      <section className="card">
        <h3>Documents</h3>
        <div className="overflow-x-auto">
          <table>
            <thead>
              <tr>
                <th>File</th>
                <th>At upload</th>
                <th>Saved</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {timeline.map((d) => (
                <tr key={d.document_id}>
                  <td>
                    {d.filename}
                    <br />
                    <time>{date(d.created_at)}</time>
                  </td>
                  <td>{d.upload}</td>
                  <td>{d.saved ?? "Pending"}</td>
                  <td>
                    {d.draft ? (
                      <button
                        className="secondary"
                        onClick={() => resume(d.draft!)}
                      >
                        Review
                      </button>
                    ) : (
                      <a
                        download
                        href={"/api/ledger/" + d.disclosure_id + "/output"}
                      >
                        Download
                      </a>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
