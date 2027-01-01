import { presentation } from "../../../../providers/presentation";
// Phased workflow graph: node families, action and condition words, edge tones, labels and box subtitles.
import { modelDisplayName } from "../../../../features/header/runDetailsFacts";
import { getLocale } from "../../../../i18n/index";
import { countOf, orWord, say, sayWords, type Words } from "./canvasText";
import type { PhasedEdge, PhasedNode } from "./phasedWorkflowModel";
import type { EdgeTone, GraphBox, NodeFamily } from "./phasedGraphTypes";

const FAMILY_LABELS: Record<NodeFamily, Words> = {
  start: ["Start", "Start"],
  agent: ["Agent phase", "Agentenphase"],
  parallel: ["Parallel work", "Parallele Arbeit"],
  action: ["Platform action", "Plattformaktion"],
  person: ["Person decides", "Person entscheidet"],
  wait: ["Waits", "Wartet"],
  check: ["Check", "Prüfung"],
  decision: ["Decision", "Entscheidung"],
  subflow: ["Sub-workflow", "Unter-Workflow"],
  end: ["End", "Ende"],
};

const KIND_FAMILY: Record<string, NodeFamily> = {
  start: "start",
  phase: "agent",
  review: "agent",
  parallel_work: "parallel",
  platform_action: "action",
  user_confirmation: "person",
  user_conversation: "person",
  approval: "person",
  pause: "person",
  watch: "wait",
  gate: "check",
  decision: "decision",
  sub_workflow: "subflow",
  outcome: "end",
};

const KIND_LABELS: Record<string, Words> = {
  review: ["Independent review", "Unabhängige Prüfung"],
  user_confirmation: ["User confirms", "Person bestätigt"],
  user_conversation: ["Ask the user", "Rückfrage an die Person"],
  approval: ["Approval", "Freigabe"],
  pause: ["Paused for the requester", "Pausiert für die anfragende Person"],
  watch: ["Waits for", "Wartet auf"],
};

export function nodeFamily(kind: string): NodeFamily {
  return KIND_FAMILY[kind] ?? "check";
}

export function familyLabel(family: NodeFamily): string {
  return sayWords(FAMILY_LABELS[family]);
}

export function kindLabelOf(kind: string): string {
  return KIND_LABELS[kind] ? sayWords(KIND_LABELS[kind]) : familyLabel(nodeFamily(kind));
}

const words = (value: string) => value.replace(/[._]+/g, " ").trim();

// Platform actions in plain words; an unknown one reads as its code in words.
const ACTION_WORDS: Record<string, Words> = {
  ...presentation("actions"),
  "work.create_stories": ["Creates the planned stories", "Erstellt die geplanten Storys"],
  "scm.create_branch": ["Creates a branch", "Erstellt einen Branch"],
  "scm.push": ["Pushes the commits", "Pusht die Commits"],
  "scm.open_pr": ["Opens a pull request", "Öffnet einen Pull Request"],
  "scm.merge_pr": ["Merges the pull request", "Merged den Pull Request"],
  "workspace.prepare": ["Prepares the working folder", "Bereitet den Arbeitsordner vor"],
};

const runs = (what: string) => say(`Runs ${what}`, `Führt ${what} aus`);

export function actionWords(action: string | undefined): string {
  if (!action) return say("Calls a platform tool", "Ruft ein Plattform-Tool auf");
  return ACTION_WORDS[action] ? sayWords(ACTION_WORDS[action]) : runs(words(action));
}

// The closed values an exit routes on, as a reader says them.
const WHEN_WORDS: Record<string, Words> = {
  succeeded: ["succeeded", "erfolgreich"],
  failed: ["failed", "fehlgeschlagen"],
  passed: ["passed", "bestanden"],
  confirmed: ["confirmed", "bestätigt"],
  changed: ["changes asked", "Änderungen verlangt"],
  stopped: ["stopped", "gestoppt"],
  approved: ["approved", "freigegeben"],
  rejected: ["rejected", "abgelehnt"],
  accepted: ["accepted", "abgenommen"],
  not_testable_yet: ["not testable yet", "noch nicht testbar"],
  "ci.absent": ["no CI build reported", "kein CI-Build gemeldet"],
  "ci.succeeded": ["CI green", "CI grün"],
  "ci.failed": ["CI red", "CI rot"],
  "pr.merged": ["merged", "gemergt"],
  "pr.declined": ["declined", "abgewiesen"],
  "pr.approved": ["PR approved", "PR freigegeben"],
  ...presentation("events"),
  "approval.decided": ["decided", "entschieden"],
  delivered: ["delivered", "ausgeliefert"],
  done: ["done", "erledigt"],
  blocked: ["blocked", "blockiert"],
};

export function whenWords(when: string | null | undefined): string {
  if (!when) return "";
  return WHEN_WORDS[when] ? sayWords(WHEN_WORDS[when]) : words(when);
}

const FAILURE_WHENS = new Set(["failed", "rejected", "stopped", "ci.failed", "pr.declined", "blocked"]);
export const SUCCESS_WHENS = new Set([
  "succeeded", "passed", "approved", "confirmed", "accepted", "ci.succeeded", "pr.merged", "delivered", "done",
]);
export const GOOD_OUTCOMES = new Set(["done", "delivered"]);

function isErrorPath(node: PhasedNode): boolean {
  return node.kind === "pause" || (node.kind === "outcome" && !GOOD_OUTCOMES.has(node.outcome ?? ""));
}

// The boxes where a person decides: drawn even on the error path.
export const HUMAN_KINDS = new Set(["user_conversation", "user_confirmation", "approval", "watch", "pause"]);

// An end that is only reached through failures (or from the pause after a failed step): a badge, not a box. An end
// a normal way leads to ("Waiting for clarification" after the questions were posted) is a box like any other.
export function isErrorEnd(node: PhasedNode, edges: PhasedEdge[], byId: Map<string, PhasedNode>): boolean {
  if (node.kind !== "outcome" || GOOD_OUTCOMES.has(node.outcome ?? "")) return false;
  const into = edges.filter((edge) => edge.kind !== "loop" && edge.target === node.id && byId.has(edge.source));
  return into.every((edge) => (edge.when && FAILURE_WHENS.has(edge.when)) || byId.get(edge.source)!.kind === "pause");
}

// A target in a badge: its title, or for a long one a short name ("on failure → Pause"); the tooltip says it all.
const SHORT_TITLE = 22;
export function shortTitle(box: Pick<GraphBox, "title" | "kind">): string {
  if (box.title.length <= SHORT_TITLE) return box.title;
  if (box.kind === "pause") return "Pause";
  return `${box.title.slice(0, SHORT_TITLE - 2).trimEnd()}…`;
}

export function edgeTone(edge: Pick<PhasedEdge, "kind" | "when">, target?: PhasedNode): EdgeTone {
  if (edge.kind === "loop") return "loop";
  if (edge.when && FAILURE_WHENS.has(edge.when)) return "failure";
  if (target && isErrorPath(target)) return "failure";
  if (edge.when && SUCCESS_WHENS.has(edge.when)) return "success";
  return "neutral";
}

// "failed → retry (max 3)" on a loop; the route word on a forward exit; nothing on a plain "then".
export function edgeLabel(edge: Pick<PhasedEdge, "kind" | "when" | "max_iterations">): string {
  const route = whenWords(edge.when);
  if (edge.kind === "loop") {
    const limit = edge.max_iterations ? ` (max ${edge.max_iterations})` : "";
    return `${route || say("again", "nochmals")} → ${say("retry", "wiederholen")}${limit}`;
  }
  return route;
}

const checkCount = (value: number | undefined) => countOf(value ?? 0, ["check", "Prüfung"], ["checks", "Prüfungen"]);

// The one line under a box's title: only what the title and the kind do not already say.
export function boxSubtitle(node: PhasedNode): string {
  switch (node.kind) {
    case "phase": {
      const agent = typeof node.agent === "string" && node.agent ? node.agent : say("no agent set", "kein Agent gewählt");
      // The phase's own model when it sets one ("engineer · Claude Sonnet 5.5 · 1 check"): role boxes that share an
      // agent profile differ by model.
      const model = typeof node.config?.model === "string" && node.config.model.trim() ? modelDisplayName(node.config.model) : "";
      return [agent, model, checkCount(node.checks)].filter(Boolean).join(" · ");
    }
    case "parallel_work": {
      // Which roles the coordinator's plan may use; how many items is decided per run.
      const roles = node.config?.roles && typeof node.config.roles === "object" ? Object.keys(node.config.roles) : [];
      return `${roles.length ? roles.join(" · ") : say("no roles set", "keine Rollen gewählt")} — ${say("split at run time", "Aufteilung beim Lauf")}`;
    }
    case "platform_action":
      return node.action ? actionWords(node.action) : node.tool ? runs(words(node.tool)) : "";
    case "gate":
      return checkCount(node.checks);
    case "user_confirmation":
      return node.subject ? say(`Confirms the ${words(node.subject)}`, `Bestätigt: ${words(node.subject)}`) : "";
    case "user_conversation":
      return node.question ?? "";
    case "pause":
      return say("Retry, change or abort", "Wiederholen, ändern oder abbrechen");
    case "watch":
      return (node.conditions ?? []).map(whenWords).join(orWord());
    case "sub_workflow":
      return node.workflow_key ? runs(node.workflow_key) : "";
    case "outcome":
      return node.outcome && node.outcome !== "done"
        ? say(`Run ends: ${words(node.outcome)}`, `Lauf endet: ${WHEN_WORDS[node.outcome]?.[1] ?? words(node.outcome)}`) : "";
    default:
      return "";
  }
}

const STOP_WORDS = new Set(["a", "an", "the", "of", "or", "and", "to", "for", "on", "in", "run", "ends", "runs"]);
const GERMAN_STOP_WORDS = new Set(["der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "und", "oder", "zu", "für", "auf",
  "in", "im", "lauf", "endet", "führt", "aus"]);

function wordSet(value: string): string[] {
  const lower = value.toLowerCase();
  if (getLocale() === "de") {
    return lower.split(/[^\p{L}\p{N}]+/u).filter((word) => word && !GERMAN_STOP_WORDS.has(word)).map((word) => word.replace(/(en|e|t|n)$/, ""));
  }
  return lower.split(/[^a-z0-9]+/).filter((word) => word && !STOP_WORDS.has(word)).map((word) => word.replace(/(ed|s)$/, ""));
}

// A line that only repeats the title or the kind ("Confirms the reproduction" under "Confirm the reproduction").
export function repeats(line: string, ...said: string[]): boolean {
  const known = new Set(said.flatMap(wordSet));
  const own = wordSet(line);
  return own.every((word) => known.has(word));
}
