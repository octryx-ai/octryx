import { text } from "../../../i18n/index";
import type { Locale } from "../../../i18n/index";
import type { StructuredProfileSettings } from "./structuredGraphApi";
import {
  FINDING_PLACES, LINE_LISTS, linesToList, linesToTicketPatterns, parseDocument, RESET_CONFIRMATION, SAVE_CONFIRMATION,
} from "./structuredProfileModel";
import type { FindingKind, ProfileForm } from "./structuredProfileModel";

const GERMAN_FIELDS: Partial<Record<keyof ProfileForm, { label: string; hint: string }>> = {
  parameterHeaders: { label: "Spaltentitel für Parameternamen", hint: "z. B. Parameter, Einstellung" },
  defaultHeaders: { label: "Spaltentitel für Standardwerte", hint: "z. B. Standard, Standardwert" },
  descriptionHeaders: { label: "Spaltentitel für Beschreibungen", hint: "z. B. Beschreibung, Details" },
  allowedHeaders: { label: "Spaltentitel für zulässige Werte", hint: "z. B. Mögliche Werte, Zulässige Werte" },
  variantPatterns: { label: "Muster für Variantendateien", hint: "reguläre Ausdrücke mit den Gruppen base und variant" },
  placeholderSources: { label: "Quelldateien für Platzhalter", hint: "Dateinamensmuster, z. B. *_config.properties" },
  files: { label: "Konfigurationsdateien", hint: "" },
};

const GERMAN_CHECKS: Record<FindingKind, string> = {
  undocumented: "Wenn das Handbuch die Einstellung unter einem anderen Spaltentitel dokumentiert, ergänzen Sie ihn hier.",
  unknownSection: "Prüfen Sie das Format dieser Datei und ob sie mit dem Handbuch verglichen wird.",
  deviation: "Prüfen Sie, ob diese Titel die Spalte mit dem dokumentierten Standardwert benennen.",
  placeholder: "Prüfen Sie, ob die Datei, die den Platzhalter definiert, hier aufgeführt ist.",
  inconsistency: "Wenn diese Dateien Varianten voneinander sind, beschreiben Sie sie hier mit einem Muster.",
  unused: "Prüfen Sie, ob jede Datei, die den Parameter setzen kann, hier aufgeführt ist.",
};

export function findingPlace(locale: Locale, kind: FindingKind): { field: keyof ProfileForm; label: string; hint: string } {
  const place = FINDING_PLACES[kind];
  return { field: place.field, label: text(locale, place.label, GERMAN_FIELDS[place.field]?.label ?? place.label),
    hint: text(locale, place.hint, GERMAN_CHECKS[kind]) };
}

export const lineLists = (locale: Locale) => LINE_LISTS.map((list) => ({
  field: list.field,
  label: text(locale, list.label, GERMAN_FIELDS[list.field]?.label ?? list.label),
  hint: text(locale, list.hint, GERMAN_FIELDS[list.field]?.hint ?? list.hint),
}));

export function documentProblem(locale: Locale, source: string): string | null {
  const { error } = parseDocument(source);
  if (!error || locale === "en") return error;
  try {
    JSON.parse(source);
    return "Das Profil muss ein JSON-Objekt sein.";
  } catch (err) {
    return `Kein gültiges JSON: ${err instanceof Error ? err.message : String(err)}`;
  }
}

export function ticketProblem(locale: Locale, lines: string): string | null {
  const { error } = linesToTicketPatterns(lines);
  if (!error || locale === "en") return error;
  const malformed = (line: string) => line.indexOf(" = ") <= 0 || !line.slice(line.indexOf(" = ") + 3).trim();
  const seen = new Set<string>();
  for (const line of linesToList(lines)) {
    if (malformed(line)) return `Die Zeile „${line}“ der Ticketmuster braucht die Form „Typ = Muster“.`;
    const name = line.slice(0, line.indexOf(" = ")).trim();
    if (seen.has(name)) return `Der Tickettyp ${name} ist doppelt aufgeführt.`;
    seen.add(name);
  }
  return error;
}

const GERMAN_BUILD_STATES: Record<string, string> = {
  pending: "eingeplant", running: "in Arbeit", completed: "abgeschlossen", failed: "fehlgeschlagen",
};

export function profileCopy(locale: Locale) {
  const t = (english: string, german: string) => text(locale, english, german);
  return {
    loading: t("Loading…", "Wird geladen…"),
    loadFailed: (reason: string) => t(`The profile could not be loaded: ${reason}`, `Das Profil konnte nicht geladen werden: ${reason}`),
    title: t("Extraction profile", "Extraktionsprofil"),
    source: (settings: StructuredProfileSettings) => (settings.source === "workspace"
      ? t(`This workspace uses its own profile ${settings.profile_id} (revision ${settings.revision}).`,
        `Dieser Workspace nutzt sein eigenes Profil ${settings.profile_id} (Revision ${settings.revision}).`)
      : t(`This workspace uses the instance default profile ${settings.profile_id}.`,
        `Dieser Workspace nutzt das Standardprofil der Instanz ${settings.profile_id}.`)),
    intro: t("It tells the rule-based extractors which table headers, files and patterns to read.",
      "Es legt fest, welche Spaltentitel, Dateien und Muster die regelbasierte Extraktion liest."),
    rights: t("Only a workspace admin or owner can change it.", "Nur Admins oder Owner des Workspace können es ändern."),
    lists: t("Common lists", "Häufige Listen"),
    onePerLine: t("one per line", "ein Eintrag pro Zeile"),
    files: t("Configuration files", "Konfigurationsdateien"),
    glob: (index: number) => t(`File glob ${index}`, `Dateimuster ${index}`),
    format: (index: number) => t(`File format ${index}`, `Dateiformat ${index}`),
    judged: t("judged against the manual", "mit dem Handbuch vergleichen"),
    remove: t("Remove", "Entfernen"),
    removeRule: (index: number) => t(`Remove file rule ${index}`, `Dateiregel ${index} entfernen`),
    addRule: t("Add file rule", "Dateiregel hinzufügen"),
    comments: t("Comment characters per format", "Kommentarzeichen je Format"),
    commentsHint: t("(separated by spaces)", "(durch Leerzeichen getrennt)"),
    tickets: t("Ticket patterns", "Ticketmuster"),
    ticketsHint: t("(Type = regular expression; one per line)", "(Typ = regulärer Ausdruck; ein Eintrag pro Zeile)"),
    json: t("Profile document (JSON)", "Profildokument (JSON)"),
    fixJson: t("Fix the JSON before using the form.", "Korrigieren Sie das JSON, bevor Sie das Formular verwenden."),
    validate: t("Validate", "Prüfen"),
    save: t("Save and re-extract", "Speichern und neu extrahieren"),
    reset: t("Return to instance default", "Zum Standard der Instanz zurückkehren"),
    confirmSave: t(SAVE_CONFIRMATION, "Beim Speichern des Profils wird jede Ebene des strukturierten Graphen dieses Workspace neu extrahiert "
      + "(Handbuch, Konfiguration, Betrieb). Bis der Aufbau abgeschlossen ist, zeigen der Graph und der Bericht „Handbuch und Wirklichkeit“ "
      + "nur, was das neue Profil bereits extrahiert hat. Fortfahren?"),
    confirmReset: t(RESET_CONFIRMATION, "Zum Standardprofil der Instanz zurückkehren? Auch dabei wird jede Ebene des strukturierten Graphen "
      + "dieses Workspace neu extrahiert. Fortfahren?"),
    valid: (id: string) => t(`Valid: this document builds as ${id}.`, `Gültig: Dieses Dokument wird als ${id} aufgebaut.`),
    notSaved: t("Not saved.", "Nicht gespeichert."),
    saved: (id: string, state: string) => t(`Saved as ${id}; re-extraction of every layer is ${state}.`,
      `Gespeichert als ${id}; Neuextraktion aller Ebenen: ${GERMAN_BUILD_STATES[state] ?? state}.`),
    back: t("Back to the finding", "Zurück zum Befund"),
    history: t("Profile history", "Profilverlauf"),
    revision: (revision: number, detail: string) => t(`Revision ${revision}: ${detail}`, `Revision ${revision}: ${detail}`),
    returned: t("returned to the instance default", "zum Standard der Instanz zurückgekehrt"),
  };
}
