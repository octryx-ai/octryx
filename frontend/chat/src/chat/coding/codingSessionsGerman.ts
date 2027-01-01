import type { Locale } from "../../i18n/index";

// German for the fixed words of Coding › Sessions, keyed by the English text the presenters own. Keys, titles,
// repositories and branches are data and stay as recorded.
const GERMAN: Readonly<Record<string, string>> = {
  // Filter tabs, actions and hints.
  All: "Alle",
  Running: "Laufend",
  "Review ready": "Bereit zur Prüfung",
  Blocked: "Blockiert",
  Completed: "Abgeschlossen",
  "Add rule": "Regel hinzufügen",
  "Start coding session": "Coding-Sitzung starten",
  "Session filter": "Sitzungsfilter",
  "Filter sessions": "Sitzungen filtern",
  "Coding Sessions": "Coding-Sitzungen",
  "coding sessions": "Coding-Sitzungen",
  "Search sessions, repos, branches...": "Sitzungen, Repositorys, Branches suchen…",
  "Search Coding Sessions": "Coding-Sitzungen durchsuchen",
  "Select a Workspace first": "Wählen Sie zuerst einen Workspace",
  "Work items could not be loaded": "Vorgänge konnten nicht geladen werden",
  "Import work items first": "Importieren Sie zuerst Vorgänge",
  "Failed to load Coding Sessions": "Coding-Sitzungen konnten nicht geladen werden",
  "Approved Work Plan required before the coding agent can start.":
    "Der Coding-Agent kann erst mit einem freigegebenen Änderungsplan starten.",
  "Failed to start coding agent execution": "Der Coding-Agent konnte nicht gestartet werden",
  "Load again": "Erneut laden",
  Phase: "Phase",
  "All phases": "Alle Phasen",
  Repository: "Repository",
  "All repositories": "Alle Repositorys",
  "No coding session matches these filters": "Keine Coding-Sitzung entspricht diesen Filtern",
  "Clear filters": "Filter zurücksetzen",
  // Empty queues.
  "No matches": "Keine Treffer",
  "The search looks at work item keys, titles, repositories and branches. Clear it to see the whole queue.":
    "Durchsucht werden Schlüssel und Titel der Vorgänge, Repositorys und Branches. Leeren Sie die Suche, um die ganze Liste zu sehen.",
  "Clear search": "Suche leeren",
  "Open all sessions": "Alle Sitzungen öffnen",
  "Open Work": "Arbeit öffnen",
  "No coding session is running.": "Es läuft keine Coding-Sitzung.",
  "A session appears here while the agent implements or tests a change.":
    "Eine Sitzung erscheint hier, während der Agent eine Änderung umsetzt oder testet.",
  "Review queue": "Zur Prüfung",
  "No coding session is waiting for review.": "Keine Coding-Sitzung wartet auf eine Prüfung.",
  "A session appears here when its code is ready for review or its pull request is open (Work → Pull requests). Plans waiting for a reviewer's decision are listed under Work → Plans · Waiting for review.":
    "Eine Sitzung erscheint hier, wenn ihr Code bereit zur Prüfung oder ihr Pull Request offen ist (Arbeit → Pull Requests). Pläne, die auf eine Entscheidung warten, stehen unter Arbeit → Pläne.",
  History: "Verlauf",
  "No coding session is completed yet.": "Noch keine Coding-Sitzung ist abgeschlossen.",
  "Completed sessions are the history of finished work: the work item is done or closed. Each keeps its change plan, evidence, checks and audit trail for later review.":
    "Abgeschlossene Sitzungen sind der Verlauf erledigter Arbeit: Der Vorgang ist erledigt oder geschlossen. Änderungsplan, Nachweise, Prüfungen und Audit-Protokoll bleiben für spätere Prüfungen erhalten.",
  "Blocked queue": "Blockiert",
  "No known blocked coding session.": "Keine blockierte Coding-Sitzung bekannt.",
  "No coding session is blocked.": "Keine Coding-Sitzung ist blockiert.",
  "A session appears here when it needs a person: a failed check or preflight blocker, requested changes, a source change after the plan was approved, or stale source evidence. Open the session to see the blocker, then resolve it on the work item in Work or by creating a new change plan.":
    "Eine Sitzung erscheint hier, wenn sie einen Menschen braucht: bei einer fehlgeschlagenen Prüfung oder Vorprüfung, angeforderten Änderungen, einer Änderung in der Quelle nach der Planfreigabe oder veralteten Quellnachweisen. Öffnen Sie die Sitzung, um das Hindernis zu sehen, und beheben Sie es am Vorgang unter Arbeit oder mit einem neuen Änderungsplan.",
  "Get started": "Erste Schritte",
  "No work items to code on yet.": "Noch keine Vorgänge für Coding vorhanden.",
  "Coding works on work items imported in Work. Work plans and reviews a task; Coding carries it out. Import work items in Work → Intake, then start a coding session here.":
    "Coding arbeitet an Vorgängen, die unter Arbeit importiert wurden. Arbeit plant und prüft eine Aufgabe; Coding führt sie aus. Importieren Sie Vorgänge unter Arbeit → Eingang und starten Sie dann hier eine Coding-Sitzung.",
  Sessions: "Sitzungen",
  "No coding session yet.": "Noch keine Coding-Sitzung.",
  // A work item without a session.
  "Coding Session detail": "Details der Coding-Sitzung",
  "Work Item": "Vorgang",
  "no coding session": "keine Coding-Sitzung",
  "Open Work Item": "Vorgang öffnen",
  "No coding session yet": "Noch keine Coding-Sitzung",
  "This work item has no coding session yet.": "Dieser Vorgang hat noch keine Coding-Sitzung.",
  "A coding session starts with a change plan that names the repositories to change. Start a coding session to create it. The cockpit does not show a different task in its place.":
    "Eine Coding-Sitzung beginnt mit einem Änderungsplan, der die zu ändernden Repositorys nennt. Starten Sie eine Coding-Sitzung, um ihn zu erstellen. Es wird keine andere Aufgabe stattdessen angezeigt.",
  // States and phases on a session card.
  draft: "Entwurf",
  planned: "geplant",
  approved: "freigegeben",
  implementing: "in Umsetzung",
  testing: "im Test",
  "review ready": "bereit zur Prüfung",
  "pr open": "PR offen",
  blocked: "blockiert",
  "needs replan": "neue Planung nötig",
  "needs human review": "Prüfung durch Menschen nötig",
  "changes requested": "Änderungen angefordert",
  completed: "abgeschlossen",
  cancelled: "abgebrochen",
  "Ready to plan": "Bereit zur Planung",
  Planning: "Planung",
  "Ready to implement": "Bereit zur Umsetzung",
  Implementing: "Umsetzung",
  Validating: "Validierung",
  Reviewing: "Prüfung",
  "Not reported": "Nicht gemeldet",
  // The next step on a session card.
  "Resolve blockers or ask for clarification": "Hindernisse beheben oder nachfragen",
  "Create a change plan and select repositories": "Änderungsplan erstellen und Repositorys auswählen",
  "Capture implementation plan": "Umsetzungsplan erfassen",
  "Assign repository profile": "Repository-Profil zuweisen",
  "Create governed branch/workspace": "Gesteuerten Branch/Arbeitsbereich erstellen",
  "Apply code changes and stream progress": "Codeänderungen umsetzen und Fortschritt melden",
  "Run required checks and collect evidence": "Erforderliche Prüfungen ausführen und Nachweise sammeln",
  "Prepare pull request or review package": "Pull Request oder Prüfpaket vorbereiten",
  "Review PR and handle feedback": "PR prüfen und Rückmeldungen bearbeiten",
  "Audit final evidence": "Abschliessende Nachweise prüfen",
  "Inspect session evidence": "Nachweise der Sitzung ansehen",
};

/** A fixed text of the Sessions page in the shown language; a text without a German version stays as it is. */
export function sessionsText(locale: Locale, english: string): string {
  return locale === "de" ? GERMAN[english] ?? english : english;
}
