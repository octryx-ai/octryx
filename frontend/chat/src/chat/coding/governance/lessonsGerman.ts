import type { Locale } from "../../../i18n/index";

// German for the fixed words of Coding rules › Lessons and checks and › Agent checks, keyed by the English text.
// Conventions, rules, excerpts, names and reasons are data and stay as written.
const GERMAN: Readonly<Record<string, string>> = {
  "Lessons and checks": "Lektionen und Prüfungen",
  "Lessons and checks by state": "Lektionen und Prüfungen nach Status",
  "A mistake the team corrected twice becomes a proposed convention. Once approved, agents get it in their contract and the reviewers check it. An approver can instead have the review model draft it as a check; the team can switch any of them off.":
    "Ein Fehler, den das Team zweimal korrigiert hat, wird als Konvention vorgeschlagen. Nach der Freigabe erhalten Agenten sie in ihrem Auftrag, und die Prüfenden achten darauf. Freigebende können sie stattdessen vom Prüfmodell als Prüfung entwerfen lassen; das Team kann jede davon ausschalten.",
  "Nothing to decide: no correction has repeated yet.": "Nichts zu entscheiden: Noch keine Korrektur hat sich wiederholt.",
  "No approved checks.": "Keine freigegebenen Prüfungen.",
  "No rejected checks.": "Keine abgelehnten Prüfungen.",
  // Columns.
  Lesson: "Lektion",
  Kind: "Art",
  Evidence: "Nachweise",
  "Old instances": "Alte Fälle",
  Proof: "Beleg",
  State: "Status",
  Check: "Prüfung",
  "Applies to": "Gilt für",
  Severity: "Schweregrad",
  Version: "Version",
  Here: "Hier",
  On: "Ein",
  Off: "Aus",
  // Approvers.
  Approvers: "Freigebende",
  "Only the current approvers change who approves.": "Nur die aktuellen Freigebenden ändern, wer freigibt.",
  "The Workspace owner": "Owner des Workspace",
  "Owners and admins": "Owner und Admins",
  // Kinds and sources.
  Convention: "Konvention",
  "Linter rule": "Linter-Regel",
  "Pattern rule": "Musterregel",
  "Architecture boundary": "Architekturgrenze",
  "Regression test": "Regressionstest",
  "Design change": "Designänderung",
  "Platform rule": "Plattformregel",
  "fixed in review": "in Prüfung behoben",
  "change requested in review": "Änderung in Prüfung verlangt",
  "PR comment": "PR-Kommentar",
  "pipeline failure": "Pipeline-Fehler",
  revert: "Revert",
  "refused call": "abgelehnter Aufruf",
  "ignored in PR review": "in PR-Prüfung ignoriert",
  "refused in a session": "in einer Sitzung abgelehnt",
  "proposed from a session": "aus einer Sitzung vorgeschlagen",
  "Check being drafted": "Prüfung wird entworfen",
  "Proposed check": "Vorgeschlagene Prüfung",
  "The whole Workspace": "Der ganze Workspace",
  "Its repository": "Das zugehörige Repository",
  // Proof.
  "No proof needed": "Kein Beleg nötig",
  "A convention guides agents and reviewers; it runs no automatic check.":
    "Eine Konvention leitet Agenten und Prüfende an; sie führt keine automatische Prüfung aus.",
  Proven: "Belegt",
  "Proof failed": "Beleg fehlgeschlagen",
  "The check did not catch the past mistakes, or it flagged clean code.":
    "Die Prüfung hat die früheren Fehler nicht erkannt oder sauberen Code beanstandet.",
  Proving: "Wird belegt",
  "The platform runs the check on the past mistakes and on clean code.":
    "Die Plattform führt die Prüfung an früheren Fehlern und an sauberem Code aus.",
  "Not proven": "Nicht belegt",
  "The proof has not run yet.": "Der Beleg wurde noch nicht ausgeführt.",
  "Approve without proof": "Ohne Beleg freigeben",
  "Why without proof? (required, kept in the audit log)": "Warum ohne Beleg? (erforderlich, bleibt im Audit-Protokoll)",
  // States.
  Proposed: "Vorgeschlagen",
  Approved: "Freigegeben",
  Rejected: "Abgelehnt",
  Enforced: "Durchgesetzt",
  "Approved · warning": "Freigegeben · Warnung",
  "Switched off": "Ausgeschaltet",
  "In force": "In Kraft",
  "Waiting for approval": "Wartet auf Freigabe",
  Superseded: "Ersetzt",
  // Who may approve.
  "Only this Workspace's approvers approve (by default the Workspace owner; see Approvers above the list).":
    "Nur die Freigebenden dieses Workspace geben frei (standardmässig die Owner; siehe „Freigebende“ über der Liste).",
  "You made or changed this proposal, so a second person approves it.":
    "Sie haben diesen Vorschlag erstellt oder geändert, deshalb gibt ihn eine zweite Person frei.",
  "Only this Workspace's approvers approve (by default the Workspace owner; see Work › Coding rules › Lessons and checks › Approvers).":
    "Nur die Freigebenden dieses Workspace geben frei (standardmässig die Owner; siehe Coding-Regeln › Lektionen und Prüfungen › Freigebende).",
  "You wrote or changed this version, so a second person approves it.":
    "Sie haben diese Version geschrieben oder geändert, deshalb gibt sie eine zweite Person frei.",
  // Actions.
  Cancel: "Abbrechen",
  "Save change": "Änderung speichern",
  Reject: "Ablehnen",
  Approve: "Freigeben",
  "Switch off": "Ausschalten",
  "Switch on": "Einschalten",
  "Switch off here": "Hier ausschalten",
  "Switch on here": "Hier einschalten",
  Change: "Ändern",
  Open: "Öffnen",
  "Make it an agent check": "Als Agentenprüfung vorschlagen",
  "Its text becomes a proposed agent check the review bot runs on pull requests, once a second person approves it.":
    "Der Text wird als Agentenprüfung vorgeschlagen, die der Prüf-Bot an Pull Requests ausführt, sobald eine zweite Person sie freigibt.",
  "Draft as a check": "Als Prüfung entwerfen",
  "The review model drafts it as a check; approving the check then needs its proof.":
    "Das Prüfmodell entwirft sie als Prüfung; deren Freigabe braucht dann einen Beleg.",
  "Back to the convention": "Zurück zur Konvention",
  "Why not?": "Warum nicht?",
  "Why?": "Warum?",
  // The proposal's panel.
  "The check": "Die Prüfung",
  "What is wrong": "Was falsch ist",
  "Why it matters": "Warum es wichtig ist",
  "What to do instead (required)": "Was stattdessen zu tun ist (erforderlich)",
  "After your change a second person approves it.": "Nach Ihrer Änderung gibt eine zweite Person sie frei.",
  Message: "Meldung",
  "The message an agent gets": "Die Meldung, die ein Agent erhält",
  What: "Was",
  Why: "Warum",
  Instead: "Stattdessen",
  Draft: "Entwurf",
  "Where it lands": "Wo sie abgelegt wird",
  rule: "Regel",
  "It starts as a warning; it becomes an error once these are cleaned up.":
    "Sie beginnt als Warnung und wird zum Fehler, sobald diese Fälle bereinigt sind.",
  Decision: "Entscheidung",
  "The convention agents and reviewers get": "Die Konvention, die Agenten und Prüfende erhalten",
  "The convention (one rule, e.g. \"In shop/**/*.py: prices are integer cents\")":
    "Die Konvention (eine Regel, z. B. „In shop/**/*.py: prices are integer cents“)",
  "The review model drafts this check from the evidence; it appears here when it is ready.":
    "Das Prüfmodell entwirft diese Prüfung aus den Nachweisen; sie erscheint hier, sobald sie bereit ist.",
  // Agent checks.
  "Agent checks": "Agentenprüfungen",
  "Rules in words the review bot checks on every pull request they apply to, each as its own status check. A change is a new version; a second person approves it before it runs.":
    "Regeln in Worten, die der Prüf-Bot an jedem betroffenen Pull Request prüft, jede als eigener Statuscheck. Eine Änderung ist eine neue Version; eine zweite Person gibt sie frei, bevor sie läuft.",
  "The team's own checks run in every Workspace linked to it; the team's owners and admins decide on them. This Workspace's approver can switch one off for its pull requests.":
    "Die eigenen Prüfungen des Teams laufen in jedem verknüpften Workspace; Owner und Admins des Teams entscheiden darüber. Freigebende dieses Workspace können einzelne für dessen Pull Requests ausschalten.",
  "New check": "Neue Prüfung",
  "New agent check": "Neue Agentenprüfung",
  "No agent checks yet.": "Noch keine Agentenprüfungen.",
  Blocking: "Blockierend",
  Warning: "Warnung",
  "Blocking: a failure fails the pull request": "Blockierend: Ein Fehlschlag lässt den Pull Request scheitern",
  "Warning: reported, never blocks": "Warnung: wird gemeldet, blockiert nie",
  "Every repository": "Jedes Repository",
  "every file": "jede Datei",
  Name: "Name",
  "The rule, in words (what a pull request must or must not do)": "Die Regel in Worten (was ein Pull Request tun muss oder nicht tun darf)",
  "Repositories (comma-separated; empty: every repository of the Workspace)":
    "Repositorys (durch Kommas getrennt; leer: jedes Repository des Workspace)",
  "Paths (globs such as shop/*.py; empty: every changed file)": "Pfade (Globs wie shop/*.py; leer: jede geänderte Datei)",
  "A second person approves it before the review bot runs it.": "Eine zweite Person gibt sie frei, bevor der Prüf-Bot sie ausführt.",
  Rule: "Regel",
  "The rule": "Die Regel",
  Versions: "Versionen",
  "Propose this change": "Diese Änderung vorschlagen",
  "Propose the check": "Prüfung vorschlagen",
  "Switched off for this Workspace's pull requests.": "Für die Pull Requests dieses Workspace ausgeschaltet.",
  "Loading…": "Wird geladen…",
  "The request failed. Try again.": "Die Anfrage ist fehlgeschlagen. Versuchen Sie es erneut.",
};

/** A fixed text of the lessons and agent checks in the shown language; any other text stays as it is. */
export function lessonsText(locale: Locale, english: string): string {
  return locale === "de" ? GERMAN[english] ?? english : english;
}
