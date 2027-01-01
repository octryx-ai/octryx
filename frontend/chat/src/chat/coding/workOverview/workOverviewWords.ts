import { text, type Locale } from "../../../i18n/index";
import type { WaitingReason } from "./workJobs";

type Pair = readonly [english: string, german: string];

const WORDS = {
  region: ["Agent work", "Agentenarbeit"],
  view: ["View", "Ansicht"],
  overview: ["Work overview", "Arbeitsübersicht"],
  sessions: ["Session list", "Sitzungsliste"],
  filter: ["Filter jobs", "Aufträge filtern"],
  allJobs: ["All jobs", "Alle Aufträge"],
  needsMe: ["Needs me", "Braucht mich"],
  needsMeHint: [
    "“Needs me” marks jobs that wait for a person. It does not check who is responsible.",
    "„Braucht mich“ kennzeichnet Aufträge, die auf einen Menschen warten. Die Zuständigkeit wird nicht geprüft.",
  ],
  nothingWaits: ["No job in this list waits for a person.", "Kein Auftrag in dieser Liste wartet auf einen Menschen."],
  next: ["Next action", "Nächster Schritt"],
  repositories: ["Repositories", "Repositorys"],
  noRepository: ["Not planned yet", "Noch nicht geplant"],
  agent: ["Agent", "Agent"],
  noAgent: ["No agent run yet", "Noch kein Agentenlauf"],
  runtime: ["Runs on", "Läuft auf"],
  assignee: ["Assignee", "Zuständig"],
  checks: ["Last checks", "Letzte Prüfungen"],
  cost: ["Actual cost", "Tatsächliche Kosten"],
  notLoaded: ["Not loaded yet", "Noch nicht geladen"],
  loading: ["Loading…", "Wird geladen…"],
  unavailable: ["Not available", "Nicht verfügbar"],
  notReported: ["Not reported", "Nicht gemeldet"],
  noCost: ["No usage recorded", "Keine Nutzung erfasst"],
  load: ["Load details", "Details laden"],
  reload: ["Load details again", "Details erneut laden"],
  open: ["Open session", "Sitzung öffnen"],
  runs: ["Agent runs", "Agentenläufe"],
  latestRun: ["Latest run", "Letzter Lauf"],
  earlierRun: ["Earlier run", "Früherer Lauf"],
  restarted: ["restarted", "neu gestartet"],
  startUnknown: ["start not reported", "Start nicht gemeldet"],
  chat: ["Open chat", "Chat öffnen"],
  newTab: ["opens in a new tab", "öffnet in neuem Tab"],
} satisfies Record<string, Pair>;

const REASONS: Record<WaitingReason, Pair> = {
  run_decision: ["The agent run waits for a decision", "Der Agentenlauf wartet auf eine Entscheidung"],
  blocked: ["The job is blocked", "Der Auftrag ist blockiert"],
  needs_replan: ["The plan is out of date", "Der Plan ist veraltet"],
  needs_human_review: ["The source evidence needs a review", "Die Quellnachweise müssen geprüft werden"],
  changes_requested: ["Changes were requested", "Änderungen wurden angefordert"],
  plan_review: ["The plan waits for a review", "Der Plan wartet auf eine Prüfung"],
  plan_questions: ["The plan needs clarification", "Der Plan braucht eine Klärung"],
  plan_draft: ["The plan is still a draft", "Der Plan ist noch ein Entwurf"],
  plan_replace: ["A new plan version is needed", "Eine neue Planversion ist nötig"],
  run_failed: ["The latest agent run failed", "Der letzte Agentenlauf ist fehlgeschlagen"],
  review: ["The change is ready for review", "Die Änderung ist bereit zur Prüfung"],
  ready_to_start: ["The approved plan has not been started", "Der freigegebene Plan wurde noch nicht gestartet"],
};

const LINKS: Record<string, Pair> = {
  "Open plan": ["Open plan", "Plan öffnen"],
  "Open Work item": ["Open Work item", "Vorgang öffnen"],
  "Open task chat": ["Open task chat", "Aufgaben-Chat öffnen"],
  "Open pull request": ["Open pull request", "Pull Request öffnen"],
};

const RUNTIMES: Record<string, Pair> = { local: ["Local", "Lokal"], remote: ["Remote", "Entfernt"] };

export type OverviewWord = keyof typeof WORDS;

export function overviewWord(locale: Locale, key: OverviewWord): string {
  return text(locale, ...WORDS[key]);
}

export function reasonWord(locale: Locale, reason: WaitingReason): string {
  return text(locale, ...REASONS[reason]);
}

export function linkWord(locale: Locale, label: string): string {
  return Object.hasOwn(LINKS, label) ? text(locale, ...LINKS[label]) : label;
}

/** A runtime the interface has no word for is shown as recorded. */
export function runtimeWord(locale: Locale, runtime: string): string {
  return Object.hasOwn(RUNTIMES, runtime) ? text(locale, ...RUNTIMES[runtime]) : runtime;
}

export function earlierRunsWord(locale: Locale, count: number): string {
  return text(locale, `${count} more earlier run${count === 1 ? "" : "s"}`,
    count === 1 ? "1 weiterer früherer Lauf" : `${count} weitere frühere Läufe`);
}
