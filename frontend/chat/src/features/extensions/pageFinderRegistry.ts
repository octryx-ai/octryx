// Checks module shortcuts against the host's routes. An invalid or ambiguous entry is dropped, the others stay.
import { NAVIGATION_SLOT, type PageAccess, type PageFinder, type PageFinderInput, type PageLocale, type PageMatch,
  type PageShortcut } from "./pageFinderContract";
import { findPageRoute, isPageOffered, type PageRoute } from "./pageFinderRoutes";

type Entry = { id: string; route: PageRoute; label: Record<PageLocale, string>; labels: Record<PageLocale, string>; searched: string };

const STABLE_ID = /^[A-Za-z][A-Za-z0-9]*(?:[._-][A-Za-z0-9]+)*$/;
const MAX_TEXT = 80;
const MAX_KEYWORDS = 20;
const NO_MATCHES: readonly PageMatch[] = Object.freeze([]);

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

// Unknown fields are refused, so an entry cannot carry an address or a permission the host would ignore silently.
function hasExactly(value: unknown, keys: readonly string[]): value is Record<string, unknown> {
  return isRecord(value) && Object.keys(value).length === keys.length && keys.every((key) => Object.hasOwn(value, key));
}

function isStableId(value: unknown): value is string {
  return typeof value === "string" && STABLE_ID.test(value);
}

function isText(value: unknown): value is string {
  return typeof value === "string" && value !== "" && value.length <= MAX_TEXT && value.trim() === value
    && !/\p{Cc}/u.test(value);
}

function isKeywordList(value: unknown): value is readonly string[] {
  return Array.isArray(value) && value.length <= MAX_KEYWORDS && Array.from(value).every(isText);
}

function isShortcut(value: unknown): value is PageShortcut {
  return hasExactly(value, ["id", "area", "params", "label", "keywords"]) && isStableId(value.id)
    && hasExactly(value.label, ["en", "de"]) && isText(value.label.en) && isText(value.label.de)
    && hasExactly(value.keywords, ["en", "de"]) && isKeywordList(value.keywords.en) && isKeywordList(value.keywords.de);
}

function isContribution(value: unknown): value is { id: string; pages: readonly unknown[] } {
  return hasExactly(value, ["id", "version", "slot", "pages"]) && isStableId(value.id) && value.version === 1
    && value.slot === NAVIGATION_SLOT && Array.isArray(value.pages);
}

const idOf = (value: unknown): string | null => (isRecord(value) && isStableId(value.id) ? value.id : null);

// No collider wins: load order must not decide which page an id opens.
function repeatedIds(values: readonly unknown[]): Set<string> {
  const seen = new Set<string>();
  const repeated = new Set<string>();
  for (const id of values.map(idOf)) {
    if (id === null) continue;
    if (seen.has(id)) repeated.add(id);
    seen.add(id);
  }
  return repeated;
}

// Case, accents and ß do not matter to a search.
function folded(value: string): string {
  return value.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replaceAll("ß", "ss");
}

function toEntry(page: PageShortcut, route: PageRoute): Entry {
  const { label, keywords } = page;
  return {
    id: page.id, route, label: { en: label.en, de: label.de }, labels: { en: folded(label.en), de: folded(label.de) },
    searched: folded([label.en, label.de, ...keywords.en, ...keywords.de].join("\n")),
  };
}

function readAccess(input: PageFinderInput): PageAccess {
  const workspaceId = typeof input.workspaceId === "string" && input.workspaceId.trim() ? input.workspaceId : null;
  const right = input.workspaceAdmin;
  // "active" without a Workspace names no Workspace, so it is no right at all.
  const known = right === "any" || (right === "active" && workspaceId !== null);
  return {
    isAdmin: input.isAdmin === true, canReadWork: input.canReadWork === true, canManageWork: input.canManageWork === true,
    workspaceId, workspaceAdmin: known ? right : "none",
    connectors: Array.isArray(input.connectors) ? input.connectors.filter((key) => typeof key === "string") : [],
  };
}

function search(entries: readonly Entry[], input: PageFinderInput): readonly PageMatch[] {
  const { locale, query } = input;
  if (typeof query !== "string" || (locale !== "en" && locale !== "de")) return NO_MATCHES;
  const words = folded(query).split(/\s+/).filter(Boolean);
  if (words.length === 0) return NO_MATCHES;
  const access = readAccess(input);
  const found = entries.filter((entry) => isPageOffered(entry.route, access)
    && words.every((word) => entry.searched.includes(word)));
  // A page named like the query stands before a page only related to it.
  const named = (entry: Entry) => words.every((word) => entry.labels[locale].includes(word));
  return [...found.filter(named), ...found.filter((entry) => !named(entry))].map((entry) => ({
    id: entry.id, label: entry.label[locale], area: entry.route.area, params: { ...entry.route.params },
  }));
}

export function createPageFinder(contributions: readonly unknown[]): PageFinder {
  const rejected = new Set<string>();
  const repeatedContributions = repeatedIds(contributions);
  const accepted = Array.from(contributions).filter((value, index): value is { id: string; pages: readonly unknown[] } => {
    const valid = isContribution(value) && !repeatedContributions.has(value.id);
    if (!valid) rejected.add(idOf(value) ?? `contribution ${index + 1}`);
    return valid;
  });
  const repeatedPages = repeatedIds(accepted.flatMap((contribution) => Array.from(contribution.pages)));
  const entries: Entry[] = [];
  for (const contribution of accepted) {
    Array.from(contribution.pages).forEach((page, index) => {
      const route = isShortcut(page) && !repeatedPages.has(page.id) ? findPageRoute(page.area, page.params) : null;
      if (route) entries.push(toEntry(page as PageShortcut, route));
      else rejected.add(idOf(page) ?? `${contribution.id} page ${index + 1}`);
    });
  }
  return Object.freeze({
    find: (input: PageFinderInput) => search(entries, input),
    rejected: Object.freeze(Array.from(rejected)),
  });
}
