import type { Locale } from "../../i18n/index";
import { handlingText } from "./contentHandlingGerman";

// Person names and places (named-entity recognition): offered only where the instance loaded a model, acting only once
// the Workspace chose its languages.
export type NerSetting = { installed: string[]; languages: string[] };
type Kind = { kind: string; action: string; isDefault: boolean };

export const NER_KINDS = ["person_name", "location"];
export const isNerKind = (kind: string) => NER_KINDS.includes(kind);

const LANGUAGE_NAMES: Record<string, string> = { de: "German", en: "English" };
export const languageName = (code: string, locale: Locale = "en") => handlingText(locale, LANGUAGE_NAMES[code] ?? code);

const strings = (value: unknown) =>
  (Array.isArray(value) ? value.filter((item): item is string => typeof item === "string" && item.trim() !== "") : []);

export function readNer(value: unknown): NerSetting {
  const record = typeof value === "object" && value !== null && !Array.isArray(value) ? value as Record<string, unknown> : {};
  return { installed: strings(record.installed), languages: strings(record.languages) };
}

// Without an installed model the kinds are not offered, unless one still acts (its model failed to load since): then
// it stays visible, so an admin can set it back.
export const offeredKind = (kind: Kind, ner: NerSetting) =>
  !isNerKind(kind.kind) || ner.installed.length > 0 || (!kind.isDefault && kind.action !== "none");

export const NER_LANGUAGES_FIRST = "Choose the languages for person names and places above first.";

export function nerChoiceProblem(kind: string, choice: string, ner: NerSetting, locale: Locale = "en"): string | null {
  if (!isNerKind(kind) || choice === "default" || choice === "none") return null;
  return ner.languages.length ? null : handlingText(locale, NER_LANGUAGES_FIRST);
}

export const actingNerKinds = (kinds: Kind[]) =>
  kinds.filter((kind) => isNerKind(kind.kind) && !kind.isDefault && kind.action !== "none");

export function languagesProblem(chosen: string[], kinds: Kind[], locale: Locale = "en"): string | null {
  if (chosen.length || !actingNerKinds(kinds).length) return null;
  return handlingText(locale, "Person names or places still act: set them to the default before choosing no language.");
}

export const sameLanguages = (left: string[], right: string[]) =>
  left.length === right.length && [...left].sort().join(",") === [...right].sort().join(",");

export const NER_COST_NOTE = "Each chosen language checks every platform model call and reply of this Workspace: about "
  + "40 ms per KB of text per language. A text too long or too slow to check in time is withheld, never sent unread. "
  + "Coding agents' gateway calls and tool results are not checked for these kinds.";

export const NER_REFUSAL_TEXT: Record<string, string> = {
  content_handling_ner_language_unavailable: "This language has no named-entity model on this instance (any more).",
  content_handling_ner_languages_required: NER_LANGUAGES_FIRST,
  content_handling_ner_languages_in_use: "Person names or places still act: set them to the default first.",
};
