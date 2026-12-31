// What a research profile allows, read from its published spec.
// Only spec values are shown; a missing value is left out rather than guessed.

import { text as t, type Locale } from "../../../i18n/index";
import { getSpecPath, type ResearchPolicySpec } from "./researchPolicySpecHelpers";

function numberAt(spec: ResearchPolicySpec, path: string[]): number | null {
  const value = getSpecPath(spec, path);
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string" && value.trim() && Number.isFinite(Number(value))) {
    return Number(value);
  }
  return null;
}

function plural(value: number, noun: string): string {
  return `${value} ${noun}${value === 1 ? "" : "s"}`;
}

const pluralDe = (value: number, one: string, many: string) => `${value} ${value === 1 ? one : many}`;

export function researchProfileAllowances(spec: ResearchPolicySpec | null | undefined, locale: Locale = "en"): string[] {
  const s = spec || {};
  const parts: string[] = [];
  const min = numberAt(s, ["research_strategy", "min_source_count"]);
  const max = numberAt(s, ["research_strategy", "max_source_count"]);
  const target = numberAt(s, ["research_strategy", "target_source_count"]);
  if (min !== null && max !== null) {
    parts.push(`${min}–${max} ${t(locale, "sources", "Quellen")}${target !== null ? ` (${t(locale, "target", "Ziel")} ${target})` : ""}`);
  } else if (max !== null) {
    parts.push(t(locale, `up to ${plural(max, "source")}`, `bis zu ${pluralDe(max, "Quelle", "Quellen")}`));
  } else if (target !== null) {
    parts.push(t(locale, `target ${plural(target, "source")}`, `Ziel ${pluralDe(target, "Quelle", "Quellen")}`));
  }
  const rounds = numberAt(s, ["research_strategy", "max_search_rounds"]);
  if (rounds !== null) parts.push(t(locale, `up to ${plural(rounds, "search round")}`, `bis zu ${pluralDe(rounds, "Suchrunde", "Suchrunden")}`));
  const children = numberAt(s, ["delegation_policy", "max_child_agents"]);
  if (children !== null) {
    parts.push(children === 0
      ? t(locale, "no child agents", "keine Unteragenten")
      : t(locale, `up to ${plural(children, "child agent")}`, `bis zu ${pluralDe(children, "Unteragent", "Unteragenten")}`));
  }
  const pages = numberAt(s, ["output_policy", "target_pages", "target"]);
  if (pages !== null) parts.push(t(locale, `about ${plural(pages, "page")}`, `etwa ${pluralDe(pages, "Seite", "Seiten")}`));
  return parts;
}

export function researchProfileSummary(spec: ResearchPolicySpec | null | undefined, locale: Locale = "en"): string {
  const parts = researchProfileAllowances(spec, locale);
  return parts.length ? parts.join(" · ") : t(locale, "No limits in the spec", "Keine Grenzen in der Spezifikation");
}

// Where the profile in effect comes from, in words ("source default_profile · diagnostics valid").
export function effectiveSourceWords(source: string | null | undefined, locale: Locale = "en"): string {
  switch (source || "default") {
    case "workspace_assignment":
    case "assignment":
      return t(locale, "assigned to this Workspace", "diesem Arbeitsbereich zugewiesen");
    case "default_profile":
      return t(locale, "the platform's default profile", "das Standardprofil der Plattform");
    case "default":
    case "builtin":
    case "built_in":
      return t(locale, "the built-in default", "der eingebaute Standard");
    default:
      return `${t(locale, "from", "aus")} ${String(source).replace(/_/g, " ")}`;
  }
}

// A valid check says nothing; anything else is named once.
export function diagnosticsWords(status: string | null | undefined, locale: Locale = "en"): string {
  if (!status || status === "valid") return "";
  return ` · ${t(locale, "check", "Prüfung")}: ${status.replace(/_/g, " ")}`;
}
