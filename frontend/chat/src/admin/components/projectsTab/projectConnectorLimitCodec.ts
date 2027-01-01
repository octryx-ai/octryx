import { providerLimits } from "../../providers/installedLimits";
import { splitLines, stringifyStrings, type LimitCodec } from "../../providers/limitTypes";

const codecs = new Map<string, LimitCodec>();
const products = new Map<string, string>();
for (const pack of providerLimits) {
  for (const name of [pack.key, ...(pack.aliases ?? [])]) products.set(name, pack.label);
  for (const [key, codec] of Object.entries(pack.fields ?? {})) {
    if (codecs.has(key)) throw new Error(`Duplicate limit codec: ${key}`);
    codecs.set(key, codec);
  }
}

export const limitKey = (field: string) => codecs.get(field)?.draftKey;
export const productName = (key: string) => products.get(key);

export function unsupportedLimit(field: string, value: unknown) {
  return !codecs.has(field) && value != null && (!Array.isArray(value) || value.some((item) => typeof item !== "string"));
}

export function stringifyLimitField(field: string, value: unknown): string {
  return (codecs.get(field)?.format ?? stringifyStrings)(value);
}

export function parseLimitField(field: string, value: string, stored: unknown): unknown[] {
  return codecs.get(field)?.parse(value, stored) ?? splitLines(value);
}
