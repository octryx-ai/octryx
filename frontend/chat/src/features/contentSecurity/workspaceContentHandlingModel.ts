import { text as say, type Locale } from "../../i18n/index";
import { handlingText } from "./contentHandlingGerman";
import { NER_REFUSAL_TEXT, nerChoiceProblem, readNer } from "./nerLanguagesModel";
import type { NerSetting } from "./nerLanguagesModel";

export type PointCondition = { where: string; label: string; action: string; reason: string };
export type PointAction = {
  surface: string; label: string; configuredAction: string; action: string; reason: string | null;
  conditions: PointCondition[];
};
export type PathDefault = { surface: string; label: string; action: string };
export type HandlingKind = {
  kind: string; label: string; action: string; defaultAction: string; isDefault: boolean;
  defaultActions: PathDefault[];
  surfaceDefaults: PointAction[];
  surfaceChoices: Record<string, PointAction[]>;
};
export type FixedRule = { rule: string; action: string; label: string };
export type FixedPoint = { surface: string; label: string; rules: FixedRule[] };
export type GovernedAlias = { alias: string; label: string };
export type ContentHandling = {
  workspaceId: string; canEdit: boolean; actions: string[];
  governanceAlias: string | null;
  governanceAliases: GovernedAlias[];
  kinds: HandlingKind[]; fixed: FixedPoint[]; ner: NerSetting;
};
export type HandlingChoice = string;

export const DEFAULT_CHOICE = "default";

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const text = (value: unknown) => (typeof value === "string" ? value.trim() : "");
const list = (value: unknown) => (Array.isArray(value) ? value : []);

const ACTION_TEXT: Record<string, string> = {
  refuse: "Refuse",
  mask: "Mask",
  reroute: "Reroute",
  mask_reroute: "Mask and reroute",
  report: "Allow (recorded)",
  none: "Not acted on",
  review: "Send for review",
  deny: "Deny",
  withhold: "Withhold",
};
export const actionText = (action: string, locale: Locale = "en") => handlingText(locale, ACTION_TEXT[action] || action);

export const ACTION_EXPLANATIONS: { action: string; text: string }[] = [
  { action: "report", text: "Allow (recorded): the text goes to the model unchanged; the finding is recorded." },
  { action: "mask", text: "Mask: the values are replaced with placeholders before the model sees them." },
  { action: "refuse", text: "Refuse: the request is stopped." },
  { action: "reroute", text: "Reroute: the request is sent to the Workspace's governance alias instead." },
  { action: "mask_reroute", text: "Mask and reroute: the values are masked and the request goes to the Workspace's governance alias." },
];

export const reroutes = (action: string) => action === "reroute" || action === "mask_reroute";

function readPoints(value: unknown): PointAction[] {
  return list(value).filter(isRecord)
    .map((item) => ({
      surface: text(item.surface), label: text(item.label) || text(item.surface),
      configuredAction: text(item.configured_action), action: text(item.action), reason: text(item.reason) || null,
      conditions: list(item.conditions).filter(isRecord)
        .map((rule) => ({ where: text(rule.where), label: text(rule.label) || text(rule.where), action: text(rule.action), reason: text(rule.reason) }))
        .filter((rule) => rule.where && rule.action),
    }))
    .filter((item) => item.surface && item.action);
}

function readChoices(value: unknown): Record<string, PointAction[]> {
  if (!isRecord(value)) return {};
  return Object.fromEntries(Object.entries(value).map(([choice, points]) => [choice, readPoints(points)]));
}

export function readHandlingKind(value: unknown): HandlingKind | null {
  if (!isRecord(value) || !text(value.kind)) return null;
  const kind = text(value.kind);
  return {
    kind, label: text(value.label) || kind, action: text(value.action), defaultAction: text(value.default_action),
    isDefault: value.is_default === true,
    defaultActions: list(value.default_actions).filter(isRecord)
      .map((item) => ({ surface: text(item.surface), label: text(item.label) || text(item.surface), action: text(item.action) }))
      .filter((item) => item.surface && item.action),
    surfaceDefaults: readPoints(value.surface_defaults),
    surfaceChoices: readChoices(value.surface_choices),
  };
}

export function readContentHandling(payload: unknown): ContentHandling | null {
  if (!isRecord(payload) || !Array.isArray(payload.kinds)) return null;
  // `none` is never choosable, whatever the server lists.
  const actions = list(payload.actions).map(text).filter((action) => action && action !== "none" && action !== DEFAULT_CHOICE);
  return {
    workspaceId: text(payload.workspace_id),
    canEdit: payload.can_edit === true,
    actions,
    governanceAlias: text(payload.governance_alias) || null,
    governanceAliases: list(payload.governance_aliases).filter(isRecord)
      .map((item) => ({ alias: text(item.alias), label: text(item.label) || text(item.alias) })).filter((item) => item.alias),
    kinds: payload.kinds.map(readHandlingKind).filter((kind): kind is HandlingKind => kind !== null),
    fixed: list(payload.fixed).filter(isRecord).map(readFixedPoint).filter((point) => point.surface && point.rules.length),
    ner: readNer(payload.ner),
  };
}

function readFixedPoint(value: Record<string, unknown>): FixedPoint {
  return {
    surface: text(value.surface),
    label: text(value.label) || text(value.surface),
    rules: list(value.rules).filter(isRecord)
      .map((item) => ({ rule: text(item.rule), action: text(item.action), label: text(item.label) || text(item.rule) }))
      .filter((item) => item.rule),
  };
}

export const initialChoice = (kind: HandlingKind): HandlingChoice => (kind.isDefault ? DEFAULT_CHOICE : kind.action);

export const choiceUnchanged = (choice: HandlingChoice, kind: HandlingKind) => choice === initialChoice(kind);

export const NO_ALIASES_TEXT = "A governed alias must exist before content can be rerouted; ask a platform admin to set one up.";
export const ALIAS_REQUIRED_TEXT = "Rerouting sends the content to the Workspace's governance alias: set it above first.";

export function choiceProblem(choice: HandlingChoice, data: Pick<ContentHandling, "actions" | "governanceAlias">,
  kind = "", ner: NerSetting = { installed: [], languages: [] }, locale: Locale = "en"): string | null {
  if (choice !== DEFAULT_CHOICE && !data.actions.includes(choice)) return handlingText(locale, "Choose an action.");
  if (reroutes(choice) && !data.governanceAlias) return handlingText(locale, ALIAS_REQUIRED_TEXT);
  return nerChoiceProblem(kind, choice, ner, locale);
}

export const choiceBody = (choice: HandlingChoice) => ({ action: choice });

export const reroutingKinds = (data: Pick<ContentHandling, "kinds">) =>
  data.kinds.filter((kind) => !kind.isDefault && reroutes(kind.action));

export function aliasProblem(alias: string | null, data: Pick<ContentHandling, "governanceAliases" | "kinds">,
  locale: Locale = "en"): string | null {
  if (alias === null) {
    const labels = reroutingKinds(data).map((kind) => kind.label).join(", ");
    return labels ? say(locale, `These kinds still reroute to it: ${labels}. Set them to another action first.`,
      `Diese Inhaltsarten werden noch dorthin umgeleitet: ${labels}. Legen Sie für sie zuerst eine andere Aktion fest.`) : null;
  }
  if (!data.governanceAliases.some((item) => item.alias === alias)) return handlingText(locale, "Choose a governed alias from the list.");
  return null;
}

export const aliasBody = (alias: string | null) => ({ alias });

export const aliasText = (alias: string | null, locale: Locale = "en") =>
  alias ?? handlingText(locale, "None set: no kind can be rerouted.");

export const PLATFORM_ONLY_TEXT = "Not acted on at every place: some places check only some kinds.";

// Each reason's words; the places it concerns follow after a colon.
const REASON_LINES: [string, string][] = [
  ["platform_calls_only", `${PLATFORM_ONLY_TEXT} There`],
  ["deferred_to_model_entrance", "At these places the content goes on unchanged; the action applies where it next reaches a model"],
  ["command_review", "Here the command is sent for review instead (a command cannot be masked)"],
  ["command_denied", "Here the command is denied"],
  ["content_route_unavailable", "At these places this request is refused with content_route_unavailable instead"],
  ["reroute_masked", "At these places the value is masked instead of rerouted"],
];

export function pointLines(points: PointAction[], action: string, locale: Locale = "en"): string[] {
  const differing = points.filter((point) => point.action !== action);
  const lines: string[] = [];
  for (const [reason, words] of REASON_LINES) {
    const labels = differing.filter((point) => point.reason === reason)
      .map((point) => (reason === "platform_calls_only" ? `${point.label}: ${actionText(point.action, locale)}` : point.label));
    if (labels.length) lines.push(`${handlingText(locale, words)}: ${labels.join("; ")}.`);
  }
  const known = new Set(REASON_LINES.map(([reason]) => reason));
  const other = differing.filter((point) => !point.reason || !known.has(point.reason));
  if (other.length) {
    lines.push(`${handlingText(locale, "Elsewhere")}: ${other.map((point) => `${point.label}: ${actionText(point.action, locale)}`).join("; ")}.`);
  }
  for (const point of points) {
    for (const rule of point.conditions) {
      const words = actionText(rule.action, locale);
      lines.push(`${rule.label}: ${say(locale, `${words} instead`, `stattdessen ${words}`)} (${point.label}).`);
    }
  }
  return lines;
}

export const surfaceDefaultLines = (kind: HandlingKind, locale: Locale = "en") => pointLines(kind.surfaceDefaults, kind.action, locale);

export function choicePreviewLines(choice: HandlingChoice, kind: HandlingKind, locale: Locale = "en"): string[] {
  const chosen = choice === DEFAULT_CHOICE ? kind.defaultAction : choice;
  return pointLines(kind.surfaceChoices[choice] ?? [], chosen, locale);
}

// The shipped default per path when the paths differ (email: masked on platform calls, recorded on gateway routes).
export function shippedDefaultText(kind: HandlingKind, locale: Locale = "en"): string {
  const actions = new Set(kind.defaultActions.map((item) => item.action));
  if (actions.size < 2) return actionText(kind.defaultActions[0]?.action ?? kind.defaultAction, locale);
  return kind.defaultActions.map((item) => `${item.label}: ${actionText(item.action, locale)}`).join("; ");
}

export const defaultOptionText = (kind: HandlingKind, locale: Locale = "en") =>
  `${say(locale, "Use default", "Standard verwenden")} (${shippedDefaultText(kind, locale)})`;

export function effectiveText(kind: HandlingKind, governanceAlias: string | null, locale: Locale = "en"): string {
  const words = actionText(kind.action, locale);
  return reroutes(kind.action) && governanceAlias ? `${words} ${say(locale, "to", "an")} ${governanceAlias}` : words;
}

export const READ_ONLY_TEXT = "Only Workspace admins and owners (or platform admins) can change how sensitive content is handled here.";
export const NOT_FOUND_TEXT = "This Workspace does not exist, or you are not a member of it.";

const REFUSAL_TEXT: Record<string, string> = {
  content_handling_kind_unknown: "This content kind cannot be configured.",
  content_handling_action_invalid: "This action cannot be chosen for this content kind.",
  content_handling_alias_required: ALIAS_REQUIRED_TEXT,
  content_handling_alias_unknown: "The chosen alias is not a governed alias (any more); choose another one.",
  ...NER_REFUSAL_TEXT,
};
export const ALIAS_IN_USE_TEXT = "Kinds still reroute to the governance alias; set them to another action before clearing it.";
export const CONFLICT_TEXT = "Someone else changed this setting at the same time, so yours was not saved. Reload the page and apply your change again.";

type RequestError = { status?: unknown; code?: unknown; message?: unknown };
const errorRecord = (error: unknown): RequestError => (isRecord(error) ? error : {});

const errorMessage = (record: RequestError, locale: Locale) =>
  handlingText(locale, typeof record.message === "string" && record.message ? record.message : "the request failed");

// The refusals with words of their own; null for any other error.
function saveRefusal(record: RequestError): string | null {
  const code = typeof record.code === "string" ? record.code : "";
  if (record.status === 422 && REFUSAL_TEXT[code]) return REFUSAL_TEXT[code];
  if (record.status === 409 && code === "content_handling_conflict") return CONFLICT_TEXT;
  if (record.status === 409 && code === "content_handling_alias_in_use") return ALIAS_IN_USE_TEXT;
  if (record.status === 409 && NER_REFUSAL_TEXT[code]) return NER_REFUSAL_TEXT[code];
  if (record.status === 403) return "Only Workspace admins and owners can change this.";
  return record.status === 404 ? NOT_FOUND_TEXT : null;
}

export function contentHandlingSaveErrorText(error: unknown, locale: Locale = "en"): string {
  const record = errorRecord(error);
  const refusal = saveRefusal(record);
  if (refusal) return handlingText(locale, refusal);
  const message = errorMessage(record, locale);
  return say(locale, `The setting could not be saved: ${message}.`, `Die Einstellung konnte nicht gespeichert werden: ${message}.`);
}

export function contentHandlingLoadErrorText(error: unknown, locale: Locale = "en"): string {
  const record = errorRecord(error);
  if (record.status === 404) return handlingText(locale, NOT_FOUND_TEXT);
  const message = errorMessage(record, locale);
  return say(locale, `The sensitive content handling could not be loaded: ${message}.`,
    `Der Umgang mit sensiblen Inhalten konnte nicht geladen werden: ${message}.`);
}
