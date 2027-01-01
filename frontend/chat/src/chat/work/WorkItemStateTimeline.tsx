import { useEffect, useState } from "react";

import { text, useLocale } from "../../i18n/index";
import { loadWorkItemStateEvents } from "./workTransitionApi";
import { itemTime, stateText } from "./WorkItemDetailText";
import { sourceEffectIn } from "./WorkItemTransitionText";
import type { WorkStateEvent, WorkWorkflowDefinition } from "../../features/work/workSyncWorkflowTypes";

// The Work Item's audit timeline of state events: every applied transition and every preview (dry
// run), newest first, with what was written to its source. Reloads when `reloadKey` changes (after an apply).
export function WorkItemStateTimeline({ workItemId, sourceType, reloadKey = 0, workflows = [] }: {
  workItemId: string;
  sourceType: string | null | undefined;
  reloadKey?: number;
  // L-f: states by their human label.
  workflows?: WorkWorkflowDefinition[];
}) {
  const locale = useLocale();
  const [events, setEvents] = useState<WorkStateEvent[] | null>(null);
  const [failure, setFailure] = useState<{ message: string } | null>(null);

  useEffect(() => {
    let cancelled = false;
    // Another item (or a reload) never shows the previous item's events while loading.
    setEvents(null);
    setFailure(null);
    void loadWorkItemStateEvents(workItemId)
      .then((items) => {
        if (!cancelled) setEvents(items);
      })
      .catch((err) => {
        if (!cancelled) setFailure({ message: err instanceof Error ? err.message : "" });
      });
    return () => {
      cancelled = true;
    };
  }, [workItemId, reloadKey]);

  if (failure) {
    return (
      <p className="work-detail__empty" role="alert">
        {failure.message || text(locale, "Failed to load the audit timeline", "Der Verlauf konnte nicht geladen werden")}
      </p>
    );
  }
  if (!events) return <p className="work-detail__empty">{text(locale, "Loading the audit timeline…", "Verlauf wird geladen…")}</p>;
  if (!events.length) {
    return <p className="work-detail__empty">{text(locale, "No state change recorded yet.", "Noch keine Statusänderung aufgezeichnet.")}</p>;
  }
  return (
    <ul className="work-detail__object-list" data-testid="state-timeline">
      {events.map((event) => (
        <li key={event.id}>
          <strong>
            {event.from_state ? stateText(locale, event.from_state, workflows) : "—"} → {stateText(locale, event.to_state, workflows)}
          </strong>{" "}
          · {event.dry_run ? text(locale, "preview (dry run)", "Vorschau (Probelauf)") : text(locale, "applied", "angewendet")}
          {" · "}{itemTime(locale, event.created_at)}
          {event.reason ? <div>{text(locale, "Reason", "Grund")}: {event.reason}</div> : null}
          <div>{sourceEffectIn(locale, event, sourceType)}</div>
        </li>
      ))}
    </ul>
  );
}
