import { text, type Locale } from "../../i18n/index";

export type Priority = {
  id: string; kind: "decision" | "paused" | "running" | "task"; title: string; reason: string;
  href: string; updated_at: string | null; due_at: string | null; ticket: string | null; step: string | null;
};
export type Hint = {
  key: string; title: string; text: string; created_at: string | null; link: { href: string };
  signal: { kind: string; evidence: string[]; desired?: string; actual?: string };
};
export type Page<T> = { items: T[]; next?: string | null; truncated?: boolean; partial?: boolean; reasons?: string[] };
export type Request = <T>(path: string, init?: RequestInit) => Promise<T>;

export function scopedLink(href: string, workspace: string): string | null {
  if (!href?.startsWith("/chat?") || /[\\\r\n\t]/.test(href)) return null;
  const query = new URLSearchParams(href.slice(6));
  if (query.getAll("workspace_id").some((id) => id !== workspace)) return null;
  query.set("workspace_id", workspace);
  return "/chat?" + query.toString();
}

export function priorityLabel(locale: Locale, key: string) {
  const labels: Record<string, [string, string]> = {
    decision: ["Decision needed", "Entscheidung nötig"], paused: ["Continue", "Fortsetzen"],
    running: ["Running", "In Arbeit"], assigned: ["Assigned to you", "Dir zugewiesen"],
    responsible: ["Your responsibility", "In deiner Verantwortung"],
    overdue: ["Overdue", "Überfällig"], due_soon: ["Due soon", "Bald fällig"],
  };
  return text(locale, ...(labels[key] ?? labels.assigned));
}

export function hintLabel(locale: Locale, hint: Hint) {
  const { kind, desired, actual } = hint.signal;
  if (kind === "delivery_drift" && desired && actual) {
    return text(locale, `Expected ${desired} · Last completed job ${actual}`,
      `Soll ${desired} · Letzter abgeschlossener Job ${actual}`);
  }
  const labels: Record<string, [string, string]> = {
    delivery_drift: ["The deployed artifact differs from the target.", "Der letzte Job weicht vom Sollstand ab."],
    decision_conflict: ["Compare conflicting evidence.", "Widersprüchliche Belege vergleichen."],
    cross_repo_impact: ["Check dependencies in another repository.", "Abhängigkeiten in einem weiteren Repository prüfen."],
    job_failed: ["The observed job failed.", "Der beobachtete Job ist fehlgeschlagen."],
    effect_failed: ["A follow-up check failed.", "Eine Folgeprüfung ist fehlgeschlagen."],
    effect_unknown: ["An independent check is missing.", "Ein unabhängiger Nachweis fehlt."],
    delivery_gap: ["No successful run confirmed.", "Keine erfolgreiche Ausführung bestätigt."],
    delivery_evidence_gap: ["Runtime evidence is incomplete.", "Betriebsnachweise sind unvollständig."],
    evidence_changed: ["The source changed.", "Die Quelle hat sich geändert."],
    evidence_expired: ["The verification expired.", "Die Gültigkeit ist abgelaufen."],
    documentation_drift: ["Check linked documentation.", "Verknüpfte Dokumentation prüfen."],
    knowledge_gap: ["Review missing evidence.", "Fehlende Belege prüfen."],
  };
  return locale === "en" ? hint.text : labels[kind]?.[1] ?? text(locale, "Review evidence", "Belege prüfen");
}

export function hintTitle(locale: Locale, title: string) {
  if (locale !== "de") return title;
  return title.replace(/^Reviewed statement/, "Geprüfte Aussage").replace(/^Corrected statement/, "Korrigierte Aussage")
    .replace(/^Documented decision/, "Dokumentierte Entscheidung")
    .replace(/^Answer feedback:.*/, "Rückmeldung zu einer Antwort")
    .replace(/^Change in (.+) may affect (.+)$/, "Änderung in $1 betrifft möglicherweise $2")
    .replace(/^Documentation in (.+) may need an update$/, "Dokumentation in $1 prüfen");
}

export type PriorityView = "table" | "runs";
export function priorityViews(locale: Locale, workspace: string) {
  return (["table", "runs"] as const).map((view) => ({
    view,
    label: view === "table" ? text(locale, "Work items", "Aufgaben") : text(locale, "Runs", "Läufe"),
    href: scopedLink("/chat?area=work&work_view=" + view, workspace)!,
  }));
}

export function expandLabel(locale: Locale, truncated: boolean, count: number) {
  const label = truncated ? text(locale, "Show more", "Mehr anzeigen") : text(locale, "Show all", "Alle anzeigen");
  return label + " (" + count + ")";
}

export function coverageLabel(locale: Locale, page: Page<Hint>) {
  if (!page.partial) return "";
  const reasons = new Set(page.reasons);
  if (reasons.has("source")) return text(locale,
    "Some sources could not be checked. Review the available evidence.",
    "Einige Quellen konnten nicht geprüft werden. Prüfe die verfügbaren Belege.");
  if (reasons.has("timeout")) return text(locale,
    "The check timed out. Refresh to try again.", "Die Prüfung hat zu lange gedauert. Bitte erneut aktualisieren.");
  if (reasons.has("repositories")) return text(locale,
    "Too many repositories to check together. Review them in Code.",
    "Zu viele Repositories für eine gemeinsame Prüfung. Prüfe sie im Code-Bereich.");
  if (reasons.has("limit")) return text(locale,
    "Only a selection was checked or shown.", "Die Prüfung oder Anzeige umfasst nur eine Auswahl.");
  return text(locale, "Some updates may be missing.", "Einige Hinweise könnten fehlen.");
}
