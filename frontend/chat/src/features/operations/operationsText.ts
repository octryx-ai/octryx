import type { Locale } from "../../i18n/index";

// German for the captions and errors the operations model writes itself. Server sentences and names pass through.
const GERMAN = new Map([
  ["Looping", "Schleife"], ["Jobs refused", "Aufträge abgelehnt"], ["Silent", "Ohne Rückmeldung"],
  ["Stalled job", "Auftrag hängt"], ["Needs you", "Eingabe nötig"], ["Waiting long", "Lange Wartezeit"],
  ["Stopped by emergency stop", "Durch Notstopp angehalten"], ["High cost", "Hohe Kosten"],
  ["Seat almost used up", "Lizenzkontingent fast erschöpft"], ["Problem", "Problem"],
  ["Loop detected · paused", "Schleife erkannt · pausiert"], ["Working", "In Arbeit"], ["Stopped", "Angehalten"],
  ["Paused", "Pausiert"], ["API cost, last 24 h", "API-Kosten, letzte 24 Std."],
  ["Seat: would cost via API (list price), last 24 h", "Lizenz: Kosten über API (Listenpreis), letzte 24 Std."],
  ["Operations could not be loaded.", "Der Betrieb konnte nicht geladen werden."],
  ["Choose a Workspace to see what runs in it.", "Wählen Sie einen Workspace, um dessen Läufe zu sehen."],
]);

const PAUSED_GERMAN = new Map([
  ["acceptance_timeout", "Abnahme dauerte zu lange"], ["action_failed", "Aktion fehlgeschlagen"],
  ["approval_timeout", "Genehmigung dauerte zu lange"], ["audience_unproven", "Empfang nicht bestätigt"],
  ["budget_limit", "Budgetlimit erreicht"], ["checks_failed", "Prüfungen weiterhin fehlgeschlagen"],
  ["content_blocked", "Inhalt blockiert"], ["documentation_missing", "Dokumentation fehlt"],
  ["environment_not_ready", "Umgebung nicht bereit"], ["evidence_unresolved", "Nachweise ungeklärt"],
  ["loop_limit", "Schleifenlimit erreicht"], ["needs_approval", "Änderung braucht Genehmigung"],
  ["needs_configuration", "Konfiguration nötig"], ["no_reply", "keine Antwort erhalten"],
  ["publish_unverified", "Veröffentlichung nicht bestätigt"], ["review_no_decision", "Review ohne Entscheidung"],
  ["runtime_failed", "Ausführungsort ausgefallen"], ["watch_timeout", "Warten auf den Merge dauerte zu lange"],
  ["workspace_dirty", "Ordner enthält nicht committete Änderungen"],
  ["pr_too_large", "Änderung zu gross für einen Pull Request"],
  ["emergency_stop", "durch Notstopp angehalten"], ["loop_detected", "nach einer Schleife automatisch pausiert"],
]);

export function opsText(locale: Locale, english: string): string {
  return locale === "de" ? GERMAN.get(english) ?? english : english;
}

/** `english` is the shared sentence of the pause reason; it also covers a reason without a translation. */
export function opsPausedText(locale: Locale, reasonCode: string, english: string): string {
  const reason = locale === "de" ? PAUSED_GERMAN.get(reasonCode) : undefined;
  return reason ? `Pausiert: ${reason}` : english;
}

/** The load error is kept as it was thrown and translated only when shown, so a language change loads nothing. */
export function opsErrorText(locale: Locale, message: string): string {
  const status = locale === "de" ? /^The request failed \((\d+)\)\.$/.exec(message)?.[1] : undefined;
  return status ? `Die Anfrage ist fehlgeschlagen (${status}).` : opsText(locale, message);
}
