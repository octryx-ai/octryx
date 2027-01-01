import { useLocale } from "../../../i18n/index";
import { promptRefusalText, type PromptRefusal } from "./promptRefusals";

// A refusal in plain words only (run texts brief: never raw codes); the code stays on the element for support.
export function PromptRefusalBox({ refusal }: { refusal: PromptRefusal | null }) {
  const locale = useLocale();
  if (!refusal) return null;
  return (
    <div className="ws-alert ws-alert--error" role="alert" data-refusal-code={refusal.code}>
      <span>{promptRefusalText(refusal, locale)}</span>
    </div>
  );
}
