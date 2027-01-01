import { providerKnowledge } from "../../../../features/providers/installedKnowledge";
// What a source's runs did and when the next one comes, in English and German. English comes from
// features/workspaceKnowledge/connectorFreshness; German follows the same facts and never adds one.
import { apiTimeOf } from "../../../../features/workspaceKnowledge/apiTime";
import {
  completedWithFailures, instanceSchedulerText, lastFullPassText, nextRunText, pageCountsText, runFailures, runModeText,
  runPageCounts, runResultText, withheldReasons, withheldText,
} from "../../../../features/workspaceKnowledge/connectorFreshness";
import type { InstanceScheduler, PageCounts } from "../../../../features/workspaceKnowledge/connectorFreshness";
import { scheduleOf } from "../../../../features/workspaceKnowledge/connectorConfig";
import { reasonText } from "../../../../features/workspaceKnowledge/connectorReasons";
import type {
  OutcomeKind, RunMode, RunReport, SourceConnector, SyncCursor, SyncRun,
} from "../../../../features/workspaceKnowledge/connectorTypes";
import { text } from "../../../../i18n/index";
import type { Locale } from "../../../../i18n/index";
import { gitRunCounts, gitRunCountsText } from "../gitRepositoryReport";
import type { ReasonNotice } from "../runReasonNotice";
import { REASON_DE, REASON_NOTICE_DE } from "./sourceReasonsDe";
import { dateTimeText, intervalWords, nounText, outcomeLabel } from "./sourceWords";

const GIT_SKIP_DE: Record<string, string> = {
  excluded: "ausgeschlossen", skipped_binary: "Binärdateien übersprungen", skipped_too_large: "zu große übersprungen",
  skipped_unsupported_path: "nicht unterstützte Pfade übersprungen", skipped_empty: "leere übersprungen",
  path_too_long: "zu lange Pfade übersprungen", skipped: "andere übersprungen",
};

/** A fixed reason code in words; a code without words is shown as the English fallback shows it. */
export function reasonWords(locale: Locale, reason: string | null | undefined): string {
  return locale === "de" && reason && REASON_DE[reason] ? REASON_DE[reason] : reasonText(reason);
}

export function noticeWords(locale: Locale, notice: ReasonNotice): ReasonNotice {
  const german = REASON_NOTICE_DE[notice.code];
  return locale === "de" && german ? { code: notice.code, ...german } : notice;
}

export function runResultWords(locale: Locale, run: Pick<SyncRun, "state" | "report">, kind: string): string {
  if (locale === "en") return runResultText(run, kind);
  const repository = run.report?.repository;
  if (repository?.partial) {
    const commit = repository.last_complete_commit;
    const previous = commit ? `Letzter vollständiger Commit: ${commit.slice(0, 12)}.` : "Kein vollständiger Commit erfasst.";
    const next = run.state === "budget_exhausted" ? "Zum Fortsetzen erneut ausführen." : "Fehlgeschlagene Elemente prüfen und erneut versuchen.";
    return `Repository-Import unvollständig. ${previous} ${next}`;
  }
  if (completedWithFailures(run)) {
    const { failed, deferred } = runFailures(run.report);
    const parts = [failed ? `${failed} fehlgeschlagen` : "", deferred ? `${deferred} zurückgestellt` : ""].filter(Boolean).join(", ");
    return `Der Lauf wurde mit Fehlern abgeschlossen (${nounText("de", kind, true)}: ${parts}). Er zählt nicht als vollständiger Durchlauf; `
      + "der nächste Lauf versucht es erneut.";
  }
  const fixed: Record<string, string> = {
    completed: "Der Lauf hat einen vollständigen Durchlauf abgeschlossen.",
    budget_exhausted: "Der Lauf hat seine Elementgrenze erreicht; zum Fortsetzen erneut ausführen.",
    failed: "Der Lauf wurde vorzeitig beendet; der Lesestand bleibt unverändert.",
    needs_configuration: "Der Lauf konnte nicht starten.",
  };
  return fixed[run.state] ?? `Der Lauf endete mit ${run.state}.`;
}

export function pageCountsWords(locale: Locale, kind: string, counts: PageCounts): string {
  return text(locale, pageCountsText(kind, counts),
    `${nounText("de", kind, true)}: ${counts.new} neu · ${counts.changed} geändert · ${counts.removed} entfernt · ${counts.withheld} zurückgehalten`);
}

export function gitCountsWords(locale: Locale, report: RunReport): string {
  if (locale === "en") return gitRunCountsText(report);
  return gitRunCounts(report)
    .map((part) => `${part.count} ${GIT_SKIP_DE[part.key] ?? outcomeLabel("de", part.key as OutcomeKind)}`).join(" · ");
}

export function runModeWords(locale: Locale, kind: string, report: RunReport | null | undefined): string | null {
  const english = runModeText(kind, report);
  if (locale === "en" || english === null) return english;
  const all = nounText("de", kind, true);
  const words: Record<RunMode, string> = {
    full: `Vollständiger Durchlauf: alle ${all} im Umfang aufgelistet`,
    incremental: `Inkrementell: zuerst geänderte ${all}, danach eine Auflistung des Umfangs`,
    incremental_fallback: "Vollständige Auflistung: die Änderungsabfrage schlug fehl, daher wurde der ganze Umfang aufgelistet",
  };
  const mode = words[report?.mode as RunMode];
  return report?.pass_completed === false ? `${mode} (Auflistung nicht beendet; der nächste Lauf setzt sie fort)` : mode;
}

export function lastFullPassWords(locale: Locale, kind: string, cursor: SyncCursor | null | undefined): string {
  if (locale === "en") return lastFullPassText(kind, cursor);
  const cleanAt = apiTimeOf(cursor?.last_completed_at);
  const base = cleanAt === null ? "Noch kein vollständiger Durchlauf abgeschlossen." : dateTimeText("de", cleanAt);
  const closed = apiTimeOf(cursor?.last_pass_closed_at);
  const failures = cursor?.last_pass_failures ?? 0;
  if (closed === null || !(failures > 0) || (cleanAt !== null && closed <= cleanAt)) return base;
  return `${base} Der am ${dateTimeText("de", closed)} beendete Durchlauf zählt nicht (fehlgeschlagen oder zurückgestellt: ${failures} `
    + `${nounText("de", kind, failures !== 1)}); der nächste Lauf versucht es erneut.`;
}

export function nextRunWords(locale: Locale, connector: SourceConnector, instance: InstanceScheduler, now = Date.now()): string {
  if (locale === "en") return nextRunText(connector, instance, now);
  const schedule = scheduleOf(connector);
  if (connector.state === "paused") return "Keine geplanten Synchronisierungen, solange die Quelle pausiert ist.";
  if (!schedule.enabled) return "Nicht geplant: Die Quelle wird nur über „Jetzt synchronisieren“ aktualisiert.";
  const every = `Alle ${intervalWords("de", schedule.interval_minutes)}`;
  if (instance === "off") {
    return `${every} ist eingestellt, aber geplante Läufe sind auf dieser Instanz ausgeschaltet. Nur „Jetzt synchronisieren“ aktualisiert die Quelle.`;
  }
  return `${every}; ${nextDueWords("de", connector, now)}.`;
}

/** "next run due now", its time, or that the stored time is not readable (never shown as due). */
export function nextDueWords(locale: Locale, connector: SourceConnector, now = Date.now()): string {
  const stored = scheduleOf(connector).next_run_at;
  const at = apiTimeOf(stored);
  if (stored && at === null) return text(locale, "next run time not readable", "Zeit des nächsten Laufs nicht lesbar");
  if (at === null || at <= now) return text(locale, "next run due now", "nächster Lauf jetzt fällig");
  return text(locale, `next due ${dateTimeText("en", at)}`, `nächster Lauf ${dateTimeText("de", at)}`);
}

export function instanceWords(locale: Locale, instance: InstanceScheduler): string {
  if (locale === "en" || instance === "unknown") return instanceSchedulerText(instance);
  return instance === "on" ? "Geplante Läufe sind auf dieser Instanz eingeschaltet."
    : "Die automatische Synchronisierung ist auf dieser Instanz ausgeschaltet; bis der Betrieb sie einschaltet, hilft nur „Jetzt synchronisieren“.";
}

/** Why restricted items are missing: the same three cases as withheldText, or null when none are withheld. */
export function withheldWords(locale: Locale, kind: string, report: RunReport | null | undefined): string | null {
  const english = withheldText(kind, report);
  if (locale === "en" || english === null) return english;
  const count = runPageCounts(report).withheld;
  const name = providerKnowledge.find((item) => item.kind === kind)?.sourceName ?? null;
  const where = name ? `in ${name}` : "im Quellsystem";
  const head = `Nicht indexiert: ${count} ${nounText("de", kind, count !== 1)} mit eingeschränktem Zugriff.`;
  const open = `Direkt ${where} öffnen.`;
  if (report?.acl_enforced === false) {
    return `${head} Dieser Workspace setzt die Berechtigungen ${name ? `aus ${name}` : "des Quellsystems"} nicht durch. ${open}`;
  }
  const reasons = withheldReasons(report);
  const why = report?.acl_enforced === true || (reasons.unresolved > 0 && !reasons.restricted)
    ? `Der Zugriff ist ${where} auf Personen beschränkt, die dieser Workspace keinem Mitglied zuordnen kann.`
    : `Der Zugriff ist ${where} beschränkt.`;
  return `${head} ${why} Die Inhalte werden zurückgehalten, statt allen angezeigt zu werden. ${open}`;
}
