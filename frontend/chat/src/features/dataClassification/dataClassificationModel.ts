import { text as say, type Locale } from "../../i18n/index";
import { rerankerHoldText } from "../workspaceKnowledge/knowledgeSearchPresenter";
import { cardText } from "./classificationGerman";
import { seatReasonText } from "./dataClassificationSeat";
import type {
  ClassificationEffects,
  ClassificationLevel,
  InstanceDefault,
  RerankerState,
  SeatMode,
  WorkspaceClassification,
} from "./dataClassificationTypes";

const RERANKER_STATES: readonly RerankerState[] = ["ok", "needs_configuration", "denied"];

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const text = (value: unknown) => (typeof value === "string" ? value.trim() : "");
const flag = (value: unknown) => (typeof value === "boolean" ? value : null);
const count = (value: unknown) => (typeof value === "number" && Number.isInteger(value) && value >= 0 ? value : null);

const EFFECT_KEYS = ["reranker_allowed", "remote_embeddings_allowed", "seat_mode_allowed"];

/** The plain facts of one level, or null when the value carries none of them. */
export function readEffects(value: unknown): ClassificationEffects | null {
  if (!isRecord(value) || !EFFECT_KEYS.some((key) => typeof value[key] === "boolean")) return null;
  const reasons = isRecord(value.reasons) ? value.reasons : {};
  return {
    rerankerAllowed: flag(value.reranker_allowed),
    rerankerState: RERANKER_STATES.find((state) => state === text(value.reranker_state)) ?? null,
    rerankerReason: text(reasons.reranker_allowed) || null,
    remoteEmbeddingsAllowed: flag(value.remote_embeddings_allowed),
    remoteEmbeddingsReason: text(reasons.remote_embeddings_allowed) || null,
    seatModeAllowed: flag(value.seat_mode_allowed),
    seatModeReason: text(reasons.seat_mode_allowed) || null,
    governedModels: Array.isArray(value.governed_models) ? value.governed_models.map(text).filter(Boolean) : null,
  };
}

/** The ordered levels exactly as the server lists them (objects or plain values). */
export function readLevels(value: unknown): ClassificationLevel[] {
  if (!Array.isArray(value)) return [];
  const seen = new Set<string>();
  const levels: ClassificationLevel[] = [];
  for (const entry of value) {
    const record: Record<string, unknown> = isRecord(entry) ? entry : { value: entry };
    const level = text(record.value);
    if (!level || seen.has(level)) continue;
    seen.add(level);
    levels.push({ value: level, label: text(record.label) || level, description: text(record.description), effects: readEffects(record.effects) });
  }
  return levels;
}

/** The Workspace read model; null when the answer carries no levels (nothing can be chosen then). */
export function readWorkspaceClassification(payload: unknown): WorkspaceClassification | null {
  if (!isRecord(payload)) return null;
  const levels = readLevels(payload.levels);
  if (!levels.length) return null;
  const effective = text(payload.effective) || null;
  const source = text(payload.source);
  const instanceDefault = isRecord(payload.instance_default) ? payload.instance_default.classification : payload.instance_default;
  return {
    effective,
    source: source === "workspace" || source === "instance_default" ? source : "unset",
    cleared: payload.cleared === true,
    instanceDefault: text(instanceDefault) || null,
    levels,
    effects: readEffects(payload.effects) ?? levels.find((level) => level.value === effective)?.effects ?? null,
    canEdit: payload.can_edit === true,
  };
}

export function readSeatMode(payload: unknown): SeatMode | null {
  const value = isRecord(payload) ? text(payload.seat_mode) : "";
  return value === "allowed" || value === "forbidden" ? value : null;
}

/** The Instance default read model; null when the answer carries no levels. */
export function readInstanceDefault(payload: unknown): InstanceDefault | null {
  if (!isRecord(payload)) return null;
  const levels = readLevels(payload.levels);
  if (!levels.length) return null;
  return {
    classification: text(payload.classification) || null,
    environmentInEffect: payload.env_in_effect === true,
    environmentValue: text(payload.env_value) || null,
    presetInEffect: payload.preset_in_effect === true,
    levels,
    unclassifiedWorkspaces: count(payload.unclassified_count),
  };
}

export function levelLabel(levels: ClassificationLevel[], value: string | null): string {
  if (!value) return "Not set";
  return levels.find((level) => level.value === value)?.label || value;
}

/** "Set for this Workspace", "Instance default (x)" or "Not set". */
export function sourceText(model: WorkspaceClassification, locale: Locale = "en"): string {
  if (model.source === "workspace") return cardText(locale, "Set for this Workspace");
  if (model.source === "instance_default") {
    const level = levelLabel(model.levels, model.instanceDefault ?? model.effective);
    return say(locale, `Instance default (${level})`, `Instanzstandard (${cardText(locale, level)})`);
  }
  return cardText(locale, model.cleared ? "Not set (cleared on purpose)" : "Not set");
}

// "needs_configuration" is neither ✓ nor ✗: the instance must be configured before the level matters.
export type EffectStatus = "allowed" | "denied" | "needs_configuration";
// ``words`` replaces the status words when they would contradict the line (local embeddings are not "remote").
export type EffectLine = { key: string; label: string; allowed: boolean; status: EffectStatus; detail: string; words?: string };

const fact = (key: string, label: string, allowed: boolean, detail: string): EffectLine =>
  ({ key, label, allowed, status: allowed ? "allowed" : "denied", detail });

/** The reranker's status: the server's `reranker_state` wins; ✓ only when it is `ok` and the fact says allowed. */
export function rerankerStatus(effects: ClassificationEffects): EffectStatus {
  if (effects.rerankerState === "needs_configuration") return "needs_configuration";
  if (effects.rerankerState === "denied") return "denied";
  return effects.rerankerAllowed ? "allowed" : "denied";
}

/** "What this means here": one ✓/✗ line per fact the server stated; nothing is guessed for an unstated fact. */
export function effectLines(effects: ClassificationEffects | null, locale: Locale = "en"): EffectLine[] {
  if (!effects) return [];
  const lines: EffectLine[] = [];
  const fixed = (english: string) => cardText(locale, english);
  if (effects.rerankerAllowed !== null || effects.rerankerState !== null) {
    const status = rerankerStatus(effects);
    lines.push({
      key: "reranker", label: fixed("Reranker for Knowledge search"), allowed: status === "allowed", status,
      detail: status === "allowed" ? ""
        : status === "needs_configuration"
          ? fixed(rerankerHoldText(effects.rerankerReason) ?? factReasonText(effects.rerankerReason, locale) ?? "the reranker needs configuration on this instance")
          : factReasonText(effects.rerankerReason, locale) ?? "",
    });
  }
  if (effects.remoteEmbeddingsReason === "embedding_space_local") {
    // A local embedding space: nothing remote happens, so the line says that instead of "remote … allowed".
    lines.push({ key: "embeddings", label: fixed("Embeddings for Knowledge"), allowed: true, status: "allowed",
      words: fixed("computed locally"), detail: fixed("nothing is sent out") });
  } else if (effects.remoteEmbeddingsAllowed !== null) {
    lines.push(fact("embeddings", fixed("Remote embeddings for Knowledge"), effects.remoteEmbeddingsAllowed,
      factReasonText(effects.remoteEmbeddingsReason, locale) ?? ""));
  }
  if (effects.seatModeAllowed !== null) {
    lines.push(fact("seat", fixed("Claude subscription (seat) sessions"), effects.seatModeAllowed,
      effects.seatModeAllowed ? "" : seatReasonText(effects.seatModeReason, locale)));
  }
  if (effects.governedModels !== null) {
    lines.push(fact("models", fixed("Governed models through the gateway"), effects.governedModels.length > 0,
      effects.governedModels.length ? effects.governedModels.join(", ") : fixed("no gateway model is approved for this level")));
  }
  return lines;
}

const FACT_REASON_TEXT: Record<string, string> = {
  reranker_not_configured: "no reranker is configured on this instance",
  embedding_space_not_configured: "no embedding space is configured on this instance",
  embedding_space_local: "embeddings are computed locally, nothing is sent out",
  // The classification policy matrix forbids it for this level.
  classification_policy_reranker_forbidden: "the classification policy forbids it for this level",
  classification_policy_remote_embeddings_forbidden: "the classification policy forbids it for this level",
};

/** A reranker or embedding reason in words; another fixed code (a data-policy denial) is shown as the level's refusal. */
function factReasonText(reason: string | null, locale: Locale): string | null {
  if (!reason) return null;
  const known = FACT_REASON_TEXT[reason];
  return known ? cardText(locale, known)
    : say(locale, `the data policy does not admit this level (${reason})`, `die Datenrichtlinie lässt diese Stufe nicht zu (${reason})`);
}

export const NOT_SET_WARNING =
  "Not set: Knowledge search runs without the reranker and remote embeddings, and Claude subscription (seat) sessions are refused, until a classification is set.";

export const CLEAR_HINT = "Not set keeps this Workspace unclassified on purpose: the Instance default will not fill it in.";

const errorRecord = (error: unknown) => (isRecord(error) ? error : null);
const errorMessage = (record: Record<string, unknown> | null) =>
  typeof record?.message === "string" && record.message ? record.message : "";

/** A refused read, in words. */
export function classificationLoadErrorText(error: unknown, locale: Locale = "en"): string {
  const record = errorRecord(error);
  if (record?.status === 404) {
    return cardText(locale, "No data classification is shown: this server does not offer it yet, or you are not a member of this Workspace.");
  }
  if (record?.status === 401 || record?.status === 403) {
    return cardText(locale, "Only members of this Workspace can see its data classification.");
  }
  const why = errorMessage(record) || cardText(locale, "the request failed");
  return say(locale, `The data classification could not be loaded: ${why}.`, `Die Datenklassifizierung konnte nicht geladen werden: ${why}.`);
}

const SAVE_CODE_TEXT: Record<string, string> = {
  data_classification_unknown: "the server does not know this level; reload the page",
  invalid_seat_mode: "the server does not know this seat setting",
  agent_gateway_policy_invalid: "the stored agent gateway policy of this Workspace is invalid; a platform admin must fix it first",
  platform_admin_required: "only a platform admin can change this",
};

/** A refused save, in words: the missing right for a 403, a known refusal code, else the server's message. */
export function classificationSaveErrorText(error: unknown, what = "the classification", locale: Locale = "en"): string {
  const record = errorRecord(error);
  const notSaved = (english: string, german: string) => say(locale, `Not saved: ${english}.`, `Nicht gespeichert: ${german}.`);
  const fixed = (english: string) => notSaved(english, cardText(locale, english));
  if (record?.code === "platform_admin_required") return fixed(SAVE_CODE_TEXT.platform_admin_required);
  if (record?.status === 403) {
    return notSaved(`only Workspace admins and owners can change ${what}`,
      `nur Workspace-Admins und -Eigentümer können ${cardText(locale, what)} ändern`);
  }
  const code = typeof record?.code === "string" ? SAVE_CODE_TEXT[record.code] : undefined;
  if (code) return fixed(code);
  const message = errorMessage(record);
  if (record?.status === 422) {
    const detail = message ? ` (${message})` : "";
    return notSaved(`the server refused this value${detail}`, `der Server hat diesen Wert abgelehnt${detail}`);
  }
  return fixed(message || "the change was refused");
}

/** The Instance default checkbox label, with the count when the server reported it. */
export function applyToUnclassifiedLabel(unclassified: number | null, locale: Locale = "en"): string {
  const label = say(locale, "Also apply to Workspaces that are not classified yet", "Auch auf noch nicht klassifizierte Workspaces anwenden");
  return `${label}${unclassified === null ? "" : ` (${unclassified})`}`;
}

/** How many Workspaces a save classified (`applied_count`), or null when the answer does not say. */
export function readAppliedCount(payload: unknown): number | null {
  return isRecord(payload) ? count(payload.applied_count) : null;
}

/** The confirmation after saving the Instance default; the count is the server's, never assumed. */
export function defaultSavedText(levels: ClassificationLevel[], classification: string | null, applied: boolean, appliedCount: number | null, locale: Locale = "en"): string {
  const level = levelLabel(levels, classification);
  const head = classification ? say(locale, `Saved: the Instance default is ${level}.`, `Gespeichert: Der Instanzstandard ist ${level}.`)
    : say(locale, "Saved: no Instance default.", "Gespeichert: kein Instanzstandard.");
  if (!applied) return head;
  const one = appliedCount === 1;
  const classified = appliedCount === null
    ? say(locale, "The server did not report how many Workspaces were classified", "Der Server hat nicht gemeldet, wie viele Workspaces klassifiziert wurden")
    : say(locale, `${appliedCount} ${one ? "Workspace was" : "Workspaces were"} classified`, `${appliedCount} ${one ? "Workspace wurde" : "Workspaces wurden"} klassifiziert`);
  return `${head} ${classified}; ${say(locale, "Workspaces with their own value or cleared on purpose were left as they are.",
    "Workspaces mit eigenem oder absichtlich entferntem Wert blieben unverändert.")}`;
}

/** Where the Instance default comes from. */
export function defaultSourceText(model: InstanceDefault, locale: Locale = "en"): string {
  const levelOf = (value: string | null) => (value ? levelLabel(model.levels, value) : cardText(locale, "Not set"));
  if (model.environmentInEffect) {
    const level = levelOf(model.environmentValue ?? model.classification);
    return say(locale, `The instance's environment setting is in effect (${level}). Saving here replaces it.`,
      `Die Umgebungseinstellung der Instanz gilt (${level}). Speichern ersetzt sie.`);
  }
  if (model.presetInEffect) {
    const level = levelOf(model.classification);
    return say(locale, `The built-in default is in effect (${level}). Saving here replaces it.`, `Der integrierte Standard gilt (${level}). Speichern ersetzt ihn.`);
  }
  if (!model.classification) {
    return say(locale, "No Instance default is set: new Workspaces start unclassified.", "Kein Instanzstandard festgelegt: Neue Workspaces sind zunächst nicht klassifiziert.");
  }
  return say(locale, "Set here.", "Hier festgelegt.");
}

/** Whether the chosen value ("" = Not set) would change anything when saved. */
export function canSaveDraft(model: WorkspaceClassification, draft: string): boolean {
  if (model.source === "workspace") return draft !== (model.effective ?? "");
  // Without an own value any level is a change (it becomes the Workspace's own); clearing changes something only
  // while the Instance default fills the Workspace in.
  return draft !== "" || model.source === "instance_default";
}

export type DraftPreview = { heading: string; lines: EffectLine[]; warning: string | null; unstated: boolean };

/** "What this means here" for the saved value, or what the chosen value would mean once saved. */
export function draftPreview(model: WorkspaceClassification, draft: string, locale: Locale = "en"): DraftPreview {
  const notSet = cardText(locale, NOT_SET_WARNING);
  if (draft === (model.effective ?? "")) {
    const lines = effectLines(model.effects, locale);
    return { heading: cardText(locale, "What this means here"), lines, warning: model.effective ? null : notSet,
      unstated: !lines.length && Boolean(model.effective) };
  }
  const heading = cardText(locale, "What this would mean after saving");
  if (!draft) return { heading, lines: [], warning: notSet, unstated: false };
  const lines = effectLines(model.levels.find((level) => level.value === draft)?.effects ?? null, locale);
  return { heading, lines, warning: null, unstated: !lines.length };
}
