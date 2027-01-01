import { lazy, Suspense, useMemo, useState } from "react";
import { text, useLocale } from "../../../i18n/index";
import { reviewStart } from "./reviewImpactModel";
import type { ChangeOrigin } from "./reviewTargets";
import { incompleteChanges, visibleChanges, wholeChange } from "./reviewScope";
import type { ChangeFile, ChangeView } from "./types";

const CodeMap = lazy(async () => ({ default: (await import("../map/CodeMap")).CodeMap }));

export function ReviewImpact({ workspaceId, origin, file, change }: {
  workspaceId?: string | null; origin?: ChangeOrigin | null; file?: ChangeFile | null; change: ChangeView | null;
}) {
  const locale = useLocale();
  const [open, setOpen] = useState(false);
  const diff = useMemo(() => ({
    changed: visibleChanges(change), incompleteDiff: incompleteChanges(change), whole: wholeChange(change),
  }), [change]);
  const selected = file && origin ? reviewStart(file, origin) : null;
  const other = diff.whole?.files[0];
  const start = selected ?? (other ? { repositoryId: other.repository, before: null, after: null } : null);
  if (!workspaceId || !start) return null;
  return <details className="coding-changes__impact" onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary>{text(locale, "Change impact and tests", "Auswirkungen und Tests")}</summary>
    {open ? <Suspense fallback={<p role="status">{text(locale, "Loading…", "Wird geladen…")}</p>}>
      <CodeMap key={workspaceId} workspaceId={workspaceId} review={{ ...start, ...diff, openMap: true }} />
    </Suspense> : null}
  </details>;
}
