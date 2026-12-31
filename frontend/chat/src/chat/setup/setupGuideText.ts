import { text, type Locale } from "../../i18n/index";
import type { SetupStepKey, SetupStepStatus } from "./setupGuideModel";

export const STEP_DE: Record<SetupStepKey, readonly [string, string, string]> = {
  workspace: ["Arbeitsbereich erstellen", "Erstelle einen Team-Arbeitsbereich oder wähle oben einen aus. Der private Arbeitsbereich ist nur für dich.", "Arbeitsbereiche öffnen"],
  connectors: ["System verbinden", "Richte die Verbindung ein, über die dein Team auf ein System zugreift.", "Verbindungen öffnen"],
  sources: ["Wissensquelle hinzufügen", "Wähle die Inhalte aus, die im Arbeitsbereich durchsuchbar sein sollen.", "Quellen öffnen"],
  models: ["Modelle einrichten", "Prüfe den Anbieter und wähle ein Standardmodell, das für deine Daten freigegeben ist.", "Anbieter öffnen"],
  sso: ["Einmalanmeldung einrichten", "Ermögliche die Anmeldung über den Identitätsanbieter deiner Organisation.", "Anmeldung und SSO öffnen"],
  roles: ["Zugriff vergeben", "Wähle die Mitglieder des Arbeitsbereichs und ihre Rollen.", "Zugriffsrechte öffnen"],
  agents: ["Agenten auswählen", "Nutze für die erste Frage den integrierten Assistenten. Eigene Agenten kannst du später erstellen.", "Agenten öffnen"],
};

export const STATE_DE: Record<SetupStepStatus, string> = {
  done: "Erledigt", open: "Offen", attention: "Prüfen", skipped: "Übersprungen", unknown: "",
};

// The server's fixed reasons (backend services/setup_guide/onboarding_status.py), by their English sentence.
const REASON_DE: Record<string, string> = {
  "Start a server runner or use an approved device in chat.":
    "Starte einen Server-Runner oder nutze im Chat ein freigegebenes Gerät.",
  "This workspace restricts server runs. Check device access in chat.":
    "Serverläufe sind in diesem Arbeitsbereich eingeschränkt. Prüfe den Gerätezugriff im Chat.",
  "No server runner is available right now. Check again or use an approved device.":
    "Zurzeit ist kein Server-Runner verfügbar. Prüfe erneut oder nutze ein freigegebenes Gerät.",
  "No model is allowed for this Workspace, so its agents cannot answer.":
    "Für diesen Arbeitsbereich ist kein Modell erlaubt. Seine Agenten können deshalb nicht antworten.",
  "Uses a shared connection of the platform.": "Verwendet eine gemeinsame Verbindung der Plattform.",
  "The last connection test failed; open the connection and test it again.":
    "Der letzte Verbindungstest ist fehlgeschlagen. Öffne die Verbindung und teste sie erneut.",
  "The connection has not been tested yet; test it before Workspaces use it.":
    "Die Verbindung wurde noch nicht getestet. Teste sie, bevor Arbeitsbereiche sie verwenden.",
  "The last sync of a source failed; open Sources and sync it again.":
    "Die letzte Synchronisierung einer Quelle ist fehlgeschlagen. Öffne die Quellen und synchronisiere sie erneut.",
  "A source is set up but has not synced yet; run it once.":
    "Eine Quelle ist eingerichtet, aber noch nicht synchronisiert. Führe sie einmal aus.",
  "Choose a Workspace to check this step.": "Wähle einen Arbeitsbereich, um diesen Schritt zu prüfen.",
};

/** A reason that names a model or a problem in its own words stays as sent. */
export function reasonText(locale: Locale, reason: string): string {
  return text(locale, reason, REASON_DE[reason] ?? reason);
}

export const TARGET_DE:Record<string, string> = {
  chatDevice: "Chat öffnen", workspaceModels: "Workspace-Modelle öffnen", modelOrder: "Standard und Ersatzmodelle öffnen", providers: "Anbieter öffnen",
};
