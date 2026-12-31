import type { ProviderLimits } from "../limitTypes";
import { splitLines, stringifyList } from "../limitTypes";
import type { ConnectorDraft, ProjectConnectorAccess } from "../limitDraft";

export function stringifySpaces(value: unknown): string {
  return stringifyList(value, (item) => {
    if (typeof item === "string") return item;
    if (!item || typeof item !== "object") return "";
    const entry = item as Record<string, unknown>;
    return String(entry.space_key || entry.key || "").trim();
  });
}

export function stringifyPages(value: unknown): string {
  return stringifyList(value, (item) => {
    if (!item || typeof item !== "object") return "";
    const entry = item as Record<string, unknown>;
    if (entry.whole_space === true) return "";
    const id = String(entry.id || "").trim();
    const title = String(entry.title || "").trim();
    const space = String(entry.space_key || "").trim();
    return [id, title, space].filter(Boolean).join(" | ");
  });
}

function parseSpaces(
  value: string,
): Array<{ space_key: string; enabled: boolean }> {
  return splitLines(value).map((spaceKey) => ({
    space_key: spaceKey,
    enabled: true,
  }));
}

export function parsePages(value: string): Array<Record<string, unknown>> {
  return value.split(/\r?\n/).map((line) => line.trim()).filter(Boolean).map((line) => {
    const [id = "", title = "", spaceKey = ""] = line
      .split("|")
      .map((part) => part.trim());
    return {
      id,
      title,
      space_key: spaceKey,
      enabled: true,
      include_children: false,
    };
  });
}

/** The typed page lines over the stored entries: a stored entry of a listed id keeps its subtree and excludes,
 * whole-space entries (never shown as a line) are kept as stored. */
function mergePages(
  typed: Array<Record<string, unknown>>,
  stored: Array<Record<string, unknown>>,
): Array<Record<string, unknown>> {
  const merged = typed.map((line) => {
    const own = stored.find((entry) => entry.whole_space !== true && String(entry.id ?? "").trim() === line.id);
    return own ? { ...own, title: line.title || own.title, space_key: line.space_key || own.space_key } : line;
  });
  return [...merged, ...stored.filter((entry) => entry.whole_space === true)];
}

/** The Workspace's page entries as the page picker reads them: the typed lines over the stored entries. */
export function draftPageEntries(draft: ConnectorDraft): Array<Record<string, unknown>> {
  const typed = parsePages(String(draft.confluencePages ?? ""));
  return mergePages(typed, entriesOf(draft.storedLimits?.confluence_allowed_pages));
}

/** The draft patch of entries the page picker applied: the lines it can show, and every entry kept for the save. */
export function pageEntriesPatch(draft: ConnectorDraft, entries: Array<Record<string, unknown>>): Partial<ConnectorDraft> {
  return { confluencePages: stringifyPages(entries), storedLimits: { ...draft.storedLimits, confluence_allowed_pages: entries } };
}

/** The spaces the Workspace's page list covers by default: its own allowed spaces, else the inherited ones. */
export function workspaceAllowedSpaces(draft: ConnectorDraft, access: ProjectConnectorAccess): string[] {
  const own = splitLines(String(draft.confluenceSpaces ?? ""));
  return own.length ? own : splitLines(stringifySpaces(access.inherited_limits?.confluence_allowed_spaces));
}

function entriesOf(value: unknown): Record<string, unknown>[] {
  return Array.isArray(value) ? value.filter((entry) => entry && typeof entry === "object") : [];
}


const limits: ProviderLimits = { key: "confluence", label: "Confluence", fields: {
  confluence_allowed_spaces: { draftKey: "confluenceSpaces", format: stringifySpaces, parse: parseSpaces },
  confluence_allowed_pages: {
    draftKey: "confluencePages", format: stringifyPages, parse: (value, stored) => mergePages(parsePages(value), entriesOf(stored)),
  },
} };

export default limits;
