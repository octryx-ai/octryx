import type { Locale } from "../../../i18n/index";

// German for the fixed words of Coding › Delivery pipeline and its editor, keyed by the English text. Names a team
// gave its pipelines, stages and checks are data and stay as saved.
const GERMAN: Readonly<Record<string, string>> = {
  // The built-in stages, shown until a Workspace has its own pipeline.
  "Intake and repository resolution": "Eingang und Zuordnung der Repositorys",
  "Context collection": "Kontext sammeln",
  "Change plan generation": "Änderungsplan erstellen",
  "Policy preflight": "Richtlinien-Vorprüfung",
  "Branch/worktree creation": "Branch/Worktree erstellen",
  "Implementation iterations": "Umsetzung in Iterationen",
  "Local validation": "Lokale Validierung",
  "Diff review and policy post-check": "Diff-Prüfung und Richtlinien-Nachprüfung",
  "CI/CD execution": "CI/CD-Ausführung",
  "Human review feedback handling": "Rückmeldungen aus der Prüfung bearbeiten",
  "PR creation/update": "PR erstellen/aktualisieren",
  "Acceptance state and closeout": "Abnahme und Abschluss",
  // The cards.
  "the delivery pipeline": "Bereitstellungspipeline",
  "Delivery pipeline": "Bereitstellungspipeline",
  "built-in default": "eingebauter Standard",
  default: "Standard",
  "every Workspace": "alle Workspaces",
  "Sessions run these built-in steps without checks until the Workspace has its own pipeline.":
    "Sitzungen durchlaufen diese eingebauten Schritte ohne Prüfungen, bis der Workspace eine eigene Pipeline hat.",
  "Create the Workspace pipeline": "Workspace-Pipeline erstellen",
  "needs review": "Prüfung nötig",
  reviewed: "geprüft",
  approved: "freigegeben",
  "Edit stages": "Schritte bearbeiten",
  "Checks on every change": "Prüfungen bei jeder Änderung",
  Remove: "Entfernen",
  // The checks.
  "PR size": "PR-Grösse",
  "File size": "Dateigrösse",
  "Test evidence": "Testnachweis",
  "Docs touched": "Dokumentation angepasst",
  "Branch naming": "Branch-Benennung",
  "Dependency change": "Geänderte Abhängigkeiten",
  "The repository's test command ran green in this session": "Der Testbefehl des Repositorys lief in dieser Sitzung erfolgreich",
  "Docs change with the code": "Die Dokumentation ändert sich mit dem Code",
  "Build files changed": "Build-Dateien wurden geändert",
  warn: "warnt",
  review: "Prüfung",
  block: "blockiert",
  "Add check": "Prüfung hinzufügen",
  Check: "Prüfung",
  "When it fails": "Bei Fehlschlag",
  Warn: "Warnen",
  "Reviewer must confirm": "Prüfende Person muss bestätigen",
  Block: "Blockieren",
  "Changed lines": "Geänderte Zeilen",
  "Lines per file": "Zeilen pro Datei",
  "Branch pattern": "Branch-Muster",
  "Enter the changed lines.": "Geben Sie die Anzahl geänderter Zeilen ein.",
  "Enter the lines per file.": "Geben Sie die Anzahl Zeilen pro Datei ein.",
  "Enter the branch pattern.": "Geben Sie das Branch-Muster ein.",
  "Could not load the delivery pipeline.": "Die Bereitstellungspipeline konnte nicht geladen werden.",
  "Could not add the check.": "Die Prüfung konnte nicht hinzugefügt werden.",
  "Could not remove the check.": "Die Prüfung konnte nicht entfernt werden.",
  // The editor.
  "Edit pipeline": "Pipeline bearbeiten",
  "New pipeline": "Neue Pipeline",
  "Coding pipeline": "Coding-Pipeline",
  "Save pipeline": "Pipeline speichern",
  "Create pipeline": "Pipeline erstellen",
  Name: "Name",
  Description: "Beschreibung",
  "Review status": "Prüfstatus",
  "Your team's review state for this pipeline. Stored as text; new pipelines start as needs_review.":
    "Der Prüfstatus Ihres Teams für diese Pipeline. Als Text gespeichert; neue Pipelines beginnen mit needs_review.",
  Active: "Aktiv",
  "A pipeline run without an explicit pipeline uses the most recently updated active one.":
    "Ein Lauf ohne ausdrücklich gewählte Pipeline verwendet die zuletzt aktualisierte aktive.",
  Steps: "Schritte",
  "The steps cannot be shown until the stages JSON under Advanced (JSON) is fixed.":
    "Die Schritte können erst angezeigt werden, wenn das JSON der Schritte unter „Erweitert (JSON)“ korrigiert ist.",
  "Checked steps are saved as the pipeline's required steps. Add, remove or reorder steps in the stages JSON.":
    "Ausgewählte Schritte werden als Pflichtschritte der Pipeline gespeichert. Im JSON der Schritte fügen Sie Schritte hinzu, entfernen oder ordnen sie.",
  "The step definitions and run controls behind the form. Leave the defaults if unsure.":
    "Die Definitionen der Schritte und die Laufsteuerung hinter dem Formular. Belassen Sie im Zweifel die Standardwerte.",
  Stages: "Schritte",
  Controls: "Steuerung",
  "Ordered steps of a coding session; each entry needs a key and a label, e.g. {\"key\": \"intake\", \"label\": \"Intake\"}.":
    "Geordnete Schritte einer Coding-Sitzung; jeder Eintrag braucht „key“ und „label“, z. B. {\"key\": \"intake\", \"label\": \"Intake\"}.",
  "Which run controls operators get: pause, resume, cancel (true or false).":
    "Welche Steuerung die Betreibenden erhalten: pause, resume, cancel (true oder false).",
  "Give the pipeline a name.": "Geben Sie der Pipeline einen Namen.",
  "Fix the highlighted fields under Advanced (JSON) before saving.":
    "Korrigieren Sie vor dem Speichern die markierten Felder unter „Erweitert (JSON)“.",
  "Failed to save coding pipeline": "Die Coding-Pipeline konnte nicht gespeichert werden",
  // The drawer around the editor.
  "Discard unsaved changes?": "Nicht gespeicherte Änderungen verwerfen?",
  "Saving...": "Wird gespeichert…",
  Cancel: "Abbrechen",
  Close: "Schliessen",
  "Advanced (JSON)": "Erweitert (JSON)",
  "Needs a fix": "Korrektur nötig",
  "Not valid JSON. Check quotes, commas and brackets.": "Kein gültiges JSON. Prüfen Sie Anführungszeichen, Kommas und Klammern.",
  "Must be a JSON object, for example {}.": "Muss ein JSON-Objekt sein, zum Beispiel {}.",
  "Must be a JSON list, for example [].": "Muss eine JSON-Liste sein, zum Beispiel [].",
};

/** A fixed text of the Delivery pipeline page in the shown language; any other text stays as it is. */
export function pipelineText(locale: Locale, english: string): string {
  return locale === "de" ? GERMAN[english] ?? english : english;
}
