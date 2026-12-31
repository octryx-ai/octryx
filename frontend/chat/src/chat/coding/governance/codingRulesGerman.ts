import type { Locale } from "../../../i18n/index";

// German for the fixed words of the Coding rules table and its rule panel, keyed by the English text. Commands,
// patterns, policy titles and pipeline names are data and stay as written.
const GERMAN: Readonly<Record<string, string>> = {
  "the rules": "Regeln",
  "Coding rules": "Coding-Regeln",
  "No rule limits the coding agent in this Workspace.": "Keine Regel schränkt den Coding-Agenten in diesem Workspace ein.",
  // Columns and facts.
  What: "Was",
  Rule: "Regel",
  "Applies to": "Gilt für",
  Source: "Quelle",
  Pattern: "Muster",
  "Changed in": "Geändert unter",
  // What a rule does.
  "Path blocked": "Pfad gesperrt",
  "Argument blocked": "Argument gesperrt",
  "Argument required": "Argument erforderlich",
  "Command blocked": "Befehl gesperrt",
  "Action blocked": "Aktion gesperrt",
  "Needs approval": "Freigabe nötig",
  "Who approves": "Wer freigibt",
  Check: "Prüfung",
  with: "mit",
  "only with": "nur mit",
  "Four eyes: nobody approves their own request": "Vier Augen: Niemand gibt die eigene Anfrage frei",
  "Single admin: an admin may approve their own request": "Eine Admin-Person: Admins dürfen die eigene Anfrage freigeben",
  // Where it applies.
  Commands: "Befehle",
  "Changing files": "Dateien ändern",
  "Reading files": "Dateien lesen",
  "Reading and changing files": "Dateien lesen und ändern",
  Files: "Dateien",
  "Tool calls": "Tool-Aufrufe",
  "Plans, CI actions, policy changes": "Pläne, CI-Aktionen, Richtlinienänderungen",
  "Every change, warns": "Jede Änderung, warnt",
  "Every change, asks for a review": "Jede Änderung, verlangt eine Prüfung",
  "Every change, blocks": "Jede Änderung, blockiert",
  // Sources and the places a rule is changed.
  "Built-in": "Eingebaut",
  Policy: "Richtlinie",
  "Tool & approval policies": "Tool- und Freigaberichtlinien",
  "Approval rule": "Freigaberegel",
  "Delivery pipeline": "Bereitstellungspipeline",
  "Built in: applies to every Workspace": "Eingebaut: gilt für alle Workspaces",
  "This Workspace's command & file rules": "Befehls- und Dateiregeln dieses Workspace",
  "Not in a policy yet": "Noch in keiner Richtlinie",
  "A protected-path rule that is not in a policy yet": "Eine Regel für geschützte Pfade, die noch in keiner Richtlinie steht",
  "Workspace settings › Coding tools & devices": "Workspace-Einstellungen › Coding-Tools und Geräte",
  "Settings › Policies": "Einstellungen › Richtlinien",
  // The panel.
  "Add rule": "Regel hinzufügen",
  "Edit rule": "Regel bearbeiten",
  "Save rule": "Regel speichern",
  "Remove rule": "Regel entfernen",
  "Remove this rule?": "Diese Regel entfernen?",
  Cancel: "Abbrechen",
  "Kind of rule": "Art der Regel",
  "A command that starts with these words is refused.": "Ein Befehl, der mit diesen Wörtern beginnt, wird abgelehnt.",
  "This command is refused when it carries the argument.": "Dieser Befehl wird abgelehnt, wenn er das Argument enthält.",
  "This command is refused unless it carries the argument.": "Dieser Befehl wird abgelehnt, wenn das Argument fehlt.",
  "Reading or writing files that match the pattern is refused.":
    "Lesen und Schreiben von Dateien, die dem Muster entsprechen, wird abgelehnt.",
  "Path pattern (glob)": "Pfadmuster (Glob)",
  "Command (the words it starts with)": "Befehl (die Wörter, mit denen er beginnt)",
  Command: "Befehl",
  Argument: "Argument",
  "Enter the path pattern.": "Geben Sie das Pfadmuster ein.",
  "Enter the command.": "Geben Sie den Befehl ein.",
  "Enter one argument without spaces.": "Geben Sie ein Argument ohne Leerzeichen ein.",
  // Outcomes.
  "Rule added. It applies to the next tool call.": "Regel hinzugefügt. Sie gilt ab dem nächsten Tool-Aufruf.",
  "Rule saved. It applies to the next tool call.": "Regel gespeichert. Sie gilt ab dem nächsten Tool-Aufruf.",
  "Rule removed.": "Regel entfernt.",
  "Could not load the rules.": "Die Regeln konnten nicht geladen werden.",
};

/** A fixed text of the Coding rules table in the shown language; any other text stays as it is. */
export function rulesText(locale: Locale, english: string): string {
  return locale === "de" ? GERMAN[english] ?? english : english;
}

// Sources that carry a version or a pipeline's name after their fixed word ("Policy v12").
const NAMED_SOURCES = ["Policy", "Delivery pipeline"];

/** A row's source in the shown language; its version or pipeline name stays as recorded. */
export function sourceName(locale: Locale, source: string): string {
  const named = NAMED_SOURCES.find((word) => source.startsWith(`${word} `));
  return named ? `${rulesText(locale, named)}${source.slice(named.length)}` : rulesText(locale, source);
}
