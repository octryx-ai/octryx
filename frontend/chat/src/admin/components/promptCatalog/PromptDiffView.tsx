import { text as t, useLocale } from "../../../i18n/index";
import { diffLines } from "./promptCatalogModel";
import type { PromptDiff } from "./promptCatalogTypes";

// The unified diff of a version against the body it would replace at its scope.
export function PromptDiffView({ diff, onClose }: { diff: PromptDiff; onClose: () => void }) {
  const locale = useLocale();
  return (
    <div className="ws-section" data-testid="pc-diff">
      <div className="admin-panel__section-header">
        <span>{t(locale, "Diff against", "Vergleich mit")} {diff.baseline}</span>
        <button type="button" className="admin-panel__action-btn" onClick={onClose}>
          {t(locale, "Close diff", "Vergleich schließen")}
        </button>
      </div>
      {diff.identical ? (
        <span className="ws-muted">{t(locale, "Identical to the body it would replace.", "Identisch mit dem Text, den er ersetzen würde.")}</span>
      ) : (
        <pre className="pc-diff">
          {diffLines(diff.diff).map((line, index) => (
            <span key={index} className={`pc-diff__line pc-diff__line--${line.kind}`}>
              {line.text}
              {"\n"}
            </span>
          ))}
        </pre>
      )}
    </div>
  );
}
