const KNOWLEDGE_LINK = /\/api\/v1\/workspaces\/[^/\s)]+\/knowledge(?:-evidence)?\//;
// The literal key the server accepts as a citation (cited_evidence.py).
const EVIDENCE_KEY = /(?:^|\W)[a-f0-9]{32}:[1-9][0-9]{0,9}(?!\w)/;
const FENCE = /^\s*(?:```|~~~)/;
const LINE_MARKS = /^\s*(?:(?:[-*+]|\d{1,3}[.)]|>|#{1,6})\s+)*/;
const LINK = /!?\[([^\]]*)\]\([^)]*\)/g;

function outsideFences(content: string): string {
  let fenced = false;
  return content.split(/\r?\n/).filter((line) => {
    if (!FENCE.test(line)) return !fenced;
    fenced = !fenced;
    return false;
  }).join("\n");
}

/** Whether the answer cites workspace knowledge: by a link, or by a bare evidence key outside a code block. */
export function citesKnowledge(content: string): boolean {
  return KNOWLEDGE_LINK.test(content) || EVIDENCE_KEY.test(outsideFences(content));
}

/** A passage as it reads on screen; the exact passage stays the value that is sent. */
export function readablePassage(passage: string): string {
  return passage.replace(LINK, "$1").replace(/\*\*|`/g, "").trim();
}

function count(value: string, mark: string): number {
  return value.split(mark).length - 1;
}

// A sentence ends after a word of three letters or a closing mark, so abbreviations stay whole; never inside a link label.
function sentences(line: string): string[] {
  const parts: string[] = [];
  let start = 0;
  for (const match of Array.from(line.matchAll(/[.!?]\s+/g))) {
    const at = match.index ?? 0;
    const before = line.slice(start, at);
    if (!/(?:[\p{L}\p{N}]{3}|[)\]*"”»])$/u.test(before) || count(before, "[") > count(before, "]")) continue;
    parts.push(line.slice(start, at + 1));
    start = at + match[0].length;
  }
  parts.push(line.slice(start));
  return parts;
}

/** The sentences and lines of an answer, each an exact substring of its stored text. */
export function answerPassages(content: string): string[] {
  const passages = content.split(/\r?\n/)
    .flatMap((line) => sentences(line.replace(LINE_MARKS, "")))
    .map((passage) => passage.trim())
    .filter((passage) => /[\p{L}\p{N}]/u.test(passage.replace(LINK, "")) && !passage.startsWith("```"));
  return Array.from(new Set(passages));
}
