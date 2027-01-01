// German for the Custom REST intake steps, keyed by the English text the models own. Drafts and errors keep the English
// sentence, so an open message follows the language. API names, roles, statuses and server sentences stay as sent.
import { text, useLocale, type Locale } from "../../../i18n/index";
import { SYNC_MODE_REFUSAL } from "./intakeSyncModel";
import { DOT_PATH_HINT } from "./restIntakeForm";
import type { SampleWords } from "./restIntakeSample";

const FIELDS: Record<string, string> = {
  Key: "Schlüssel", Title: "Titel", Id: "ID", Description: "Beschreibung", Type: "Typ", Priority: "Priorität",
  Reporter: "Gemeldet von", Assignee: "Zugewiesen an", Parent: "Übergeordnet", Updated: "Aktualisiert", Created: "Erstellt",
};

const PROBLEMS: Record<string, string> = {
  "Pick the role to read as: this operation's grants have a scope, and the scope is enforced as that role.":
    "Wähle die Rolle zum Lesen: Die Berechtigungen dieser Operation haben einen Geltungsbereich, der mit dieser Rolle durchgesetzt wird.",
  "No role is granted this operation, so nothing can be read. Grant it in Connections › REST APIs.":
    "Keine Rolle ist für diese Operation berechtigt, daher kann nichts gelesen werden. Erteile die Berechtigung unter Verbindungen › REST-APIs.",
  "A dot path has no spaces.": "Ein Punktpfad enthält keine Leerzeichen.",
  "A dot path has no empty step.": "Ein Punktpfad enthält keinen leeren Schritt.",
  "Use letters, digits and _ $ @ : - between the dots.": "Verwende zwischen den Punkten Buchstaben, Ziffern und _ $ @ : -.",
  "Name the status in the source.": "Gib den Status in der Quelle an.",
  "Pick the Octryx state.": "Wähle den Octryx-Status.",
  "This status is mapped twice.": "Dieser Status ist doppelt zugeordnet.",
  "The body is a JSON object, like {\"status\": \"{target_status}\"}.": "Der Body ist ein JSON-Objekt, zum Beispiel {\"status\": \"{target_status}\"}.",
  "The body is not valid JSON.": "Der Body ist kein gültiges JSON.",
  "Check the status mapping.": "Prüfe die Statuszuordnung.",
};

const REFUSALS: Record<string, string> = {
  "This operation's grants have a scope, so pick the role to read as. The scope is enforced as that role.":
    "Die Berechtigungen dieser Operation haben einen Geltungsbereich; wähle deshalb die Rolle zum Lesen. Der Geltungsbereich wird mit dieser Rolle durchgesetzt.",
  "This role has no grant on the list operation in this Workspace. Pick a granted role.":
    "Diese Rolle ist in diesem Workspace nicht für die Listenoperation berechtigt. Wähle eine berechtigte Rolle.",
  "This operation is not enabled on the API. Pick another list operation.":
    "Diese Operation ist in der API nicht aktiviert. Wähle eine andere Listenoperation.",
  "A source lists items with a read operation. Pick a read operation.":
    "Eine Quelle listet Einträge mit einer Leseoperation auf. Wähle eine Leseoperation.",
  "This API has no active connection for this Workspace. Add one in Connections › REST APIs.":
    "Diese API hat keine aktive Verbindung für diesen Workspace. Füge eine unter Verbindungen › REST-APIs hinzu.",
  "This REST API is not active. Activate it in Connections › REST APIs.":
    "Diese REST-API ist nicht aktiv. Aktiviere sie unter Verbindungen › REST-APIs.",
  "Pick a REST API this Workspace has a connection for.": "Wähle eine REST-API, für die dieser Workspace eine Verbindung hat.",
  "Pick an enabled write operation of the same API.": "Wähle eine aktivierte Schreiboperation derselben API.",
  "This source has no dry run. Use the preview instead.": "Diese Quelle hat keinen Probelauf. Verwende stattdessen die Vorschau.",
  "Pick the list operation.": "Wähle die Listenoperation.",
  "Pick one of the granted roles.": "Wähle eine der berechtigten Rollen.",
  "Arguments are names with values.": "Argumente sind Namen mit Werten.",
  "Map key, title and status: an item needs a stable key, a title and a status.":
    "Ordne Schlüssel, Titel und Status zu: Ein Eintrag braucht einen stabilen Schlüssel, einen Titel und einen Status.",
  "Each status maps to one Octryx state.": "Jeder Status wird genau einem Octryx-Status zugeordnet.",
  "Closed statuses are status names of at most 120 characters.": "Abgeschlossene Status sind Statusnamen mit höchstens 120 Zeichen.",
  "Pick the write operation of the same API.": "Wähle die Schreiboperation derselben API.",
  "The body is a JSON object.": "Der Body ist ein JSON-Objekt.",
  [SYNC_MODE_REFUSAL]: "Wähle eine der Synchronisierungen: dem Workflow folgen, nur Probelauf oder Schreiben.",
  "Pick a schedule or enter a valid cron expression.": "Wähle einen Zeitplan oder gib einen gültigen Cron-Ausdruck ein.",
  "Your session ended. Sign in again.": "Deine Sitzung ist beendet. Melde dich erneut an.",
  "Only a Workspace admin or owner can set up Work sources.": "Nur Admins und Eigentümer des Workspace können Arbeitsquellen einrichten.",
  "This intake no longer exists. Close the drawer and reload.": "Dieser Eingang existiert nicht mehr. Schliesse den Bereich und lade die Seite neu.",
  "The API did not answer as expected. Try again, or test the operation in Connections › REST APIs.":
    "Die API hat nicht wie erwartet geantwortet. Versuche es erneut oder teste die Operation unter Verbindungen › REST-APIs.",
  "The server did not accept this. Check the highlighted settings.":
    "Der Server hat dies nicht angenommen. Prüfe die hervorgehobenen Einstellungen.",
  "The request failed. Check your connection and try again.":
    "Die Anfrage ist fehlgeschlagen. Prüfe deine Verbindung und versuche es erneut.",
};

const GERMAN: Record<string, string> = {
  ...FIELDS,
  ...PROBLEMS,
  ...REFUSALS,
  [DOT_PATH_HINT]: "Ein Punktpfad in einen Datensatz: number, fields.summary oder state.name. Buchstaben, Ziffern und _ $ @ : - pro Schritt.",
};

const PATTERNS: Array<[RegExp, (part: string) => string]> = [
  [/^The role (.+) has no grant on this operation\. Pick one of the granted roles\.$/,
    (role) => `Die Rolle ${role} ist für diese Operation nicht berechtigt. Wähle eine der berechtigten Rollen.`],
  [/^(.+) is required: an item needs a key, a title and a status\.$/,
    (field) => `${FIELDS[field] ?? field} ist erforderlich: Ein Eintrag braucht einen Schlüssel, einen Titel und einen Status.`],
  [/^(.+): use a dot path, like fields\.summary\.$/, (field) => `${FIELDS[field] ?? field}: Verwende einen Punktpfad, zum Beispiel fields.summary.`],
  [/^The API refused the call \((.+)\)\. Check its connection and grants\.$/,
    (code) => `Die API hat den Aufruf abgelehnt (${code}). Prüfe ihre Verbindung und Berechtigungen.`],
];

const GERMAN_SAMPLE: SampleWords = {
  type: "Typ", reporter: "gemeldet von", assignee: "zugewiesen an", parent: "übergeordnet", labels: "Labels",
  incomplete: "ohne Schlüssel, Titel oder Status", outOfScope: "ausserhalb des Datenbereichs der Rolle",
};

/** The dry run's own words; undefined: the model's English ones. */
export const sampleWords = (locale: Locale): SampleWords | undefined => (locale === "de" ? GERMAN_SAMPLE : undefined);

/** A sentence of the models in the shown language; a text without a German version stays as it is. */
export function restIntakeText(locale: Locale, english: string): string {
  if (locale !== "de") return english;
  if (GERMAN[english]) return GERMAN[english];
  for (const [pattern, german] of PATTERNS) {
    const match = pattern.exec(english);
    if (match) return german(match[1]);
  }
  return english;
}

/** `t` takes both languages; `say` looks up a sentence the models own. */
export function useRestIntakeText() {
  const locale = useLocale();
  return {
    locale,
    t: (english: string, german: string) => text(locale, english, german),
    say: <T extends string | null | undefined>(english: T) => (english ? restIntakeText(locale, english) : english),
  };
}
