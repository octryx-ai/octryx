// Classification level catalog: reading levels, new level keys, positions, checks and retire refusals.
import type { Rules } from "../../../features/dataClassification/classificationPolicyModel";
import { text as t, type Locale } from "../../../i18n/index";
import { cellDisplay, cellValue, type MatrixRow } from "./classificationMatrixRows";
import { isRecord, list, text } from "./classificationValueReaders";

// ---- level catalog ------------------------------------------------------------------------------

export type CatalogLevel = {
  key: string;
  rank: number;
  label: string;
  color: string;
  description: string;
  models_allowed: boolean;
  builtin: boolean;
};

export const LEVEL_KEY_PATTERN = /^[a-z][a-z0-9_]{1,29}$/;

export function readCatalog(value: unknown): CatalogLevel[] | null {
  if (!Array.isArray(value)) return null;
  const levels = value.filter(isRecord).filter((item) => typeof item.key === "string" && typeof item.rank === "number")
    .map((item) => ({
      key: String(item.key), rank: Number(item.rank), label: text(item.label) || String(item.key), color: text(item.color) || "custom",
      description: text(item.description), models_allowed: item.models_allowed !== false, builtin: item.builtin === true,
    }));
  return levels.sort((a, b) => a.rank - b.rank);
}

/** The level key a name suggests (immutable once saved): lower case, digits and underscores, starts with a letter. */
export function levelKeyFrom(name: string): string {
  const slug = name.toLowerCase().trim().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  return (/^[a-z]/.test(slug) ? slug : slug ? `l_${slug}` : "").slice(0, 30);
}

/** Where a new level can go: after level `index` (between it and the next one, or at the end). */
export function positionOptions(catalog: CatalogLevel[], locale: Locale = "en"): { index: number; text: string }[] {
  return catalog.map((level, index) => {
    const next = catalog[index + 1];
    return {
      index,
      text: next ? t(locale, `Between ${level.label} and ${next.label}`, `Zwischen ${level.label} und ${next.label}`)
        : t(locale, `After ${level.label}`, `Nach ${level.label}`),
    };
  });
}

/** A free rank after position `index`, or null when no whole number fits between the neighbours. */
export function rankAfter(catalog: CatalogLevel[], index: number): number | null {
  const lower = catalog[index];
  const upper = catalog[index + 1];
  if (!lower) return null;
  if (!upper) return lower.rank + 100;
  const middle = Math.floor((lower.rank + upper.rank) / 2);
  return middle > lower.rank && middle < upper.rank ? middle : null;
}

export type LevelCheck = { state: "ok" | "bad" | "info"; text: string };

export function newLevelChecks(catalog: CatalogLevel[], key: string, label: string, index: number, locale: Locale = "en"): LevelCheck[] {
  const rank = rankAfter(catalog, index);
  const lower = catalog[index];
  const upper = catalog[index + 1];
  const valid = LEVEL_KEY_PATTERN.test(key);
  const unique = !catalog.some((level) => level.key === key);
  return [
    { state: label.trim() ? "ok" : "bad", text: label.trim() ? t(locale, "The level has a name", "Die Stufe hat einen Namen")
      : t(locale, "Enter a name", "Geben Sie einen Namen ein") },
    { state: valid ? "ok" : "bad", text: valid ? t(locale, `Key ${key} is valid`, `Der Schlüssel ${key} ist gültig`)
      : t(locale, "The key must start with a letter: a–z, 0–9, _ (2–30)", "Der Schlüssel muss mit einem Buchstaben beginnen: a–z, 0–9, _ (2–30)") },
    { state: unique ? "ok" : "bad", text: unique ? t(locale, "The key is unique", "Der Schlüssel ist eindeutig")
      : t(locale, `A level with the key ${key} already exists`, `Eine Stufe mit dem Schlüssel ${key} gibt es bereits`) },
    rank === null
      ? { state: "bad", text: t(locale, "No free rank between these two levels", "Kein freier Rang zwischen diesen beiden Stufen") }
      : { state: "ok", text: upper
        ? t(locale, `Rank ${rank} sits between ${lower.label} (${lower.rank}) and ${upper.label} (${upper.rank}); existing ranks do not move`,
          `Rang ${rank} liegt zwischen ${lower.label} (${lower.rank}) und ${upper.label} (${upper.rank}); bestehende Ränge bleiben unverändert`)
        : t(locale, `Rank ${rank} comes after ${lower?.label} (${lower?.rank})`, `Rang ${rank} folgt auf ${lower?.label} (${lower?.rank})`) },
    { state: "info", text: t(locale, "No Workspace uses this level yet; it can be retired until one does",
      "Noch nutzt kein Arbeitsbereich diese Stufe; bis dahin kann sie stillgelegt werden") },
  ];
}

/** The rows whose value at a level restricts something (they generate a policy). */
export function restrictingRows(rows: MatrixRow[], rules: Rules | undefined): MatrixRow[] {
  return rows.filter((row) => !row.derived && !row.notEnforced && ["no", "part"].includes(cellDisplay(row, cellValue(row, rules)).tone));
}

const REFERENCE_KIND: Record<string, [string, string]> = {
  workspace: ["Workspace", "Arbeitsbereich"], default_level: ["Level for new Workspaces", "Stufe für neue Arbeitsbereiche"],
  model: ["Model", "Modell"], custom_policy: ["Custom policy", "Eigene Richtlinie"], test_case: ["Test case", "Testfall"],
};
const referenceKind = (kind: string, locale: Locale) => (REFERENCE_KIND[kind] ? t(locale, ...REFERENCE_KIND[kind]) : kind);

/** A refused retire, with what still uses the level. */
export function levelInUseText(error: unknown, locale: Locale = "en"): string | null {
  const record = isRecord(error) ? error : null;
  if (record?.code !== "classification_level_in_use") return null;
  const detail = isRecord(record.detail) ? record.detail : record;
  const references = list(detail.references).filter(isRecord)
    .map((item) => `${referenceKind(text(item.kind), locale)} ${text(item.name)}`);
  const named = references.length ? `: ${references.join(", ")}` : "";
  return t(locale, `The level is still in use${named}. Move these to another level first.`,
    `Die Stufe wird noch verwendet${named}. Weisen Sie diesen zuerst eine andere Stufe zu.`);
}
