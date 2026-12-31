// The words of Work › Flows. State keeps a Message, never a finished sentence, so a language switch redraws it.
import { text, useLocale, type Locale } from "../../../i18n/index";

export type Message = { en: string; de: string };
type Refusal = { detail?: unknown; message?: string } | null | undefined;

export const message = (en: string, de: string): Message => ({ en, de });
export const say = (locale: Locale, item: Message) => text(locale, item.en, item.de);

// The server's own words stay as sent in both languages; only the fallback is ours to translate.
export function failure(error: Refusal, fallback: Message): Message {
  const words = (typeof error?.detail === "string" && error.detail) || error?.message;
  return words ? message(words, words) : fallback;
}

export function useFlowText() {
  const locale = useLocale();
  return { locale, t: (en: string, de: string) => text(locale, en, de) };
}

export const bindHint = (locale: Locale) => text(locale,
  "To add one, write “@Octryx post briefs here” in the chat channel.",
  "Um einen Kanal hinzuzufügen, schreibe „@Octryx post briefs here“ in den Chat-Kanal.");
