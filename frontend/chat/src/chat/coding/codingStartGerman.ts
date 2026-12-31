import type { Locale } from "../../i18n/index";

// German for the fixed words of the coding session start dialog, keyed by the English text the dialog owns.
// Work items, repositories, branches and server messages are data and stay as recorded.
const GERMAN = new Map<string, string>([
  ["Coding · Step 1: change plan", "Coding · Schritt 1: Änderungsplan"],
  ["Start coding session", "Coding-Sitzung starten"],
  ["A coding session starts with a change plan: choose the work item, describe the request and name the repositories " +
    "to change. The plan is created for review; the coding agent starts once the plan is approved.",
  "Eine Coding-Sitzung beginnt mit einem Änderungsplan: Wählen Sie den Vorgang, beschreiben Sie die Anforderung und nennen " +
    "Sie die zu ändernden Repositorys. Der Plan wird zur Prüfung erstellt; der Coding-Agent startet nach der Freigabe."],
  ["Create change plan and start", "Änderungsplan erstellen und starten"],
  ["Creating change plan...", "Änderungsplan wird erstellt…"],
  ["No work items available — import them in Work → Intake.",
    "Keine Vorgänge verfügbar. Importieren Sie sie unter Arbeit → Eingang."],
  ["No work items match the search.", "Kein Vorgang entspricht der Suche."],
  ["Close", "Schliessen"],
  ["Cancel", "Abbrechen"],
  ["Open Intake", "Eingang öffnen"],
  // The picker.
  ["Work Item selection", "Vorgang auswählen"],
  ["Work item", "Vorgang"],
  ["Search key, title, label, release...", "Schlüssel, Titel, Label, Release suchen…"],
  ["no status", "kein Status"],
  ["unassigned", "nicht zugewiesen"],
  ["unknown", "unbekannt"],
  ["Work state", "Arbeitsstatus"],
  ["no labels", "keine Labels"],
  // The scope fields.
  ["Coding Session scope", "Umfang der Coding-Sitzung"],
  ["Request", "Anforderung"],
  ["What the change plan should achieve. Prefilled from the work item; edit it to narrow the scope.",
    "Was der Änderungsplan erreichen soll. Aus dem Vorgang übernommen; passen Sie den Text an, um den Umfang einzugrenzen."],
  ["Repositories", "Repositorys"],
  ["One repository per line, named as in the Workspace's repositories.",
    "Ein Repository pro Zeile, benannt wie in den Repositorys des Workspace."],
  ["one repository per line", "ein Repository pro Zeile"],
  ["Known repositories", "Bekannte Repositorys"],
  ["Branch hints", "Branch-Vorgaben"],
  ["Optional. One branch per line, in the same order as the repositories.",
    "Optional. Ein Branch pro Zeile, in der Reihenfolge der Repositorys."],
  ["optional, one branch per repository", "optional, ein Branch pro Repository"],
  ["Planned files or paths", "Geplante Dateien oder Pfade"],
  ["Optional. Files or folders the change is expected to touch; used to check the scope.",
    "Optional. Dateien oder Ordner, die die Änderung voraussichtlich betrifft; damit wird der Umfang geprüft."],
  ["optional, one path per line", "optional, ein Pfad pro Zeile"],
  ["Validation commands", "Validierungsbefehle"],
  ["Commands that prove the change works, e.g. the test command. They become the plan's validation steps.",
    "Befehle, die zeigen, dass die Änderung funktioniert, z. B. der Testbefehl. Sie werden zu den Validierungsschritten des Plans."],
  ["one command per line", "ein Befehl pro Zeile"],
  ["Rollback plan", "Rollback-Plan"],
  ["Optional. How to undo the change; leave empty to generate a default.",
    "Optional. Wie sich die Änderung rückgängig machen lässt; leer lassen, um einen Standard zu erzeugen."],
  ["optional; default rollback is generated", "optional; ein Standard-Rollback wird erzeugt"],
  // What stops the form.
  ["Select a work item first.", "Wählen Sie zuerst einen Vorgang."],
  ["Add at least one repository. A coding session needs an explicit repository scope.",
    "Fügen Sie mindestens ein Repository hinzu. Eine Coding-Sitzung braucht einen ausdrücklichen Repository-Umfang."],
  ["Failed to create the change plan", "Der Änderungsplan konnte nicht erstellt werden"],
]);

/** A fixed text of the start dialog in the shown language; anything else, such as a server message, stays as it is. */
export function startText(locale: Locale, english: string): string {
  return locale === "de" ? GERMAN.get(english) ?? english : english;
}
