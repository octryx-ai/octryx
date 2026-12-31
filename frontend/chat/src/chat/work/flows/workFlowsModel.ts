import { presentation } from "../../../providers/presentation";
// A Workspace's flows (GET /api/v1/team-flows): each is one workflow with its schedule, shown as one row. The
// schedule picker writes a cron line with its own zone; a cron line the picker cannot show stays as written.
import { formatLocaleNumber, text as inLocale, type Locale } from "../../../i18n/index";
import { type MonthTrends, readMonthTrends } from "../trendViewModel";
import { type LastTrigger, readLastTrigger, readWhen, type When } from "./whenModel";

export const FLOWS_PATH = "/api/v1/team-flows";
export const flowsPath = (workspaceId: string) => `${FLOWS_PATH}?workspace_id=${encodeURIComponent(workspaceId)}`;
export const flowPath = (id: string, tail = "") => `${FLOWS_PATH}/${encodeURIComponent(id)}${tail}`;
export const sourcesPath = (workspaceId: string) =>
  `${FLOWS_PATH}/sources?workspace_id=${encodeURIComponent(workspaceId)}`;

export const whenPath = (flowId: string) => flowPath(flowId, "/when");
export const whenTypesPath = (workspaceId: string) => `${FLOWS_PATH}/when-types?workspace_id=${encodeURIComponent(workspaceId)}`;
export const settingsPath = (workspaceId: string) =>
  `${FLOWS_PATH}/settings?workspace_id=${encodeURIComponent(workspaceId)}`;

export type FlowSchedule = { cron: string; timezone: string | null };
export type FlowRun = { id: string; status: string; outcome: string | null; createdAt: string | null; sessionId: string | null };
export type Flow = {
  id: string;
  name: string;
  active: boolean;
  schedule: FlowSchedule | null;
  nextRunAt: string | null;
  monthCost: number;
  cap: number | null;
  pausedReason: string | null;
  mayChange: boolean;
  mayRun: boolean;
  othersMayRun: boolean;
  runs: FlowRun[];
  when: When[];
  lastTrigger: LastTrigger | null;
  loopThreshold: number;
};

const record = (value: unknown): Record<string, unknown> =>
  value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : {};
const text = (value: unknown) => (typeof value === "string" ? value : "");

function readFlow(raw: unknown): Flow | null {
  const item = record(raw);
  if (!text(item.id)) return null;
  const schedule = record(item.schedule);
  const cap = record(item.budget).max_cost_per_month_usd;
  return {
    id: text(item.id), name: text(item.name) || "Flow", active: item.active === true,
    schedule: text(schedule.cron) ? { cron: text(schedule.cron), timezone: text(schedule.timezone) || null } : null,
    nextRunAt: text(item.next_run_at) || null,
    monthCost: typeof item.month_cost_usd === "number" ? item.month_cost_usd : 0,
    cap: typeof cap === "number" ? cap : null,
    pausedReason: text(item.paused_reason) || null,
    mayChange: item.may_change === true, mayRun: item.may_run === true, othersMayRun: item.others_may_run === true,
    runs: (Array.isArray(item.runs) ? item.runs : []).map((run) => {
      const row = record(run);
      return { id: text(row.id), status: text(row.status), outcome: text(row.outcome) || null,
        createdAt: text(row.created_at) || null, sessionId: text(row.session_id) || null };
    }).filter((run) => run.id),
    when: readWhen(item.when), lastTrigger: readLastTrigger(item.last_trigger),
    loopThreshold: typeof item.loop_threshold === "number" ? item.loop_threshold : 3,
  };
}

export const readFlows = (payload: unknown): Flow[] =>
  (Array.isArray(record(payload).flows) ? (record(payload).flows as unknown[]) : [])
    .map(readFlow).filter((flow): flow is Flow => flow !== null);

export const readFlowOf = (payload: unknown): Flow | null => readFlow(record(payload).flow);

export type FlowSource = {
  key: string; title: string; external: boolean; bound: boolean; available: boolean; settings: Record<string, unknown>;
  builtIn: boolean;
};
export type FlowSources = { sources: FlowSource[]; mayConnect: boolean };

export const readSources = (payload: unknown): FlowSources => ({
  sources: (Array.isArray(record(payload).sources) ? (record(payload).sources as unknown[]) : []).map((entry) => {
    const row = record(entry);
    return { key: text(row.key), title: text(row.title) || text(row.key), external: row.external === true,
      bound: row.bound === true, available: row.available !== false, settings: record(row.settings),
      builtIn: row.built_in === true };
  }).filter((source) => source.key),
  mayConnect: record(payload).may_connect === true,
});

export const readMayAuthor = (payload: unknown) => record(payload).may_author !== false;

// The one setting a built-in source asks for when it is connected; a source not named here needs none.
export const SOURCE_SETTING: Record<string, { field: string; label: string; labelDe: string; placeholder: string }> = {
  ...presentation("sourceSettings"),
};

export const settingText = (source: FlowSource) => {
  const setting = SOURCE_SETTING[source.key];
  const value = setting ? source.settings[setting.field] : undefined;
  return typeof value === "string" && value ? `${source.title} (${value})` : source.title;
};

export const WEEKDAYS = ["mon", "tue", "wed", "thu", "fri"] as const;
export const EVERY_DAY = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;
export type Days = "weekdays" | "every_day";
export type Picked = { days: Days; time: string; timezone: string };

export function cronFromPicked(picked: Picked): FlowSchedule {
  const [hour, minute] = picked.time.split(":").map((part) => Number.parseInt(part, 10));
  const days = picked.days === "weekdays" ? "mon-fri" : "*";
  return { cron: `${minute || 0} ${hour || 0} * * ${days}`, timezone: picked.timezone || null };
}

/** The picker's view of a cron line, or null when the picker cannot show it (it stays as written). */
export function pickedFromCron(schedule: FlowSchedule | null): Picked | null {
  const match = /^(\d{1,2}) (\d{1,2}) \* \* (mon-fri|\*)$/.exec(schedule?.cron ?? "");
  if (!match) return null;
  const time = `${match[2].padStart(2, "0")}:${match[1].padStart(2, "0")}`;
  return { days: match[3] === "mon-fri" ? "weekdays" : "every_day", time, timezone: schedule?.timezone ?? "" };
}

export function scheduleText(schedule: FlowSchedule | null, locale: Locale = "en"): string {
  if (!schedule) return inLocale(locale, "Not scheduled: runs only when started", "Kein Zeitplan: läuft nur, wenn er gestartet wird");
  const picked = pickedFromCron(schedule);
  const zone = schedule.timezone ? ` (${schedule.timezone})` : inLocale(locale, " (server time)", " (Serverzeit)");
  if (!picked) return inLocale(locale, `On the schedule "${schedule.cron}"${zone}`, `Nach dem Zeitplan „${schedule.cron}“${zone}`);
  return picked.days === "weekdays"
    ? inLocale(locale, `Mon–Fri at ${picked.time}${zone}`, `Mo–Fr um ${picked.time}${zone}`)
    : inLocale(locale, `Every day at ${picked.time}${zone}`, `Jeden Tag um ${picked.time}${zone}`);
}

const MONEY = { minimumFractionDigits: 2, maximumFractionDigits: 2 };

export function costLine(flow: Pick<Flow, "monthCost" | "cap">, locale: Locale = "en"): string {
  if (locale === "de") {
    const [spent, cap] = [flow.monthCost, flow.cap].map((value) => formatLocaleNumber(locale, value, MONEY));
    return flow.cap === null ? `${spent} USD in diesem Monat` : `${spent} von ${cap} USD in diesem Monat`;
  }
  const spent = `${flow.monthCost.toFixed(2)} USD this month`;
  return flow.cap === null ? spent : `${spent} of ${flow.cap.toFixed(2)} USD`;
}

const PAUSED: Record<string, [string, string]> = {
  author_left: ["Paused: its author is no longer in this Workspace", "Pausiert: Wer ihn erstellt hat, ist nicht mehr in diesem Workspace"],
  author_role_lost: ["Paused: its author may no longer make flows here", "Pausiert: Wer ihn erstellt hat, darf hier keine Flows mehr erstellen"],
  possible_trigger_loop: ["Paused: it kept starting on the same item (it may change what starts it)",
    "Pausiert: Er startete immer wieder für denselben Eintrag (möglicherweise ändert er, was ihn startet)"],
};

export function pausedText(flow: Pick<Flow, "pausedReason">, locale: Locale = "en"): string {
  const paused = inLocale(locale, "Paused", "Pausiert");
  if (!flow.pausedReason) return paused;
  const known = PAUSED[flow.pausedReason];
  return known ? inLocale(locale, ...known) : `${paused}: ${flow.pausedReason.replaceAll("_", " ")}`;
}

const RUN_STATUS_DE: Record<string, string> = {
  running: "Läuft", queued: "In der Warteschlange", pending: "Ausstehend", paused: "Pausiert", failed: "Fehlgeschlagen",
  cancelled: "Abgebrochen",
};

export function runWord(run: Pick<FlowRun, "status" | "outcome">, locale: Locale = "en"): string {
  if (run.status === "waiting") return inLocale(locale, "Waiting for you", "Wartet auf dich");
  if (run.status === "completed") {
    return run.outcome === "blocked" ? inLocale(locale, "Stopped", "Gestoppt") : inLocale(locale, "Done", "Erledigt");
  }
  const word = run.status.replaceAll("_", " ") || inLocale(locale, "Unknown", "Unbekannt");
  return inLocale(locale, word, RUN_STATUS_DE[run.status] ?? word);
}

export const browserZone = () => {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "";
  } catch {
    return "";
  }
};
export const newPicked = (): Picked => ({ days: "weekdays", time: "08:00", timezone: browserZone() });

// Where a flow may post (GET /api/v1/team-flows/post-targets): chat channels bound by "@Octryx post briefs here".
export const postTargetsPath = (workspaceId: string) =>
  `${FLOWS_PATH}/post-targets?workspace_id=${encodeURIComponent(workspaceId)}`;
export const postTargetPath = (id: string) => `${FLOWS_PATH}/post-targets/${encodeURIComponent(id)}`;
export type PostTarget = { id: string; name: string; ceiling: string; own: boolean; mayRemove: boolean };

export const readPostTargets = (payload: unknown): PostTarget[] =>
  (Array.isArray(record(payload).targets) ? (record(payload).targets as unknown[]) : []).map((raw) => {
    const item = record(raw);
    return { id: text(item.id), name: text(item.name) || "Channel", ceiling: text(item.classification_ceiling),
      own: item.own === true, mayRemove: item.may_remove === true };
  }).filter((target) => target.id);

// One run's brief (GET /api/v1/team-flows/{flow}/runs/{run}/brief) and the address that opens it.
export const briefPath = (flowId: string, runId: string) =>
  `${flowPath(flowId)}/runs/${encodeURIComponent(runId)}/brief`;
// The run's provenance (sources, model, approval) as one JSON (GET …/runs/{run}/provenance).
export const provenancePath = (flowId: string, runId: string) =>
  `${flowPath(flowId)}/runs/${encodeURIComponent(runId)}/provenance`;
export const briefAddress = (search: string): { flowId: string; runId: string } | null => {
  const params = new URLSearchParams(search);
  const flowId = params.get("flow_id") ?? "";
  const runId = params.get("run_id") ?? "";
  return flowId && runId ? { flowId, runId } : null;
};
export type BriefItem = { id: string; title: string; status: string; assignee: string; customer: string;
  link: string; from: string };
// "Who does what" (team.who_does_what): the gathered items grouped at query time; names as the source shows them.
export type TeamGroup = { label: string; count: number; items: { id: string; title: string; link: string }[] };
export type TeamView = { byAssignee: TeamGroup[]; byRequester: TeamGroup[]; byParent: TeamGroup[] };
export type Brief = {
  flowName: string;
  runStatus: string;
  runOutcome: string | null;
  createdAt: string | null;
  text: string | null;
  truncated: boolean;
  items: BriefItem[];
  posted: { target: string; at: string }[];
  team: TeamView | null;
  trends: MonthTrends | null;
  approval: { name: string; at: string } | null;
};

const teamGroups = (raw: unknown): TeamGroup[] =>
  (Array.isArray(raw) ? raw : []).map((entry) => {
    const group = record(entry);
    return { label: text(group.label), count: typeof group.count === "number" ? group.count : 0,
      items: (Array.isArray(group.items) ? group.items : []).map((item) => ({ id: text(record(item).id),
        title: text(record(item).title), link: /^https?:\/\//.test(text(record(item).link)) ? text(record(item).link) : "" }))
        .filter((item) => item.id) };
  }).filter((group) => group.label);

function readTeam(raw: unknown): TeamView | null {
  const view = record(raw);
  if (!raw || typeof view.items !== "number" || view.items < 1) return null;
  return { byAssignee: teamGroups(view.by_assignee), byRequester: teamGroups(view.by_requester),
    byParent: teamGroups(view.by_parent) };
}

export function readBrief(payload: unknown): Brief {
  const body = record(payload);
  const brief = record(body.brief);
  const run = record(body.run);
  return {
    flowName: text(record(body.flow).name) || "Flow", runStatus: text(run.status), runOutcome: text(run.outcome) || null,
    createdAt: text(run.created_at) || null,
    text: text(brief.text) || null, truncated: brief.truncated === true,
    items: (Array.isArray(body.items) ? body.items : []).map((raw) => {
      const item = record(raw);
      return { id: text(item.id), title: text(item.title), status: text(item.status), assignee: text(item.assignee),
        customer: text(item.customer), link: /^https?:\/\//.test(text(item.link)) ? text(item.link) : "",
        from: text(item.from) };
    }).filter((item) => item.id),
    posted: (Array.isArray(body.posted) ? body.posted : []).map((raw) => ({
      target: text(record(raw).target), at: text(record(raw).at) })),
    team: readTeam(body.team),
    trends: readMonthTrends(body.trends),
    approval: body.approval && text(record(body.approval).at)
      ? { name: text(record(body.approval).name), at: text(record(body.approval).at) } : null,
  };
}
