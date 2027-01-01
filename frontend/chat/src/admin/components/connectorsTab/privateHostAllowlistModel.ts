import { providerNames } from "../../../providers/presentation";
// The server is authoritative; this only catches obvious shape errors before a round trip.
// Only fixed reason codes are shown; server free text never reaches the UI.
import { text as t, type Locale } from "../../../i18n/index";

export const MAX_PRIVATE_HOST_ENTRIES = 50;

export type PrivateHostRow = {
  key: string;
  value: string;
  refusal: string | null;
};

export type PrivateHostDraft = {
  connection: string;
  saved: string[];
  rows: PrivateHostRow[];
  listRefusal: string | null;
  dirty: boolean;
};

export type PrivateHostRefusal = {
  reason: string;
  entryIndex: number | null;
};

const REASON_CODE = /^[a-z][a-z0-9_]{0,63}$/;
const CONNECTION_NAME = /^[a-z][a-z0-9_]{0,63}$/;
const BRACKETED = /^\[([0-9a-f:.]+)\]:(\d{1,5})$/;
const PLAIN = /^([^:[\]\s]+):(\d{1,5})$/;
const FALLBACK_REASON = "request_refused";

const CONNECTION_LABELS: Record<string, string> = {
  ...providerNames,
  azure_devops: "Azure DevOps Server",
  bitbucket: "Bitbucket",
  github: "GitHub",
  gitlab: "GitLab",
  outbound_webhook: "Outbound webhooks",
  sonarqube: "SonarQube Server",
};

export function connectionLabel(connection: string, locale: Locale = "en"): string {
  if (locale === "de" && connection === "outbound_webhook") return "Ausgehende Webhooks";
  return CONNECTION_LABELS[connection] ?? connection;
}

export function safeReasonCode(value: unknown): string {
  return typeof value === "string" && REASON_CODE.test(value)
    ? value
    : FALLBACK_REASON;
}

export function normalizeEntryInput(raw: string): string {
  return raw.trim().toLowerCase();
}

export function entryShapeRefusal(entry: string): string | null {
  if (!entry) return "entry_malformed";
  const match = BRACKETED.exec(entry) ?? PLAIN.exec(entry);
  if (!match) {
    return entry.includes(":") ? "entry_malformed" : "entry_port_required";
  }
  const port = Number(match[2]);
  return port >= 1 && port <= 65535 ? null : "entry_malformed";
}

let rowSequence = 0;

function newRow(value: string): PrivateHostRow {
  rowSequence += 1;
  return { key: `row-${rowSequence}`, value, refusal: null };
}

function stringList(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : [];
}

export function draftFromEntries(
  connection: string,
  entries: string[],
): PrivateHostDraft {
  return {
    connection,
    saved: [...entries],
    rows: entries.map(newRow),
    listRefusal: null,
    dirty: false,
  };
}

export function draftsFromPayload(payload: unknown): PrivateHostDraft[] {
  if (!payload || typeof payload !== "object") return [];
  const body = payload as { allowlistable?: unknown; connections?: unknown };
  const connections =
    body.connections && typeof body.connections === "object"
      ? (body.connections as Record<string, unknown>)
      : {};
  return stringList(body.allowlistable)
    .filter((name) => CONNECTION_NAME.test(name))
    .map((name) => draftFromEntries(name, stringList(connections[name])));
}

export function entriesOf(draft: PrivateHostDraft): string[] {
  return draft.rows.map((row) => row.value);
}

export type AddEntryResult =
  | { ok: true; draft: PrivateHostDraft }
  | { ok: false; reason: string };

export function addEntry(draft: PrivateHostDraft, raw: string): AddEntryResult {
  const entry = normalizeEntryInput(raw);
  const shapeRefusal = entryShapeRefusal(entry);
  if (shapeRefusal) return { ok: false, reason: shapeRefusal };
  if (draft.rows.some((row) => row.value === entry)) {
    return { ok: false, reason: "entry_duplicate" };
  }
  if (draft.rows.length >= MAX_PRIVATE_HOST_ENTRIES) {
    return { ok: false, reason: "too_many_entries" };
  }
  return {
    ok: true,
    draft: {
      ...draft,
      rows: [...draft.rows, newRow(entry)],
      listRefusal: null,
      dirty: true,
    },
  };
}

export function removeEntry(
  draft: PrivateHostDraft,
  rowKey: string,
): PrivateHostDraft {
  return {
    ...draft,
    rows: draft.rows.filter((row) => row.key !== rowKey),
    listRefusal: null,
    dirty: true,
  };
}

export function applyRefusal(
  draft: PrivateHostDraft,
  refusal: PrivateHostRefusal,
): PrivateHostDraft {
  const index = refusal.entryIndex;
  const hasRow = index !== null && index >= 0 && index < draft.rows.length;
  return {
    ...draft,
    rows: draft.rows.map((row, position) => ({
      ...row,
      refusal: hasRow && position === index ? refusal.reason : null,
    })),
    listRefusal: hasRow ? null : refusal.reason,
  };
}

export function parsePrivateHostRefusal(
  status: number,
  payload: unknown,
): PrivateHostRefusal | null {
  if (status !== 400 || !payload || typeof payload !== "object") return null;
  const detail = (payload as { detail?: unknown }).detail;
  if (!detail || typeof detail !== "object") return null;
  const body = detail as {
    state?: unknown;
    reason?: unknown;
    entry_index?: unknown;
  };
  if (body.state !== "private_host_entry_refused") return null;
  const index = body.entry_index;
  return {
    reason: safeReasonCode(body.reason),
    entryIndex:
      typeof index === "number" && Number.isInteger(index) && index >= 0
        ? index
        : null,
  };
}

export function loadFailureCode(status: number, payload: unknown): string {
  const detail =
    payload && typeof payload === "object"
      ? (payload as { detail?: unknown }).detail
      : null;
  const state =
    detail && typeof detail === "object"
      ? (detail as { state?: unknown }).state
      : null;
  if (typeof state === "string" && REASON_CODE.test(state)) return state;
  return `http_${Number.isInteger(status) ? status : 0}`;
}

export function partitionAllowlistDrafts(
  drafts: ReadonlyArray<PrivateHostDraft>,
  configuredConnectors: ReadonlyArray<string>,
  opened: ReadonlyArray<string>,
): { shown: PrivateHostDraft[]; hidden: PrivateHostDraft[] } {
  const configured = new Set(configuredConnectors);
  const revealed = new Set(opened);
  const shown: PrivateHostDraft[] = [];
  const hidden: PrivateHostDraft[] = [];
  for (const draft of drafts) {
    const visible =
      configured.has(draft.connection) ||
      revealed.has(draft.connection) ||
      draft.saved.length > 0 ||
      draft.rows.length > 0 ||
      draft.dirty;
    (visible ? shown : hidden).push(draft);
  }
  return { shown, hidden };
}

const REFUSAL_SENTENCES: Record<string, string> = {
  entry_malformed: "Not a host:port entry.",
  entry_port_required: "Add the port, for instance :443.",
  entry_pod_local_refused: "Pod-local and metadata addresses are never allowed.",
  entry_not_private: "This is a public address; only private hosts need to be listed.",
};

const GERMAN_REFUSAL_SENTENCES: Record<string, string> = {
  entry_malformed: "Kein Eintrag im Format Host:Port.",
  entry_port_required: "Ergänzen Sie den Port, zum Beispiel :443.",
  entry_pod_local_refused: "Pod-lokale Adressen und Metadatenadressen sind nie erlaubt.",
  entry_not_private: "Dies ist eine öffentliche Adresse; nur private Hosts müssen aufgeführt werden.",
};

export function refusalSentence(code: string | null | undefined, locale: Locale = "en"): string {
  return (locale === "de" ? GERMAN_REFUSAL_SENTENCES : REFUSAL_SENTENCES)[String(code || "")]
    ?? t(locale, "The server refused this entry.", "Der Server hat diesen Eintrag abgelehnt.");
}
