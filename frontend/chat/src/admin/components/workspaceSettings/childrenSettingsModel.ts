// Workspace → Rules → Child sessions: children.max_parallel / max_total / default_budget_usd / max_budget_usd.

export type ChildrenField = "max_parallel" | "max_total" | "default_budget_usd" | "max_budget_usd";
export type ChildrenSettings = Record<ChildrenField, number | null> & {
  defaults: { max_parallel: number; max_total: number };
  maxParallelCeiling: number;
  serverRunnersOff: boolean;
};

export const CHILDREN_FIELDS: { key: ChildrenField; label: string; whole: boolean }[] = [
  { key: "max_parallel", label: "Child sessions at once", whole: true },
  { key: "max_total", label: "Child sessions per session in all", whole: true },
  { key: "default_budget_usd", label: "Default budget per child (USD)", whole: false },
  { key: "max_budget_usd", label: "Maximum budget per child (USD)", whole: false },
];

const num = (value: unknown): number | null => (typeof value === "number" && Number.isFinite(value) ? value : null);

export function readChildrenSettings(answer: unknown): ChildrenSettings | null {
  if (!answer || typeof answer !== "object") return null;
  const row = answer as Record<string, unknown>;
  const defaults = row.defaults && typeof row.defaults === "object" ? row.defaults as Record<string, unknown> : {};
  return {
    max_parallel: num(row.max_parallel),
    max_total: num(row.max_total),
    default_budget_usd: num(row.default_budget_usd),
    max_budget_usd: num(row.max_budget_usd),
    defaults: { max_parallel: num(defaults.max_parallel) ?? 3, max_total: num(defaults.max_total) ?? 24 },
    maxParallelCeiling: num(row.max_parallel_ceiling) ?? 10,
    serverRunnersOff: row.server_runners_off === true,
  };
}

// An empty field is the default (no budget unless set); anything else must be a positive number.
export function childrenValue(text: string, whole: boolean): number | null | "invalid" {
  const trimmed = text.trim();
  if (!trimmed) return null;
  const value = Number(trimmed);
  if (!Number.isFinite(value) || value <= 0 || (whole && !Number.isInteger(value))) return "invalid";
  return value;
}

export function childrenDefaultsText(settings: ChildrenSettings): string {
  return `empty = ${settings.defaults.max_parallel} at once (at most ${settings.maxParallelCeiling}), `
    + `${settings.defaults.max_total} in all, no budget`;
}
