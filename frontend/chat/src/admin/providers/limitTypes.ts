export type LimitCodec = {
  draftKey?: string;
  format: (value: unknown) => string;
  parse: (value: string, stored: unknown) => unknown[];
};

export type ProviderLimits = {
  key: string;
  label: string;
  aliases?: string[];
  fields?: Record<string, LimitCodec>;
};

export function splitLines(value: string): string[] {
  return value.split(/[\n,]+/).map((item) => item.trim()).filter(Boolean);
}

export function stringifyList(value: unknown, format: (entry: unknown) => string): string {
  return Array.isArray(value) ? value.map(format).filter(Boolean).join("\n") : "";
}

export const stringifyStrings = (value: unknown) =>
  stringifyList(value, (entry) => typeof entry === "string" ? entry : "");

export function objectList(key: string): LimitCodec {
  return {
    format: (value) => stringifyList(value, (entry) => {
      if (typeof entry === "string") return entry;
      return entry && typeof entry === "object" ? String((entry as Record<string, unknown>)[key] ?? "").trim() : "";
    }),
    parse: (value) => splitLines(value).map((item) => ({ [key]: item, enabled: true })),
  };
}
