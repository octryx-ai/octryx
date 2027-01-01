import { text, type Locale } from "../../i18n/index";
import { kindLabel, type Problem } from "./problemsModel";
import { noFixText, type FacetTab } from "./problemsFacets";

const KINDS: Record<string, string> = {
  "": "Alle", connection: "Verbindungen", sync: "Wissensabgleich", intake: "Ticketeingang",
  run: "Läufe", rule_denial: "Regelverstöße", token: "Tokens", device: "Geräte", budget: "Budgets",
};
const LEVELS: Record<string, string> = { "": "Alle Schweregrade", problem: "Probleme", attention: "Hinweise" };

export function facetLabels(tabs: FacetTab[], group: "kind" | "severity", locale: Locale) {
  if (locale === "en") return tabs;
  const labels = group === "kind" ? KINDS : LEVELS;
  return tabs.map((tab) => ({ ...tab, label: Object.hasOwn(labels, tab.key) ? labels[tab.key] : tab.label }));
}

export function problemNextStep(problem: Problem, locale: Locale) {
  const kind = Object.hasOwn(KINDS, problem.kind) ? KINDS[problem.kind] : kindLabel(problem.kind);
  return text(locale, noFixText(problem), `Kein direkter Link. Prüfe den Bereich „${kind}“.`);
}

export type Notice = { en: string; de: string };

export function problemError(message: string, status?: number, code?: string): Notice {
  let de = message;
  if (code === "problem_not_found") de = "Dieses Problem ist nicht mehr offen.";
  else if (code === "admin_required" || (!code && status === 403)) de = "Nur Administratoren sehen die Probleme der gesamten Plattform.";
  else if (code === "workspace_not_found" || (!code && status === 404)) de = "Dieser Workspace ist für dich nicht sichtbar.";
  else if (code === "invalid_filter" || (!code && status === 422)) de = "Unbekannter Filter. Wähle „Alle“, um alle Probleme zu sehen.";
  return { en: message, de };
}
