import { chatApiPath, readJson } from "../../features/api/chatApiClient";

export const CORRECTION_CATEGORIES = ["cause", "value", "validity", "source", "other"] as const;
export type CorrectionCategory = (typeof CORRECTION_CATEGORIES)[number];

export type Correction = {
  id: string;
  quote: string;
  correction: string;
  evidence_key: string;
  /** Absent means "other". */
  category?: CorrectionCategory;
  state: "draft" | "confirmed";
  answer_hash: string;
};
export type CorrectionList = { items: Correction[]; answer_hash: string; evidence_keys: string[] };
export type NewCorrection = Pick<Correction, "quote" | "correction" | "evidence_key" | "answer_hash" | "category">;
export type CheckState = "matched" | "contradicted" | "inconclusive";
/** What the cited source states about itself; null or empty when it states nothing. */
export type EvidenceSource = { changedAt: string | null; products: string[]; version: string | null };
type EvidenceResponse = { text: string; source_changed_at?: string | null; products?: string[]; version?: string | null };

/** "stale": the answer or the correction changed; "gone": removed, or access was revoked. */
export type CorrectionFailure = { kind: "stale" | "gone" | "failed"; detail: string };

const STALE = [409, 412];
const GONE = [401, 403, 404, 410];
const REFUSED = [400, 422];

export function failureOf(error: unknown): CorrectionFailure {
  const { status, message } = (error ?? {}) as { status?: unknown; message?: unknown };
  const code = typeof status === "number" ? status : 0;
  if (STALE.includes(code)) return { kind: "stale", detail: "" };
  if (GONE.includes(code)) return { kind: "gone", detail: "" };
  return { kind: "failed", detail: REFUSED.includes(code) && typeof message === "string" ? message : "" };
}

function unexpected(): never {
  throw new Error("Unexpected response");
}

function toCorrection(value: Correction): Correction {
  const texts = [value?.id, value?.quote, value?.correction, value?.evidence_key, value?.answer_hash];
  const known = (value?.state === "draft" || value?.state === "confirmed")
    && CORRECTION_CATEGORIES.includes(value.category ?? "other");
  return known && texts.every((entry) => typeof entry === "string") ? value : unexpected();
}

function toList(value: CorrectionList): CorrectionList {
  if (!Array.isArray(value?.items) || !Array.isArray(value.evidence_keys) || typeof value.answer_hash !== "string") unexpected();
  return { items: value.items.map(toCorrection), answer_hash: value.answer_hash, evidence_keys: value.evidence_keys };
}

function toCheckState(value: { state: CheckState }): CheckState {
  const state = value?.state;
  return state === "matched" || state === "contradicted" || state === "inconclusive" ? state : unexpected();
}

function toEvidenceSource(value: EvidenceResponse): EvidenceSource {
  return {
    changedAt: typeof value.source_changed_at === "string" ? value.source_changed_at : null,
    products: Array.isArray(value.products) ? value.products.filter((entry) => typeof entry === "string") : [],
    version: typeof value.version === "string" ? value.version : null,
  };
}

export function correctionsApi(sessionId: string, messageId: string) {
  const base = chatApiPath(
    `/sessions/${encodeURIComponent(sessionId)}/messages/${encodeURIComponent(messageId)}/corrections`);
  const post = <T,>(path: string, body: object) =>
    readJson<T>(`${base}${path}`, { method: "POST", body: JSON.stringify(body) });
  const item = (id: string) => `/${encodeURIComponent(id)}`;
  const sources = new Map<string, EvidenceSource>();
  return {
    list: async () => toList(await readJson<CorrectionList>(base)),
    create: async (draft: NewCorrection) =>
      toCorrection(await post<Correction>("", draft)),
    confirm: async (id: string) => toCorrection(await post<Correction>(`${item(id)}/confirm`, {})),
    check: async (id: string, answer: string) =>
      toCheckState(await post<{ state: CheckState }>(`${item(id)}/check`, { answer })),
    evidence: async (key: string) => {
      sources.delete(key);
      const result = await readJson<EvidenceResponse>(`${base}/evidence?key=${encodeURIComponent(key)}`);
      if (typeof result?.text !== "string") return unexpected();
      sources.set(key, toEvidenceSource(result));
      return result.text;
    },
    /** What came with the last successful read of this evidence. */
    evidenceSource: (key: string): EvidenceSource | null => sources.get(key) ?? null,
  };
}

export type CorrectionsApi = ReturnType<typeof correctionsApi>;
