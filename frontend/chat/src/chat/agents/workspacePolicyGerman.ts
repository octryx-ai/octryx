import type { Locale } from "../../i18n/index";

// German for the fixed words of Agents › Policy, keyed by the English text the model owns. Level names, aliases, tool
// names and policy sentences come from the server and are shown as sent.
const GERMAN: Readonly<Record<string, string>> = {
  // Sections and actions.
  Classification: "Klassifizierung",
  "Open the classification policy": "Klassifizierungsrichtlinie öffnen",
  "The classification policy could not be read: every level is locked down until a platform admin fixes it.":
    "Die Klassifizierungsrichtlinie konnte nicht gelesen werden: Jede Stufe bleibt gesperrt, bis ein Plattform-Admin sie korrigiert.",
  "No classification is set, so no level's rules apply: seat sessions are refused and Knowledge runs without the reranker and remote embeddings.":
    "Es ist keine Klassifizierung festgelegt, daher gelten keine Stufenregeln: Seat-Sitzungen werden abgelehnt, und die Wissenssuche läuft ohne Reranker und externe Embeddings.",
  "Models and budgets": "Modelle und Budgets",
  "Allowed company models": "Erlaubte Firmenmodelle",
  "No company model is allowed here.": "Hier ist kein Firmenmodell erlaubt.",
  Budgets: "Budgets",
  "No budget is set.": "Es ist kein Budget festgelegt.",
  "Limits & budgets": "Limits & Budgets",
  "Tool rules": "Werkzeugregeln",
  "Tool rules for agent clients": "Werkzeugregeln für Agenten-Clients",
  "No tool rule is set.": "Es ist keine Werkzeugregel festgelegt.",
  Connectors: "Konnektoren",
  "Loading the Workspace policy…": "Workspace-Richtlinie wird geladen…",
  "The server's answer was not a Workspace policy.": "Die Antwort des Servers war keine Workspace-Richtlinie.",
  "The server did not state the rules of this level.": "Der Server hat die Regeln dieser Stufe nicht angegeben.",
  "The server did not state the budgets.": "Der Server hat die Budgets nicht angegeben.",
  "The server did not state the allowed models.": "Der Server hat die erlaubten Modelle nicht angegeben.",
  "The server did not state the tool rules.": "Der Server hat die Werkzeugregeln nicht angegeben.",
  "The server did not state the connectors.": "Der Server hat die Konnektoren nicht angegeben.",
  // Platform policies.
  "Platform policies": "Plattformrichtlinien",
  "Platform policies for this Workspace": "Plattformrichtlinien für diesen Workspace",
  "Custom policies published by platform admins that can block agents in this Workspace.":
    "Von Plattform-Admins veröffentlichte eigene Richtlinien, die Agenten in diesem Workspace blockieren können.",
  "Hand-written": "Manuell geschrieben",
  "No platform policy blocks anything here.": "Keine Plattformrichtlinie blockiert hier etwas.",
  "Open in Policies →": "In Richtlinien öffnen →",
  "Test a request": "Anfrage testen",
  // Where a value comes from.
  "set for this Workspace": "für diesen Workspace festgelegt",
  "Instance default": "Instanzstandard",
  "not set": "nicht festgelegt",
  "set by a platform admin": "von einem Plattform-Admin festgelegt",
  "instance-wide setting": "instanzweite Einstellung",
  "built-in default": "integrierter Standard",
  "built-in baseline": "integrierte Grundeinstellung",
  // The level's rules (classificationPolicyModel RULE_COLUMNS).
  "Seat sessions": "Seat-Sitzungen",
  "Governed routing only": "Nur gesteuertes Routing",
  "Company models": "Firmenmodelle",
  Reranker: "Reranker",
  "Remote embeddings": "Externe Embeddings",
  "Log masking": "Log-Maskierung",
  "Device runs": "Geräteausführungen",
  "Transcript retention": "Aufbewahrung der Protokolle",
  allowed: "erlaubt",
  "not allowed": "nicht erlaubt",
  forbidden: "verboten",
  required: "erforderlich",
  "not required": "nicht erforderlich",
  on: "ein",
  off: "aus",
  "no company model": "kein Firmenmodell",
  "All admitted": "Alle zugelassenen",
  kept: "unbegrenzt aufbewahrt",
  none: "keiner",
  "read only": "nur lesen",
  "read and write": "lesen und schreiben",
  // Tool rules.
  blocked: "blockiert",
  "files blocked": "Dateien blockiert",
  rule: "Regel",
  "denied in the agent client": "im Agenten-Client abgelehnt",
  "asks first in the agent client": "fragt im Agenten-Client zuerst nach",
  // Budgets.
  "Per user and day": "Pro Person und Tag",
  "Per session": "Pro Sitzung",
  "Per request": "Pro Anfrage",
  "no limit": "kein Limit",
  // Why a model is not allowed.
  "not granted to this Workspace": "diesem Workspace nicht zugeteilt",
  "not in the classification policy's list for this level": "nicht in der Liste der Klassifizierungsrichtlinie für diese Stufe",
  "its data policy does not admit this level": "seine Datenrichtlinie lässt diese Stufe nicht zu",
  "denied for this Workspace by its model policy": "durch die Modellrichtlinie dieses Workspace abgelehnt",
  "the gateway states no data policy for it": "das Gateway gibt dafür keine Datenrichtlinie an",
  "the Workspace's data classification could not be verified": "die Datenklassifizierung des Workspace konnte nicht geprüft werden",
  "the Workspace's model policy could not be verified": "die Modellrichtlinie des Workspace konnte nicht geprüft werden",
  // The seat sentence.
  "The server did not state the seat state.": "Der Server hat den Seat-Zustand nicht angegeben.",
  "The Workspace allows seat sessions by default (public/internal data)":
    "Der Workspace erlaubt Seat-Sitzungen standardmässig (öffentliche/interne Daten)",
  "The Workspace does not allow seat sessions by default (confidential data or above)":
    "Der Workspace erlaubt Seat-Sitzungen standardmässig nicht (vertrauliche Daten oder höher)",
  "The Workspace allows seat sessions": "Der Workspace erlaubt Seat-Sitzungen",
  "The Workspace does not allow seat sessions": "Der Workspace erlaubt keine Seat-Sitzungen",
  "The seat switch is unknown": "Der Seat-Schalter ist unbekannt",
  // Refused reads.
  "No policy is shown: this server does not offer it yet, or you are not a member of this Workspace.":
    "Es wird keine Richtlinie angezeigt: Dieser Server bietet sie noch nicht an, oder Sie sind kein Mitglied dieses Workspace.",
  "Only members of this Workspace can see its policy.": "Nur Mitglieder dieses Workspace können seine Richtlinie sehen.",
  "the request failed": "die Anfrage ist fehlgeschlagen",
};

/** A fixed text of the Policy view in the shown language; a text without a German version stays as it is. */
export function policyText(locale: Locale, english: string): string {
  return locale === "de" ? GERMAN[english] ?? english : english;
}
