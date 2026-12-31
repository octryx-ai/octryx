// Tolerant readers of a box's untyped configuration, shared by the side panel's checks.
export const text = (value: unknown) => (typeof value === "string" ? value.trim() : "");
export const record = (value: unknown): Record<string, unknown> | null =>
  value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : null;
export const list = (value: unknown) => (Array.isArray(value) ? value : []);
