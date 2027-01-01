// The words of the source access overview, in English and German.
import { formatLocaleNumber, text } from "../../../i18n/index";
import type { Locale } from "../../../i18n/index";
import type { StatusTone } from "../../../layout/StatusLabel";
import type { AccessCount, AccessFinding, AccessSummary, ConnectorAccess } from "./connectorAccess";

export type VerifyState = "ready" | "syncing" | "paused" | "busy" | "unsupported";
export type ReasonWords = (locale: Locale, reason: string) => string;

export const FINDING_TONE: Record<AccessFinding, StatusTone> = {
  unresolved: "problem", withheld: "attention", incomplete: "attention", unreported: "neutral",
};

export function findingLabel(locale: Locale, finding: AccessFinding): string {
  const words: Record<AccessFinding, string> = {
    unresolved: text(locale, "Permission check failed", "Berechtigungsprüfung fehlgeschlagen"),
    withheld: text(locale, "Withheld", "Zurückgehalten"),
    incomplete: text(locale, "Sync incomplete", "Synchronisierung unvollständig"),
    unreported: text(locale, "Not reported", "Nicht gemeldet"),
  };
  return words[finding];
}

/** A count in words: "Not reported" is never shown as 0, and 0 from an unfinished sync is only "0 so far". */
export function countText(locale: Locale, count: AccessCount): string {
  if (count === null) return text(locale, "Not reported", "Nicht gemeldet");
  const value = formatLocaleNumber(locale, count.value);
  if (!count.atLeast) return value;
  return count.value === 0 ? text(locale, "0 so far", "Bisher 0") : text(locale, `At least ${value}`, `Mindestens ${value}`);
}

export function servedCountText(locale: Locale, served: number | null): string {
  return formatLocaleNumber(locale, served, {}, text(locale, "Not reported", "Nicht gemeldet"));
}

function withheldDetail(locale: Locale, row: ConnectorAccess): string {
  if (row.enforced !== false) {
    return text(locale, "Restricted in the source system, so these items are not indexed.",
      "Im Quellsystem eingeschränkt, daher werden diese Elemente nicht indexiert.");
  }
  return text(locale, "Restricted in the source system. This Workspace does not enforce source permissions, so these items are not indexed.",
    "Im Quellsystem eingeschränkt. Dieser Workspace setzt Quellberechtigungen nicht durch, daher werden diese Elemente nicht indexiert.");
}

function incompleteDetail(locale: Locale, row: ConnectorAccess, reasonWords: ReasonWords): string {
  if (row.incomplete === "failed") {
    const reason = row.reason ? reasonWords(locale, row.reason).trim().replace(/\.$/, "") : "";
    return reason ? text(locale, `The last sync failed: ${reason}.`, `Die letzte Synchronisierung ist fehlgeschlagen: ${reason}.`)
      : text(locale, "The last sync failed without a reported reason.", "Die letzte Synchronisierung ist ohne gemeldeten Grund fehlgeschlagen.");
  }
  if (row.incomplete === "open") {
    return text(locale, "The source is not fully listed yet, so counts can still rise.",
      "Die Quelle ist noch nicht vollständig aufgelistet, die Zahlen können noch steigen.");
  }
  return text(locale, "The last sync left failed or deferred items; the next sync retries them.",
    "Die letzte Synchronisierung hat fehlgeschlagene oder zurückgestellte Elemente hinterlassen; die nächste versucht es erneut.");
}

function unreportedDetail(locale: Locale, row: ConnectorAccess): string {
  if (row.neverSynced) return text(locale, "Never synced, so nothing is known about its permissions.",
    "Nie synchronisiert, daher ist über die Berechtigungen nichts bekannt.");
  if (row.snapshot) return text(locale, "Uploaded by the launcher; uploads report no source permissions.",
    "Vom Launcher hochgeladen; Uploads melden keine Quellberechtigungen.");
  return text(locale, "The server did not report every permission count. A missing count does not mean zero.",
    "Der Server hat nicht alle Berechtigungszahlen gemeldet. Eine fehlende Zahl bedeutet nicht null.");
}

export function findingDetail(locale: Locale, row: ConnectorAccess, finding: AccessFinding, reasonWords: ReasonWords): string {
  if (finding === "unresolved") {
    return text(locale, "Who may read these items could not be determined, so they are not shown to anyone.",
      "Wer diese Elemente lesen darf, konnte nicht ermittelt werden. Sie werden niemandem angezeigt.");
  }
  if (finding === "withheld") return withheldDetail(locale, row);
  return finding === "incomplete" ? incompleteDetail(locale, row, reasonWords) : unreportedDetail(locale, row);
}

export function summaryText(locale: Locale, summary: AccessSummary): string {
  const { sources, affected } = summary;
  if (!affected) {
    return text(locale, "Every source completed its last sync and reported no withheld items and no failed permission checks.",
      "Jede Quelle hat ihre letzte Synchronisierung abgeschlossen und weder zurückgehaltene Elemente noch fehlgeschlagene Berechtigungsprüfungen gemeldet.");
  }
  return text(locale, `${affected} of ${sources} ${sources === 1 ? "source has" : "sources have"} access findings.`,
    `${affected} von ${sources} ${sources === 1 ? "Quelle" : "Quellen"} mit Hinweisen zum Zugriff.`);
}

export function verifyLabel(locale: Locale, state: VerifyState): string {
  return state === "syncing" ? text(locale, "Checking…", "Wird geprüft…") : text(locale, "Check permissions", "Berechtigungen prüfen");
}

/** Why the check cannot start now, or what it does. */
export function verifyHint(locale: Locale, state: VerifyState): string {
  if (state === "syncing") return text(locale, "A sync of this source is running.", "Eine Synchronisierung dieser Quelle läuft.");
  if (state === "paused") return text(locale, "Resume the source to check it.", "Zum Prüfen die Quelle fortsetzen.");
  if (state === "busy") return text(locale, "Wait for the current action.", "Auf die laufende Aktion warten.");
  return text(locale, "Runs a normal sync that reads the source's permissions again.",
    "Startet eine normale Synchronisierung, die die Berechtigungen der Quelle erneut liest.");
}
