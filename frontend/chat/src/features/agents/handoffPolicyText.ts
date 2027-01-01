// The words of the "Automatic handoff" card in both languages. The model owns the English sentences; what the server
// says itself is shown as sent.
import { text, type Locale } from "../../i18n/index";
import { boardLoadErrorText } from "./agentBoardModel";
import {
  policyExplanation, policyProblems, policySaveErrorText, workStateExplanation, type HandoffPolicy, type PolicyRefusalWords,
} from "./handoffPolicyModel";

/** Outcomes are kept as values, so an open message follows the language. */
export type PolicyLoadProblem = { kind: "unreadable" } | { kind: "failed"; error: unknown };
export type PolicySaveOutcome = { kind: "saved" } | { kind: "unreadable" } | { kind: "unreachable" }
  | { kind: "refused"; status: number; body: unknown };

const GERMAN_REFUSALS: PolicyRefusalWords = {
  fields: {
    mode: "Modus",
    auto_threshold_pct: "Schwelle des haltenden Agenten",
    require_spare_pct: "Erforderliches freies Kontingent",
    allowed_requesters: "Wer automatisch übernehmen darf",
    push: "Unfertige Arbeit wird übergeben als",
    auto_trigger_pct: "Selbst übergeben bei",
    offer_timeout_minutes: "Angebot geht weiter nach",
  },
  codes: {
    invalid_handoff_mode: "der Modus muss „Jede Übergabe bestätigen“ oder „Automatisch übergeben“ sein",
    invalid_percentage: "ein Prozentwert liegt ausserhalb des Bereichs (Schwelle 1 bis 100, freies Kontingent 0 bis 99)",
    invalid_allowed_requesters: "übernehmen dürfen entweder Mitglieder oder nur Admins und Eigentümer",
    invalid_push_mode: "unfertige Arbeit wird als Branch, nur als Bundle oder gar nicht übergeben",
    invalid_minutes: "die Angebotszeit muss zwischen 1 und 1440 Minuten liegen",
    unknown_field: "der Server kennt eines der Felder nicht",
    agent_gateway_policy_invalid: "die gespeicherte Agenten-Gateway-Richtlinie des Workspace ist fehlerhaft; ein Admin muss sie korrigieren",
  },
  refusedValue: "ein Wert wurde abgelehnt",
  forbidden: "nur Admins und Eigentümer des Workspace können die Übergaberichtlinie ändern",
  notFound: "dieser Workspace wurde nicht gefunden, oder Sie sind dort nicht Mitglied",
  failed: "die Anfrage ist fehlgeschlagen",
  notSaved: "Nicht gespeichert",
};

const GERMAN_PROBLEMS: Record<string, string> = {
  "The allowance threshold must be a number from 1 to 100.": "Die Kontingentschwelle muss eine Zahl von 1 bis 100 sein.",
  "The required spare allowance must be a number from 0 to 99.": "Das erforderliche freie Kontingent muss eine Zahl von 0 bis 99 sein.",
  "The automatic handoff trigger must be a number from 1 to 100.": "Der Auslöser der automatischen Übergabe muss eine Zahl von 1 bis 100 sein.",
  "The offer time must be from 1 to 1440 minutes.": "Die Angebotszeit muss zwischen 1 und 1440 Minuten liegen.",
};

export const policyProblemTexts = (locale: Locale, policy: HandoffPolicy): string[] =>
  policyProblems(policy).map((english) => text(locale, english, GERMAN_PROBLEMS[english] ?? english));

const LOAD_FAILED = "The handoff policy could not be loaded: ";

export function policyLoadProblemText(locale: Locale, problem: PolicyLoadProblem): string {
  if (problem.kind === "unreadable") {
    return text(locale, "The server's answer was not a handoff policy.", "Die Antwort des Servers war keine Übergaberichtlinie.");
  }
  const english = boardLoadErrorText(problem.error, "handoff policy");
  if (locale !== "de") return english;
  if (english.startsWith(LOAD_FAILED)) return `Die Übergaberichtlinie konnte nicht geladen werden: ${english.slice(LOAD_FAILED.length)}`;
  return english.startsWith("Only members")
    ? "Nur Mitglieder dieses Workspace können seine Agententafel sehen."
    : "Es wird keine Übergaberichtlinie angezeigt: Dieser Server bietet die Agententafel noch nicht an, oder Sie sind kein Mitglied dieses Workspace.";
}

export function policySaveText(locale: Locale, outcome: PolicySaveOutcome): string {
  switch (outcome.kind) {
    case "saved":
      return text(locale, "Saved. The handoff policy applies to the next takeover request.",
        "Gespeichert. Die Übergaberichtlinie gilt ab der nächsten Übernahmeanfrage.");
    case "unreadable":
      return text(locale, "Not saved: the server's answer was not a handoff policy.",
        "Nicht gespeichert: Die Antwort des Servers war keine Übergaberichtlinie.");
    case "unreachable":
      return text(locale, "Not saved: the request did not reach the server.",
        "Nicht gespeichert: Die Anfrage hat den Server nicht erreicht.");
    default:
      return locale === "de" ? policySaveErrorText(outcome.status, outcome.body, GERMAN_REFUSALS)
        : policySaveErrorText(outcome.status, outcome.body);
  }
}

function germanExplanation(policy: HandoffPolicy): string[] {
  if (policy.mode === "confirm") {
    return [
      "Jede Übernahme wartet, bis die empfangende Person (oder ein Workspace-Admin) sie unter Agenten → Reservierungen und Übergaben bestätigt.",
      "Agenten können anfragen, aber nie selbst bestätigen.",
    ];
  }
  const who = policy.allowedRequesters === "members" ? "vom Agenten eines beliebigen Workspace-Mitglieds"
    : "vom Agenten eines Workspace-Admins oder -Eigentümers";
  const next = policy.offerTimeoutMinutes !== null
    ? `; fragt dieser Agent nicht innerhalb von ${policy.offerTimeoutMinutes} Minuten an, geht das Angebot an den nächsten.` : ".";
  return [
    `Eine Übernahme, die ${who} angefragt wird, bestätigt Octryx ohne eine Person, aber nur, wenn alle diese Bedingungen erfüllt sind:`,
    `der haltende Agent ist am Limit, hat mindestens ${policy.autoThresholdPct} % seines Wochenkontingents verbraucht, ist gestoppt oder meldet sich seit mehr als 10 Minuten nicht;`,
    `der anfragende Agent hat höchstens ${100 - policy.requireSparePct} % seines eigenen Kontingents verbraucht;`,
    "für den Vorgang wurde eine Übergabe geschrieben.",
    "Andernfalls wartet die Übernahme wie im Bestätigungsmodus auf eine Person.",
    "Octryx übergibt einen Vorgang nie an einen Agenten, der nicht danach gefragt hat. Braucht ein haltender Agent eine Übergabe, "
      + `wird der Vorgang dem Agenten mit dem grössten freien Kontingent angeboten${next}`
      + " Er wechselt erst, wenn ein Agent die Übernahme anfragt.",
  ];
}

function germanWorkState(policy: HandoffPolicy): string[] {
  const lines: string[] = [];
  if (policy.autoTriggerPct !== null) {
    lines.push(`Bei ${policy.autoTriggerPct} % des Fünf-Stunden- oder Wochenkontingents eines Seats (bei gesteuerten Sitzungen: des Tagesbudgets) speichert der Launcher des Agenten selbst Arbeitsstand und Übergabe und stellt eine Übernahmeanfrage, einmal pro Überschreitung; der Vorgang wird angeboten, nie zugewiesen, bis ein Agent danach fragt.`);
  }
  if (policy.push === "branch") lines.push("Nicht committete Arbeit wird als WIP-Branch in das registrierte Repository des Workspace gepusht oder, wenn das nicht möglich ist, als Bundle auf Octryx abgelegt.");
  if (policy.push === "bundle_only") lines.push("Nicht committete Arbeit wird als Git-Bundle auf Octryx abgelegt; ins Repository wird nichts gepusht.");
  if (policy.push === "off") lines.push("Nicht committete Arbeit wird nur in einen lokalen WIP-Branch committet; sie verlässt den Rechner nicht.");
  return lines;
}

/** What the server will do with these values, one line each. */
export const policyExplanationTexts = (locale: Locale, policy: HandoffPolicy): string[] => (locale === "de"
  ? [...germanExplanation(policy), ...germanWorkState(policy)]
  : [...policyExplanation(policy), ...workStateExplanation(policy)]);
