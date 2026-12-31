import { providerKnowledge } from "../../../../features/providers/installedKnowledge";
// A source's reason, scope and cadence in English and German. English comes from
// features/workspaceKnowledge/sources/sourceState, which also decides the state; German only words that decision.
import { completedWithFailures } from "../../../../features/workspaceKnowledge/connectorFreshness";
import { scheduleOf } from "../../../../features/workspaceKnowledge/connectorConfig";
import { cursorText } from "../../../../features/workspaceKnowledge/connectorDisplay";
import type { SourceConnector, SyncCursor, SyncRun } from "../../../../features/workspaceKnowledge/connectorTypes";
import { isLocalSnapshot } from "../../../../features/workspaceKnowledge/gitRepositoryScope";
import { REST_KIND } from "../../../../features/workspaceKnowledge/rest/restSourceForm";
import { servedItemsText, sourceCadence, sourceContainer } from "../../../../features/workspaceKnowledge/sources/sourceState";
import type { SourceState } from "../../../../features/workspaceKnowledge/sources/sourceState";
import type { Locale } from "../../../../i18n/index";
import { reasonWords, runResultWords } from "./sourceRunText";
import { dateTimeText, intervalWords, nounText } from "./sourceWords";

const DAY = 24 * 60 * 60 * 1000;

const sentence = (words: string) => {
  const trimmed = words.trim().replace(/[.:;,\s]+$/, "");
  return trimmed ? `${trimmed.charAt(0).toUpperCase()}${trimmed.slice(1)}.` : "";
};

function exampleDe(run: SyncRun): string {
  const item = run.outcomes?.find((entry) => (entry.outcome === "failed" || entry.outcome === "deferred") && entry.reason);
  const reason = reasonWords("de", item?.reason).trim().replace(/\.$/, "");
  return reason ? ` Zum Beispiel: ${reason}.` : "";
}

function attentionDe(connector: SourceConnector, english: string): string {
  const run = connector.last_run;
  if (run && (run.state === "failed" || run.state === "needs_configuration")) {
    return sentence(reasonWords("de", run.reason)) || runResultWords("de", run, connector.kind);
  }
  if (run && (completedWithFailures(run) || run.report?.repository?.partial)) {
    return `${runResultWords("de", run, connector.kind)}${exampleDe(run)}`;
  }
  const failed = run?.state === "budget_exhausted" ? run.report?.failed ?? 0 : 0;
  if (run && failed > 0) {
    return `Der Lauf hat seine Elementgrenze erreicht; fehlgeschlagen: ${failed} ${nounText("de", connector.kind, failed !== 1)}. `
      + `Zum Fortsetzen erneut ausführen.${exampleDe(run)}`;
  }
  const release = providerKnowledge.find((item) => item.kind === connector.kind)?.releaseSync;
  if (release && connector.release_sync?.state === "needs_configuration") return release.de;
  if (connector.kind === REST_KIND) {
    return "Eingeschränkte Elemente werden zurückgehalten: Dieser Workspace setzt die Berechtigungen der Quelle nicht durch.";
  }
  // A reason this catalog does not know yet stays readable instead of being guessed.
  return english;
}

function staleDe(connector: SourceConnector, at: number, schedulingOn: boolean, now: number): string {
  const days = Math.max(0, Math.floor((now - at) / DAY));
  const age = days === 0 ? "Heute synchronisiert." : `Vor ${days} ${days === 1 ? "Tag" : "Tagen"} synchronisiert.`;
  if (isLocalSnapshot(connector)) return `${age} Nur ein neuer Upload des Launchers aktualisiert die Quelle.`;
  if (!schedulingOn && scheduleOf(connector).enabled) {
    return `${age} Die automatische Synchronisierung ist auf dieser Instanz ausgeschaltet; nur „Jetzt synchronisieren“ aktualisiert die Quelle.`;
  }
  return `${age} Ohne Zeitplan aktualisiert nur „Jetzt synchronisieren“ die Quelle.`;
}

export function stateReasonText(locale: Locale, connector: SourceConnector, state: SourceState, schedulingOn = true, now = Date.now()): string | null {
  if (locale === "en" || !state.reason) return state.reason;
  if (state.word === "Syncing") return "Wird mit der nächsten Synchronisierung fortgesetzt.";
  if (state.word === "Out of date" && state.lastSyncAt !== null) return staleDe(connector, state.lastSyncAt, schedulingOn, now);
  return state.word === "Needs attention" ? attentionDe(connector, state.reason) : state.reason;
}

export function cadenceText(locale: Locale, connector: SourceConnector): string {
  if (locale === "en") return sourceCadence(connector);
  if (isLocalSnapshot(connector)) return "vom Launcher hochgeladen";
  const schedule = scheduleOf(connector);
  return schedule.enabled ? `alle ${intervalWords("de", schedule.interval_minutes)}` : "manuell";
}

export function servedText(locale: Locale, connector: SourceConnector): string | null {
  const english = servedItemsText(connector);
  if (locale === "en" || english === null) return english;
  return `${connector.served_items} ${nounText("de", connector.kind, connector.served_items !== 1)}`;
}

/** What the source reads, on one line; names, keys and refs stay as they are. */
export function containerText(locale: Locale, connector: SourceConnector): string {
  if (locale === "en") return sourceContainer(connector);
  const scope = connector.scope ?? {};
  return providerKnowledge.find((item) => item.kind === connector.kind)?.summary(scope, true) ?? "";
}

export function cursorWords(locale: Locale, cursor: SyncCursor): string {
  if (locale === "en") return cursorText(cursor);
  if (cursor.pass_started_at) {
    return `Durchlauf ${cursor.pass_number} offen seit ${dateTimeText("de", cursor.pass_started_at)}; der nächste Lauf setzt ihn fort`;
  }
  if (!cursor.completed_passes) return "Noch kein Durchlauf";
  const passes = cursor.completed_passes === 1 ? "vollständiger Durchlauf" : "vollständige Durchläufe";
  return `${cursor.completed_passes} ${passes}, zuletzt ${dateTimeText("de", cursor.last_completed_at)}`;
}
