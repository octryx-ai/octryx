import { useLocale } from "../../i18n/index";
import { handlingText } from "./contentHandlingGerman";
import { contentHandlingSaveErrorText } from "./workspaceContentHandlingModel";

export type SaveOutcome = { ok: true } | { ok: false; error: unknown } | null;

// How a content handling save ended, in the shown language.
export function SaveMessage({ outcome, testId }: { outcome: SaveOutcome; testId: string }) {
  const locale = useLocale();
  if (!outcome) return null;
  return (
    <p className={outcome.ok ? "admin-panel__success" : "work-area__error"} role={outcome.ok ? "status" : "alert"} data-testid={testId}>
      {"error" in outcome ? contentHandlingSaveErrorText(outcome.error, locale) : handlingText(locale, "Saved.")}
    </p>
  );
}
