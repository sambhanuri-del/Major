export type Action = "keep" | "generalise" | "pseudonymise" | "redact";
export type Entity = {
  kind: string;
  value: string;
  action: Action;
  person_id: string;
  replacement?: string;
};
export type Share = {
  folder_id: number | null;
  filename: string;
  recipient: string;
  purpose: string;
  shared_at: string;
  entities: Entity[];
  risk_before: number;
  risk_after: number;
  verified: boolean;
  output_sha256: string;
};
export type Ledger = Record<string, Share>;
export type Finding = {
  kind: string;
  value: string;
  confidence: number;
  rarity: number | null;
  page: number;
  boxes: number[][];
};
export type Folder = {
  id: number;
  name: string;
  purpose: string;
  recipient_type: string;
  created_at: string;
  threshold: number;
  risk: number;
  documents: {
    document_id: number;
    filename: string;
    upload: number;
    saved: number | null;
    created_at: string;
    draft: string | null;
    disclosure_id: number | null;
  }[];
};
export type Draft = {
  folder_id: number;
  folder: Folder;
  id: string;
  filename: string;
  link: { matched: boolean; confidence: number; reason: string };
  actions: Action[];
  analysis: {
    findings: Finding[];
    pages: {
      width: number;
      height: number;
      source: string;
      words: { text: string; box: number[] }[];
    }[];
  };
};
type Risk = { score: number; k: number; explanation: string };
export type Plan = {
  warnings: string[];
  before: { document: Risk; cumulative: Risk; previous: Risk };
  after: Risk;
  changed: number[];
  proposed: Entity[];
  utility: number;
  threshold_met: boolean;
  explanation: string;
};
export type Audit = {
  folder_id: number | null;
  action: string;
  timestamp: string;
  disclosure_id: number | null;
};
export async function fetchLocal(path: string, body?: unknown) {
  const response = await fetch(
    "/api/" + path,
    body === undefined
      ? {}
      : body instanceof FormData
        ? { method: "POST", body }
        : {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          },
  );
  if (!response.ok) {
    const error = await response
      .json()
      .catch(() => ({ detail: "Local service unavailable" }));
    throw Error(
      typeof error.detail === "string"
        ? error.detail
        : JSON.stringify(error.detail),
    );
  }
  return response;
}
export async function api<T>(path: string, body?: unknown): Promise<T> {
  return (await fetchLocal(path, body)).json();
}
export const tone = (n: number) =>
  n >= 70 ? "var(--red)" : n > 32 ? "var(--gold)" : "var(--mint)";
export const label = (s: string) => s.replaceAll("_", " ").toLowerCase();
export const date = (s: string) =>
  new Date(s).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
