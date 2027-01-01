// The code changes of a mobile chat's Mac jobs, one expandable diff per change.

import { text, useLocale } from "../i18n/index";
import { codeChanges } from "./mobileFilesArtifacts";

export function JobCodeChanges({ changes }: { changes: ReturnType<typeof codeChanges> }) {
  const locale = useLocale();
  const title = text(locale, "Code changes", "Codeänderungen");
  return (
    <section className="m-changes" aria-label={title}>
      <span className="m-eyebrow">{title} · {changes.length}</span>
      {changes.map((change) => (
        <details key={change.key}>
          <summary>
            {change.tool} · {change.file}
          </summary>
          <pre>{change.diff || text(locale, "No diff sent for this change.", "Für diese Änderung wurde kein Diff gesendet.")}</pre>
        </details>
      ))}
    </section>
  );
}
