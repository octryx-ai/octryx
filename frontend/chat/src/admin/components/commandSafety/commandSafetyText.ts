// The words of the command safety page that belong to a server key: the server words its fixed checks in English, German
// names them by key, and a check or outcome this UI does not know is shown as sent.
import { text as t, type Locale } from "../../../i18n/index";
import { OUTCOME_TEXT, type Check } from "./commandSafetyModel";

const CHECK_DE: Record<string, { label: string; description: string }> = {
  exec_policy: { label: "Blockierte Befehlsmuster",
    description: "Blockiert die unten aufgeführten Muster; in schreibgeschützten Läufen werden nur die erlaubten Listen ohne Rückfrage ausgeführt." },
  secret_access: { label: "Zugriff auf Geheimnisse",
    description: "Befehle, die Geheimnisse lesen (Ausgabe von Umgebungsvariablen, Schlüsseldateien, Geheimnisspeicher)." },
  command_guardrail: { label: "Inhaltsrichtlinien für Befehle",
    description: "Fragt vor einem Befehl nach, der Zugangsdaten oder interne IP-Adressen enthält (die mitgelieferten Inhaltsrichtlinien für Befehle)." },
  llm_risk: { label: "KI-Risikoprüfung", description: "Ein Modell bewertet den Befehl mit 0–100." },
};
const OUTCOME_DE: Record<string, string> = { block: "Blockieren", ask: "Eine Person fragen" };

export const checkLabel = (check: Pick<Check, "key" | "label">, locale: Locale) => t(locale, check.label, CHECK_DE[check.key]?.label ?? check.label);

export const checkDescription = (check: Pick<Check, "key" | "description">, locale: Locale) =>
  t(locale, check.description, CHECK_DE[check.key]?.description ?? check.description);

export function outcomeText(outcome: string, locale: Locale): string {
  const english = OUTCOME_TEXT[outcome]?.text ?? outcome;
  return t(locale, english, OUTCOME_DE[outcome] ?? english);
}
