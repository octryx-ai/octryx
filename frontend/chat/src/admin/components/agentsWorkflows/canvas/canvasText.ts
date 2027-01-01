import { getLocale, text, type Locale } from "../../../../i18n/index";

export type Words = readonly [english: string, german: string];
/** A message kept in state: our own words in both languages, or the server's text as it came. */
export type CanvasMessage = string | Words;

export const say = (english: string, german: string): string => text(getLocale(), english, german);
export const sayWords = (words: Words): string => say(words[0], words[1]);
export const sayMessage = (message: CanvasMessage): string => (typeof message === "string" ? message : sayWords(message));

/** Builds a memoised value that contains words: naming the language makes it a dependency of the memo. */
export const inLocale = <T>(_locale: Locale, build: () => T): T => build();

export const orWord = (): string => say(" or ", " oder ");

export const countOf = (count: number, one: Words, many: Words): string => `${count} ${sayWords(count === 1 ? one : many)}`;
export const BOX: Words = ["box", "Box"];
export const BOXES: Words = ["boxes", "Boxen"];
export const legendSwitchText = (open: boolean): string => (open ? say("Hide legend", "Legende ausblenden") : say("Legend", "Legende"));
export const foldSwitchText = (allFolded: boolean): string =>
  (allFolded ? say("Unfold groups", "Gruppen aufklappen") : say("Fold groups", "Gruppen zuklappen"));

export const errorMessage =(error: unknown, fallback: CanvasMessage): CanvasMessage =>
  (error instanceof Error ? error.message : fallback);
