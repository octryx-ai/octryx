import { collectAnswerSources, describeSource, isCitationMarker, safeSourceUrl } from "../../features/evidence/answerSourceLinks";

export type CitationRow = {
  url: string;
  number: string;
  title: string;
  location: string;
  /** The address points to workspace knowledge. It says nothing about the claim itself. */
  evidence: boolean;
  statements: string[];
};
export type CitationOverview = { rows: CitationRow[]; excluded: number; truncated: boolean };
type Mention = { label: string; statement: string };

const MAX_STATEMENT = 600;
const KNOWLEDGE_PATH = /^\/api\/v1\/workspaces\/[^/]+\/knowledge(?:-evidence)?\//;

function decode(value: string): string {
  try { return decodeURIComponent(value); } catch { return value; }
}

function passage(hash: string): string {
  const anchor = decode(hash.slice(1));
  const lines = /^L(\d+)(?:-L?(\d+))?$/i.exec(anchor);
  if (lines) return lines[2] ? `Lines ${lines[1]}–${lines[2]}` : `Line ${lines[1]}`;
  const page = /^page=(\d+)$/i.exec(anchor);
  if (page) return `Page ${page[1]}`;
  return /^[\p{L}\p{N}_.-]{1,60}$/u.test(anchor) ? `Section ${anchor}` : "";
}

function statementOf({ label, statement }: Mention): string {
  const text = statement.replace(/\s+/g, " ").trim();
  // A reference entry that only repeats its own link is not a statement.
  const rest = text.replace(label, "").replace(/\[\s*\d{1,3}\s*\]/g, "");
  if (!/[\p{L}\p{N}]/u.test(rest)) return "";
  return text.length > MAX_STATEMENT ? `${text.slice(0, MAX_STATEMENT - 1).trimEnd()}…` : text;
}

function mentionsByUrl(article: Element | null, origin: string): Map<string, Mention[]> {
  const mentions = new Map<string, Mention[]>();
  for (const link of article?.querySelectorAll<HTMLAnchorElement>(".message-markdown a[href]") ?? []) {
    const url = safeSourceUrl(link.getAttribute("href") ?? "", origin);
    if (!url) continue;
    const mention = {
      label: (link.textContent ?? "").replace(/\s+/g, " ").trim(),
      statement: link.closest("p, li, td, th, blockquote")?.textContent ?? "",
    };
    mentions.set(url, [...(mentions.get(url) ?? []), mention]);
  }
  return mentions;
}

function toRow(source: { url: string; label: string }, mentions: Mention[], origin: string): CitationRow {
  const parsed = new URL(source.url);
  const evidence = parsed.origin === origin && KNOWLEDGE_PATH.test(parsed.pathname);
  const markers = mentions.filter(({ label }) => isCitationMarker(label)).map(({ label }) => `[${label.replace(/\D/g, "")}]`);
  const named = mentions.find(({ label }) => label && !isCitationMarker(label))?.label.slice(0, 300);
  const file = decode(parsed.pathname.split("/").filter(Boolean).pop() ?? "");
  const fallback = evidence ? "Workspace knowledge source" : file || parsed.hostname;
  // describeSource treats every workspace address as knowledge, so other app addresses are shown as they are.
  const place = evidence || parsed.origin !== origin
    ? describeSource(source.url, origin).location : `${parsed.hostname}${parsed.pathname}`;
  return {
    url: source.url,
    number: [...new Set(markers)].join(", "),
    title: named ?? (isCitationMarker(source.label) ? fallback : source.label),
    location: [place, passage(parsed.hash)].filter(Boolean).join(" · "),
    evidence,
    statements: [...new Set(mentions.map(statementOf).filter(Boolean))],
  };
}

/** The answer's safe sources in citation order, with the numbers and statements the answer itself supplies. */
export function collectCitations(article: Element | null, origin: string): CitationOverview {
  const { sources, excluded, truncated } = collectAnswerSources(article, origin);
  const mentions = mentionsByUrl(article, origin);
  const rows = sources.map((source) => toRow(source, mentions.get(source.url) ?? [], origin));
  // An invented position must not look like a marker, so it is used only when the answer has no markers.
  const marked = rows.some((row) => row.number);
  return {
    rows: rows.map((row, index) => ({ ...row, number: row.number || (marked ? "–" : String(index + 1)) })),
    excluded,
    truncated,
  };
}
