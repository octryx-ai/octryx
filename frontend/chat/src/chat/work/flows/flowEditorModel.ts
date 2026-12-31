// The flow editor's model: a flow is a straight line of blocks of the kinds the server lists (GET .../blocks). The
// server compiles and checks the line; this file only reads its answers and keeps the line in order.
import { text as inLocale, type Locale } from "../../../i18n/index";
import { message, type Message } from "./flowText";
import { readWhen, type When } from "./whenModel";
import { flowPath, FLOWS_PATH } from "./workFlowsModel";

export const blocksPath = `${FLOWS_PATH}/blocks`;
export const editorPath = (flowId: string) => flowPath(flowId, "/editor");
export const draftPath = (flowId: string) => flowPath(flowId, "/draft");
export const publishPath = (flowId: string) => flowPath(flowId, "/publish");

export type BlockFieldKind = "text" | "choice" | "query";
export type BlockField = { name: string; label: string; kind: BlockFieldKind; required: boolean; optionsPath: string };
export type BlockKind = {
  kind: string; title: string; maxCount: number | null; consumes: string[]; consumesAny: string[]; produces: string[];
  fields: BlockField[];
};
export type Block = { id?: string; kind: string; [field: string]: unknown };
export type Editor = {
  mayChange: boolean; editable: boolean; blocks: Block[] | null; draft: Block[] | null; review: string | null;
  kinds: BlockKind[];
};
/** queryFields: the query keys a source takes; null: every key. */
export type Option = { value: string; label: string; onChangeOnly: boolean; queryFields?: string[] | null };

const record = (value: unknown): Record<string, unknown> =>
  value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : {};
const text = (value: unknown) => (typeof value === "string" ? value : "");
const texts = (value: unknown) => (Array.isArray(value) ? value.map(text).filter(Boolean) : []);
const FIELD_KINDS: BlockFieldKind[] = ["text", "choice", "query"];

function readField(raw: unknown): BlockField | null {
  const item = record(raw);
  const kind = FIELD_KINDS.find((known) => known === item.kind);
  if (!text(item.name) || !kind) return null;
  return { name: text(item.name), label: text(item.label) || text(item.name), kind, required: item.required !== false,
    optionsPath: text(item.options_path) };
}

export function readKinds(payload: unknown): BlockKind[] {
  const kinds = record(payload).kinds;
  return (Array.isArray(kinds) ? kinds : []).map((raw) => {
    const item = record(raw);
    return { kind: text(item.kind), title: text(item.title) || text(item.kind),
      maxCount: typeof item.max_count === "number" ? item.max_count : null, consumes: texts(item.consumes),
      consumesAny: texts(item.consumes_any),
      produces: texts(item.produces),
      fields: (Array.isArray(item.fields) ? item.fields : []).map(readField).filter((field): field is BlockField => field !== null) };
  }).filter((kind) => kind.kind);
}

const readBlocks = (value: unknown): Block[] | null =>
  Array.isArray(value) ? value.map(record).filter((block) => text(block.kind)).map((block) => ({ ...block, kind: text(block.kind) })) : null;

export function readEditor(payload: unknown): Editor {
  const item = record(payload);
  return { mayChange: item.may_change === true, editable: item.editable === true, blocks: readBlocks(item.blocks),
    draft: readBlocks(item.draft), review: text(item.review) || null, kinds: readKinds(item) };
}

// A choice's options come from the path the field names: the first list in the answer, without what is not usable here.
export function readOptions(payload: unknown): Option[] {
  const list = Object.values(record(payload)).find(Array.isArray) as unknown[] | undefined;
  return (list ?? []).map(record).filter((item) => item.bound !== false && item.available !== false)
    .map((item) => {
      const value = text(item.key) || text(item.id);
      return { value, label: text(item.title) || text(item.name) || value, onChangeOnly: item.built_in === true,
        ...(Array.isArray(item.query_fields) ? { queryFields: item.query_fields.map(String) } : {}) };
    }).filter((option) => option.value);
}

// What a Read block's query may keep for its source: a source that takes no window (what started the run) gets none,
// so the editor never saves a query the server refuses.
export function queryFor(query: Record<string, unknown>, fields: string[] | null | undefined): Record<string, unknown> {
  if (!fields) return query;
  return Object.fromEntries(Object.entries(query).filter(([key]) => key === "limit" || fields.includes(key)));
}

export const takesQuery = (fields: string[] | null | undefined, key: string) => !fields || fields.includes(key);

// A built-in source (what started the run) is offered once the flow starts on a change; a chosen one always stays shown.
export const shownOptions = (options: Option[], startsOnChange: boolean, current: string): Option[] =>
  options.filter((option) => !option.onChangeOnly || startsOnChange || option.value === current);

export const optionsUrl = (path: string, workspaceId: string) => path.replace("{workspace_id}", encodeURIComponent(workspaceId));

export function canAdd(kinds: BlockKind[], blocks: Block[], kind: string): boolean {
  const spec = kinds.find((item) => item.kind === kind);
  return Boolean(spec) && (spec?.maxCount === null || blocks.filter((block) => block.kind === kind).length < (spec?.maxCount ?? 0));
}

export function addBlock(kinds: BlockKind[], blocks: Block[], kind: string): Block[] {
  const spec = kinds.find((item) => item.kind === kind);
  if (!spec || !canAdd(kinds, blocks, kind)) return blocks;
  const block: Block = { kind };
  for (const field of spec.fields) block[field.name] = field.kind === "query" ? { since: "-24h" } : "";
  return [...blocks, block];
}

export function moveBlock(blocks: Block[], index: number, delta: -1 | 1): Block[] {
  const target = index + delta;
  if (target < 0 || target >= blocks.length) return blocks;
  const next = [...blocks];
  [next[index], next[target]] = [next[target], next[index]];
  return next;
}

export const removeBlock = (blocks: Block[], index: number) => blocks.filter((_block, at) => at !== index);

// The blocks that make one of these, by their titles: what a person can add, not an internal name.
const makers = (kinds: BlockKind[], names: string[], locale: Locale) => {
  const titles = kinds.filter((kind) => kind.produces.some((name) => names.includes(name)))
    .map((kind) => inLocale(locale, `'${kind.title}'`, `„${kind.title}“`));
  return titles.length ? titles.join(inLocale(locale, " or ", " oder ")) : names.join(", ");
};

// What a block needs that nothing before it makes, as the blocks to add: shown at once, the server still decides.
export function missingInputs(kinds: BlockKind[], blocks: Block[], locale: Locale = "en"): Record<number, string[]> {
  const made = new Set<string>();
  const missing: Record<number, string[]> = {};
  blocks.forEach((block, index) => {
    const spec = kinds.find((item) => item.kind === block.kind);
    const lacking = (spec?.consumes ?? []).filter((name) => !made.has(name)).map((name) => makers(kinds, [name], locale));
    const any = spec?.consumesAny ?? [];
    if (any.length && !any.some((name) => made.has(name))) lacking.push(makers(kinds, any, locale));
    if (lacking.length) missing[index] = lacking;
    for (const name of spec?.produces ?? []) made.add(name);
  });
  return missing;
}

export const WINDOWS: { value: string; label: Message }[] = [
  { value: "-24h", label: message("Last 24 hours", "Letzte 24 Stunden") },
  { value: "-72h", label: message("Last 3 days", "Letzte 3 Tage") },
  { value: "-7d", label: message("Last 7 days", "Letzte 7 Tage") }];

const PUBLISHED = message("Published: the next run uses it.", "Veröffentlicht: Der nächste Lauf verwendet diese Version.");
const IN_REVIEW = message("Waiting for a second admin to review it; the flow runs its published version until then.",
  "Wartet auf die Prüfung durch einen zweiten Admin; bis dahin läuft der Flow mit der veröffentlichten Version.");
export const publishedWord = (state: string): Message => (state === "published" ? PUBLISHED : IN_REVIEW);

export const generatePath = `${FLOWS_PATH}/generate`;
export type Gap = { need: string; missing: string };
export type Generated = {
  blocks: Block[]; gaps: Gap[]; schedule: { cron: string; timezone: string | null } | null; valid: boolean;
  problem: string; draft: Block[] | null;
  /** The changes the description says start the flow: a proposal, set only by the person's own choice. */
  when: When[];
};

export function readGenerated(payload: unknown): Generated {
  const item = record(payload);
  const schedule = record(item.schedule);
  return {
    blocks: readBlocks(item.blocks) ?? [], valid: item.valid === true, problem: text(item.problem),
    gaps: (Array.isArray(item.gaps) ? item.gaps : []).map(record)
      .map((gap) => ({ need: text(gap.need), missing: text(gap.missing) })).filter((gap) => gap.need || gap.missing),
    schedule: text(schedule.cron) ? { cron: text(schedule.cron), timezone: text(schedule.timezone) || null } : null,
    draft: readBlocks(record(item.editor).draft),
    when: readWhen(item.when),
  };
}

export const gapText = (gap: Gap, locale: Locale = "en") => (gap.missing
  ? inLocale(locale, `${gap.need || "This"}: needs ${gap.missing}`, `${gap.need || "Das"}: benötigt ${gap.missing}`) : gap.need);
