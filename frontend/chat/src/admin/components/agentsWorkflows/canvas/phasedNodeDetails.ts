import { issuePack } from "../../../../providers/workSources";
// A box of the phased workflow designer explained in plain words: who or what runs it, what
// it may do ("Writes only test files" instead of a glob list), what it checks and where each result leads. The
// raw settings stay available under "Details". Pure.
import { orWord, say, sayWords, type Words } from "./canvasText";
import { checkTypeLabel } from "../../../../features/agentsWorkflows/canvas/checkTypeLabels";
import { actionWords, edgeLabel, edgeTone, familyLabel, nodeFamily, whenWords } from "./phasedGraphWords";
import { type EdgeTone } from "./phasedGraphTypes";
import { onOpenHighSentence } from "./designer/inspector/onOpenHigh";
import type { PhasedEdge, PhasedNode } from "./phasedWorkflowModel";

type Json = Record<string, unknown>;

const record = (value: unknown): Json => (value && typeof value === "object" && !Array.isArray(value) ? (value as Json) : {});
const list = (value: unknown): unknown[] => (Array.isArray(value) ? value : []);
const text = (value: unknown): string => (typeof value === "string" ? value : "");
const words = (value: string) => value.replace(/[._]+/g, " ").trim();

// --- path rules in words ----------------------------------------------------------------------------------------

const TEST_PATH = /(^|\/)(tests?|__tests__|spec|specs)(\/|$)|(^|\/)test_|_test\.|Test\.|\.test\.|_spec\.|\.spec\./;
const DOC_PATH = /(^|\/)(docs?|documentation)(\/|$)|\.(md|mdx|adoc|rst|txt)$|(^|\/)README/i;

export function summarizeWritePaths(patterns: string[]): string {
  const globs = patterns.map((item) => item.trim()).filter(Boolean);
  if (!globs.length) return "";
  const tests = globs.every((glob) => TEST_PATH.test(glob));
  if (tests) return say("Writes only test files", "Schreibt nur Testdateien");
  const docs = globs.every((glob) => DOC_PATH.test(glob));
  if (docs) return say("Writes only documentation", "Schreibt nur Dokumentation");
  if (globs.every((glob) => TEST_PATH.test(glob) || DOC_PATH.test(glob))) return say("Writes only test files and documentation", "Schreibt nur Testdateien und Dokumentation");
  const shown = globs.slice(0, 3).join(", ");
  return globs.length > 3 ? say(`Writes only in ${shown} and ${globs.length - 3} more places`, `Schreibt nur in ${shown} und ${globs.length - 3} weiteren Pfaden`)
    : say(`Writes only in ${shown}`, `Schreibt nur in ${shown}`);
}

// --- Tools in words -----------------------------------------------------------------------------------------------

const TOOL_GROUPS: Array<[Words, RegExp]> = [
  ...(issuePack?.issue ? [[["read the ticket", "das Ticket lesen"], issuePack.issue.ticketTool] as [Words, RegExp]] : []),
  [["read the code", "den Code lesen"], /^(analyze_workspace_repository|code_search|grep_workspace|glob_workspace_files|list_workspace_directory|read_workspace_file|get_git_diff)$/],
  [["edit files", "Dateien bearbeiten"], /^(write_workspace_file|edit_workspace_file|multi_edit_workspace_file|delete_workspace_file|move_workspace_file)$/],
  [["run the tests", "die Tests ausführen"], /^run_test_suite$/],
  [["search the knowledge base", "die Wissensbasis durchsuchen"], /^knowledge_(search|read)$/],
  [["read the ticket", "das Ticket lesen"], /^work_item_context$/],
  [["keep a to-do list", "eine Aufgabenliste führen"], /^todo_(read|write)$/],
];

export function summarizeTools(allowlist: string[]): string {
  const tools = [...new Set(allowlist.filter(Boolean))];
  if (!tools.length) return "";
  const said: string[] = [];
  let other = 0;
  for (const tool of tools) {
    const submit = /^submit_(.+)$/.exec(tool);
    const label = TOOL_GROUPS.find(([, pattern]) => pattern.test(tool))?.[0];
    const group = label ? sayWords(label) : submit ? say(`submit the ${words(submit[1])}`, `${words(submit[1])} einreichen`) : "";
    if (!group) other += 1;
    else if (!said.includes(group)) said.push(group);
  }
  if (other) said.push(say(`${other} other ${other === 1 ? "tool" : "tools"}`, `${other} weitere ${other === 1 ? "Funktion" : "Funktionen"} nutzen`));
  const sentence = said.length > 1 ? `${said.slice(0, -1).join(", ")}${say(" and ", " und ")}${said[said.length - 1]}` : said[0];
  return say(`Can ${sentence} (${tools.length} ${tools.length === 1 ? "tool" : "tools"})`,
    `Kann ${sentence} (${tools.length} ${tools.length === 1 ? "Werkzeug" : "Werkzeuge"})`);
}

// --- The panel ------------------------------------------------------------------------------------------------------

export type NodeExit = { label: string; target: string; tone: EdgeTone; loop: boolean };
export type NodeCheck = { label: string; blocking: boolean };

export type NodeDetails = {
  kindLabel: string;
  // Who or what runs this box.
  who: string;
  // What it does, in a sentence or two.
  what: string;
  // What it may and may not do (phases): class, writes, tools, protected tests.
  rules: string[];
  checks: NodeCheck[];
  exits: NodeExit[];
  // Arrows coming back here ("Fix ↔ test: from Green when failed, at most 3 times").
  loopsIn: string[];
  // Raw settings for "Details".
  raw: Json;
};

// The capability classes as awBadges names them (that module is .tsx; this one stays loadable by the unit tests).
const CLASS_WORDS: Record<string, Words> = {
  read_only: ["Read-only: may read, never change anything", "Nur lesen, keine Änderungen"],
  change: ["Change: may change files in the working folder", "Darf Dateien im Arbeitsordner ändern"],
  deliver: ["Deliver: may change, push and publish", "Darf Änderungen vornehmen, pushen und veröffentlichen"],
};

const SUBJECT_WORDS: Record<string, Words> = {
  reproduction: ["The requester confirms that the failing test shows the reported bug.", "Die anfragende Person bestätigt, dass der fehlgeschlagene Test den gemeldeten Fehler zeigt."],
  test_contract: ["The requester confirms the tests the change must make pass.", "Die anfragende Person bestätigt die zu bestehenden Tests."],
  ticket_draft: ["The requester confirms the ticket text.", "Die anfragende Person bestätigt den Tickettext."],
  retry_choice: ["The requester decides: try again, clarify again or stop.", "Die anfragende Person entscheidet, ob der Schritt wiederholt, erneut geklärt oder abgebrochen wird."],
  advance: ["The requester decides whether the run goes on.", "Die anfragende Person entscheidet, ob der Lauf fortgesetzt wird."],
  questions: ["The requester answers the open questions.", "Die anfragende Person beantwortet offene Fragen."],
  documentation: ["The requester confirms the documentation.", "Die anfragende Person bestätigt die Dokumentation."],
  functional_acceptance: ["The requester accepts the change functionally (or says it cannot be tested yet).", "Die anfragende Person nimmt die Änderung fachlich ab oder meldet, dass sie noch nicht testbar ist."],
  publication: ["The requester confirms the publication.", "Die anfragende Person bestätigt die Veröffentlichung."],
  followup: ["The requester authorises the follow-up.", "Die anfragende Person genehmigt die Folgeaktion."],
  exception: ["The requester takes a declared exception.", "Die anfragende Person akzeptiert eine ausgewiesene Ausnahme."],
};

function firstSentence(value: string): string {
  const match = /^(.+?[.!?])(\s|$)/.exec(value.trim());
  return match ? match[1] : value.trim();
}

function checksOf(raw: unknown): NodeCheck[] {
  return list(raw).map((item) => {
    const check = record(item);
    const type = text(check.type);
    return { label: text(check.description) || checkTypeLabel(type), blocking: check.blocking !== false };
  });
}

function whoAndWhat(node: PhasedNode, config: Json): [string, string] {
  const contract = record(config.workflow_contract);
  switch (node.kind) {
    case "start":
      return [say("The platform", "Die Plattform"), say("The run starts here when someone starts this workflow.", "Hier beginnt ein neuer Lauf dieses Workflows.")];
    case "phase": {
      const agent = text(config.agent) || node.agent || "";
      const task = text(contract.when_to_use);
      return [agent ? say(`The ${agent} agent`, `Agent ${agent}`) : say("An agent (none set)", "Ein Agent (nicht festgelegt)"), task ? firstSentence(task) : say("Works until its blocking checks pass.", "Arbeitet, bis alle erforderlichen Prüfungen bestanden sind.")];
    }
    case "review":
      return [say("An independent reviewer agent", "Ein unabhängiger Prüfagent"), say("Reviews the change of the phase before it and records its verdict.", "Prüft die Änderung der vorherigen Phase und hält das Ergebnis fest.")];
    case "platform_action":
      return [say("The platform (no agent)", "Die Plattform (kein Agent)"), `${actionWords(text(config.action) || node.action)}.`];
    case "gate":
      return [say("The platform (no agent)", "Die Plattform (kein Agent)"), say("Checks the evidence the last phase recorded; passes only if every blocking check passes.", "Prüft die Nachweise der letzten Phase. Alle erforderlichen Prüfungen müssen bestanden sein.")];
    case "decision":
      return [say("The platform (no agent)", "Die Plattform (kein Agent)"), say("Routes on the recorded result of an earlier step.", "Verzweigt anhand des Ergebnisses eines früheren Schritts.")];
    case "user_confirmation": {
      const subject = text(config.subject) || node.subject || "";
      const what = SUBJECT_WORDS[subject] ? sayWords(SUBJECT_WORDS[subject]) : say(`The requester confirms the ${words(subject) || "result"}.`,
        `Die anfragende Person bestätigt: ${words(subject) || "Ergebnis"}.`);
      return [say("The requester", "Die anfragende Person"), [what, onOpenHighSentence(config)].filter(Boolean).join(" ")];
    }
    case "user_conversation":
      return [say("The requester", "Die anfragende Person"), text(config.question) || node.question || say("Answers a question.", "Beantwortet eine Frage.")];
    case "approval":
      return [say("A second person", "Eine zweite Person"), say("Approves or rejects before the run goes on (four-eyes).", "Genehmigt oder lehnt nach dem Vier-Augen-Prinzip ab.")];
    case "watch": {
      const conditions = list(config.conditions).map((item) => whenWords(text(item))).filter(Boolean);
      const auto = text(config.advance) === "confirm" ? say(" The requester confirms before the run goes on.", " Die anfragende Person bestätigt vor der Fortsetzung.") : "";
      return [say("The platform waits", "Die Plattform wartet"), say(`Waits until ${conditions.join(orWord()) || "an external event"}.${auto}`,
        `Wartet auf ${conditions.join(orWord()) || "ein externes Ereignis"}.${auto}`)];
    }
    case "pause":
      return [say("The requester", "Die anfragende Person"), say("A platform step failed: the run waits for the requester to retry, change the plan or abort.", "Ein Plattformschritt ist fehlgeschlagen. Die anfragende Person kann ihn wiederholen, den Plan ändern oder abbrechen.")];
    case "sub_workflow":
      return [say("Another workflow", "Ein anderer Workflow"), say(`Runs the workflow "${text(config.workflow_key) || node.workflow_key || "?"}" and continues on its result.`,
        `Führt den Workflow „${text(config.workflow_key) || node.workflow_key || "?"}“ aus und verwendet sein Ergebnis.`)];
    case "outcome":
      return [say("The platform", "Die Plattform"), say(`The run ends as "${words(text(config.outcome) || node.outcome || "done")}".`,
        `Der Lauf endet mit „${words(text(config.outcome) || node.outcome || "done")}“.`)];
    default:
      return [say("The platform", "Die Plattform"), ""];
  }
}

function rulesOf(node: PhasedNode, config: Json): string[] {
  if (node.kind !== "phase") return [];
  const contract = record(config.workflow_contract);
  const rules: string[] = [];
  const capability = text(contract.capability_class) || text(node.capability_class);
  if (capability) rules.push(CLASS_WORDS[capability] ? sayWords(CLASS_WORDS[capability]) : say(`Class: ${words(capability)}`, `Klasse: ${words(capability)}`));
  const pathRules = record(contract.path_rules);
  const writes = list(pathRules.write).map(text);
  const fallback = node.path_rules ?? [];
  const summary = summarizeWritePaths(writes.length ? writes : fallback);
  if (summary) rules.push(summary);
  if (pathRules.protect_confirmed_tests === true) rules.push(say("Must keep the confirmed tests as they are", "Muss bestätigte Tests unverändert lassen"));
  const tools = summarizeTools(list(record(config.tool_policy).allowlist).map(text));
  if (tools) rules.push(tools);
  return rules;
}

export function describeNode(node: PhasedNode, edges: PhasedEdge[], nodes: PhasedNode[]): NodeDetails {
  const config = record(node.config);
  const byId = new Map(nodes.map((item) => [item.id, item]));
  const title = (id: string) => byId.get(id)?.title || id;
  const [who, what] = whoAndWhat(node, config);
  const contract = record(config.workflow_contract);
  const checks = node.kind === "phase" ? checksOf(contract.checks) : node.kind === "gate" ? checksOf(config.checks) : [];
  const exits = edges
    .filter((edge) => edge.source === node.id)
    .map((edge) => ({
      label: edgeLabel(edge) || say("then", "danach"),
      target: title(edge.target),
      tone: edgeTone(edge, byId.get(edge.target)),
      loop: edge.kind === "loop",
    }));
  const loopsIn = edges
    .filter((edge) => edge.kind === "loop" && edge.target === node.id)
    .map((edge) => {
      const name = edge.title ? `${edge.title}: ` : "";
      const when = whenWords(edge.when);
      const limit = edge.max_iterations ? say(`, at most ${edge.max_iterations} ${edge.max_iterations === 1 ? "time" : "times"}`,
        `, höchstens ${edge.max_iterations} Mal`) : "";
      return say(`${name}back from ${title(edge.source)}${when ? ` when ${when}` : ""}${limit}`,
        `${name}zurück von ${title(edge.source)}${when ? ` bei ${when}` : ""}${limit}`);
    });
  const kindLabel = node.kind === "review" ? say("Independent review", "Unabhängige Prüfung") : familyLabel(nodeFamily(node.kind));
  return { kindLabel, who, what, rules: rulesOf(node, config), checks, exits, loopsIn, raw: config };
}
