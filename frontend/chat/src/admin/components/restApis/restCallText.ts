import { currentText } from "../observability/opsText";
import { restErrorView } from "./restErrorsModel";
import { TEST_CODE_WORDS } from "./restTestCallModel";

// German words of the REST API calls page. The codes and the English words stay with their models, which the
// test call shares; roles, field names, values and the API's own error text are data and never translated.

const GERMAN_CODES: Readonly<Record<string, string>> = {
  not_granted: "Für Ihre Rollen nicht freigegeben",
  scope_violation: "Außerhalb Ihres Datenbereichs",
  write_phase_2: "Schreiben abgelehnt (damals noch nicht verfügbar)",
  capability_exceeded: "Dieser Lauf darf hier nicht schreiben",
  invalid_arguments: "Argumente passen nicht",
  no_connection: "Keine Verbindung",
  auth_config: "Authentifizierung unvollständig",
  invalid_cursor: "Unbekannter Cursor",
  scope_filter_unavailable: "Der Ergebnisfilter konnte die Antwort nicht prüfen",
  host_changed: "Hätte den Host der Verbindung verlassen",
  egress_refused: "Durch die Egress-Richtlinie abgelehnt",
  request_failed: "Anfrage fehlgeschlagen",
  http_error: "Die API hat mit einem Fehler geantwortet",
};

export function callCodeText(code: string): string | undefined {
  const words = TEST_CODE_WORDS[code];
  return words && currentText(words, GERMAN_CODES[code] ?? words);
}

const GERMAN_ERRORS: Readonly<Record<string, string>> = {
  "Only platform admins manage REST APIs.": "Nur Plattform-Administratoren verwalten REST-APIs.",
  "This item no longer exists. Reload the list.": "Dieser Eintrag existiert nicht mehr. Laden Sie die Liste neu.",
  "The request failed.": "Die Anfrage ist fehlgeschlagen.",
};

/** Why the calls could not be loaded; a message of the server itself is shown as sent. */
export function callsErrorText(failure: unknown): string {
  const { text } = restErrorView(failure);
  return currentText(text, Object.hasOwn(GERMAN_ERRORS, text) ? GERMAN_ERRORS[text] : text);
}
