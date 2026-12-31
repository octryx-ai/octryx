import { useLocale } from "../i18n/index";
import { knownText } from "./knownChatText";

/** One of the chat pages' fixed sentences in the chosen language; any other text as it is. */
export function KnownText({ value }: { value: string }) {
  return <>{knownText(useLocale(), value)}</>;
}
