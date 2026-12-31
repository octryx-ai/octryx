// German words for the call agents' own failure messages; anything else (a network or server message) stays as sent.
import { text, type Locale } from "../../i18n/index";

const GERMAN_ERRORS: Record<string, string> = {
  "Failed to load configs": "Konfigurationen konnten nicht geladen werden",
  "Name is required": "Name ist erforderlich",
  "Failed to update": "Aktualisieren fehlgeschlagen",
  "Failed to create": "Erstellen fehlgeschlagen",
  "Save failed": "Speichern fehlgeschlagen",
  "Failed to delete": "Löschen fehlgeschlagen",
  "Delete failed": "Löschen fehlgeschlagen",
  "Test failed": "Test fehlgeschlagen",
};

export function callAgentErrorText(locale: Locale, error: string): string {
  return text(locale, error, Object.hasOwn(GERMAN_ERRORS, error) ? GERMAN_ERRORS[error] : error);
}

export type CallAgentTestResult = { final_response?: string; tools_used?: string[]; error?: string | null };

/** The outcome of a test run; the response, tool names and error are shown as sent. */
export function callAgentTestResultText(locale: Locale, result: CallAgentTestResult): string {
  const tools = result.tools_used?.join(", ");
  return text(locale,
    `Response: ${result.final_response}\n\nTools used: ${tools || "none"}\n\nError: ${result.error || "none"}`,
    `Antwort: ${result.final_response}\n\nVerwendete Tools: ${tools || "keine"}\n\nFehler: ${result.error || "keiner"}`);
}
