// Row and provider presentation of Knowledge → Research websites: what each table cell shows,
// which decision actions a row offers, and the one-line provider status of the collapsed provider section.
// The decision rules themselves live in researchSourcePresenter.ts; the server still enforces them.

import { text, type Locale } from "../../i18n/index";
import type { TrustedSource, WebSearchOverview } from "../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { safeSourceUrl } from "../../features/evidence/answerSourceLinks";
import { STATE_BADGES, STATE_LABELS, mayDecideSource } from "./researchSourcePresenter";
import type { StatusTone } from "../../layout/StatusLabel";

export type ResearchActionKey = "trusted" | "blocked" | "remove";

export type ResearchAction = { key: ResearchActionKey; label: string; tone: "primary" | "danger" | "default" };

export type ResearchMeta = { label: string; value: string };

// The decision as a state label: only an open proposal asks for attention; a block is a problem.
export const STATE_TONES: Record<TrustedSource["state"], StatusTone> = { proposed: "attention", trusted: "success", blocked: "problem" };

export type ResearchSourceRow = {
  id: string;
  state: TrustedSource["state"];
  pattern: string;
  reason: string;
  // Full reason for the clamped cell; absent when there is no recorded reason.
  reasonTitle?: string;
  evidenceUrl: string | null;
  stateLabel: string;
  badge: string;
  meta: ResearchMeta[];
  actions: ResearchAction[];
  // Why a row offers no actions; null when it does.
  readOnlyNote: string | null;
};

// The same actions: Approve unless approved, Block unless blocked, always Remove.
export function researchActions(source: TrustedSource, locale: Locale = "en"): ResearchAction[] {
  const actions: ResearchAction[] = [];
  if (source.state !== "trusted") actions.push({ key: "trusted", label: text(locale, "Approve", "Freigeben"), tone: "primary" });
  if (source.state !== "blocked") actions.push({ key: "blocked", label: text(locale, "Block", "Sperren"), tone: "danger" });
  actions.push({ key: "remove", label: text(locale, "Remove", "Entfernen"), tone: "default" });
  return actions;
}

export function researchSourceRow(
  source: TrustedSource,
  context: { mayAuthor: boolean; mayEditPlatform: boolean; origin: string; locale?: Locale },
): ResearchSourceRow {
  const locale = context.locale ?? "en";
  const editable = mayDecideSource(source, context.mayAuthor, context.mayEditPlatform);
  const reason = source.reason.trim();
  return {
    id: source.id,
    state: source.state,
    pattern: source.pattern,
    reason: reason || text(locale, "No reason recorded.", "Keine Begründung erfasst."),
    reasonTitle: reason || undefined,
    evidenceUrl: source.evidence_url ? safeSourceUrl(source.evidence_url, context.origin) : null,
    stateLabel: text(locale, STATE_LABELS[source.state], { proposed: "Zu prüfen", trusted: "Freigegeben", blocked: "Gesperrt" }[source.state]),
    badge: STATE_BADGES[source.state],
    meta: [
      { label: text(locale, "Applies to", "Gültig für"), value: source.scope === "platform" ? text(locale, "All workspaces", "Alle Workspaces") : text(locale, "This workspace", "Diesen Workspace") },
      { label: text(locale, "Products", "Produkte"), value: source.products.join(", ") || text(locale, "All", "Alle") },
      { label: text(locale, "Proposed by", "Vorgeschlagen von"), value: source.origin === "agent" ? text(locale, "Research agent", "Recherche-Agent") : text(locale, "Administrator", "Administration") },
    ],
    actions: editable ? researchActions(source, locale) : [],
    readOnlyNote: editable ? null : source.scope === "platform" && context.mayAuthor ? text(locale, "Platform admin only", "Nur Plattform-Admins") : text(locale, "View only", "Nur lesen"),
  };
}

// Proposals this person can decide come first; everything else keeps the server's order.
export function openProposalsFirst(rows: ResearchSourceRow[]): ResearchSourceRow[] {
  const waiting = (row: ResearchSourceRow) => row.state === "proposed" && row.actions.length > 0;
  return [...rows.filter(waiting), ...rows.filter((row) => !waiting(row))];
}

const PROVIDER_STATE_LABELS: Record<string, string> = {
  ok: "Working",
  unavailable: "Unavailable",
  needs_configuration: "Needs configuration",
};

export const PROVIDER_BADGES: Record<string, string> = {
  ok: "admin-panel__badge--active",
  unavailable: "admin-panel__badge--danger",
  needs_configuration: "admin-panel__badge--warning",
};

export function providerStateLabel(state: string, locale: Locale = "en"): string {
  const de: Record<string, string> = { ok: "Verfügbar", unavailable: "Nicht verfügbar", needs_configuration: "Konfiguration erforderlich" };
  if (locale === "de" && Object.hasOwn(de, state)) return de[state];
  const known = PROVIDER_STATE_LABELS[state];
  if (known) return known;
  const words = state.replaceAll("_", " ").trim();
  return words ? words[0].toUpperCase() + words.slice(1) : text(locale, "Unknown", "Unbekannt");
}

// A search provider's name as people know it ("tavily" was shown as the raw id).
const PROVIDER_NAMES: Record<string, string> = {
  tavily: "Tavily", brave: "Brave Search", serper: "Serper", serpapi: "SerpApi", searxng: "SearXNG", bing: "Bing",
  google: "Google", exa: "Exa", perplexity: "Perplexity", duckduckgo: "DuckDuckGo",
};

export function providerDisplayName(name: string | null | undefined): string | null {
  if (!name) return null;
  const known = PROVIDER_NAMES[name.toLowerCase()];
  if (known) return known;
  const words = name.replace(/[_-]+/g, " ").trim();
  return words ? words.charAt(0).toUpperCase() + words.slice(1) : name;
}

// "Search provider: Tavily · Working" — the status a reader needs without opening the provider section.
export function providerSummary(provider: WebSearchOverview["provider"], locale: Locale = "en"): {
  text: string; stateLabel: string; badge: string; attention: boolean;
} {
  const stateLabel = providerStateLabel(provider.state, locale);
  const name = providerDisplayName(provider.name) ?? text(locale, "not configured", "nicht konfiguriert");
  const showState = Boolean(provider.name) || provider.state !== "needs_configuration";
  return {
    text: `${text(locale, "Search provider", "Suchanbieter")}: ${name}${showState ? ` · ${stateLabel}` : ""}`,
    stateLabel,
    badge: PROVIDER_BADGES[provider.state] ?? "admin-panel__badge--inactive",
    attention: !provider.name || provider.state !== "ok",
  };
}
