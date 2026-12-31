// The Work area's loaded data: items, whether the Workspace has an intake, and workflows of a Workspace.
import { useLayoutEffect, useRef, useState } from "react";

import { text, useLocale } from "../../i18n/index";
import { loadIntakeOverview } from "./intake/workIntakeApi";
import { loadWorkItems, loadWorkflows } from "./workApi";
import type { WorkItem } from "./workItemTypes";
import type { WorkWorkflowDefinition } from "../../features/work/workSyncWorkflowTypes";

function incompleteList(locale: ReturnType<typeof useLocale>, loaded: number, total: number) {
  return text(locale, `Showing ${loaded} of ${total} items. Refresh to load the rest.`,
    `${loaded} von ${total} Einträgen sichtbar. Aktualisieren, um den Rest zu laden.`);
}

export function useWorkAreaData(workspaceId: string | undefined, canManageWork: boolean) {
  const locale = useLocale();
  const [items, setItems] = useState<WorkItem[]>([]);
  const [hasIntakes, setHasIntakes] = useState(false);
  const [workflows, setWorkflows] = useState<WorkWorkflowDefinition[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const asked = useRef(0);
  const shownWorkspace = useRef(workspaceId);

  // Runs before the caller's own effect that loads the chosen Workspace.
  useLayoutEffect(() => {
    shownWorkspace.current = workspaceId;
    ++asked.current;
    setItems([]);
    setHasIntakes(false);
    setWorkflows([]);
    setError(null);
    setLoading(true);
    // Leaving the Workspace or the area also stops the pages still to be asked for.
    return () => { asked.current += 1; };
  }, [workspaceId]);

  async function refresh() {
    // An action started in the previous Workspace can finish, and ask for a reload, after the switch.
    if (shownWorkspace.current !== workspaceId) return;
    const ticket = ++asked.current;
    setLoading(true);
    setError(null);
    let incomplete: string | null = null;
    try {
      const [nextItems, nextHasIntakes, nextWorkflows] = await Promise.all([
        // Board, table, counts and filter options all come from these items, so the list is read to its end.
        loadWorkItems(null, workspaceId, {
          isCurrent: () => ticket === asked.current,
          onIncomplete: (loaded, total) => { incomplete = incompleteList(locale, loaded, total); },
        }),
        // The Workspace's intakes are the Work role's; a reader does not ask for them.
        canManageWork && workspaceId
          ? loadIntakeOverview(workspaceId).then((overview) => overview.intakes.length > 0)
          : Promise.resolve(false),
        loadWorkflows(),
      ]);
      if (ticket !== asked.current) return; // another Workspace or a newer refresh was asked for
      setItems(nextItems);
      setHasIntakes(nextHasIntakes);
      setWorkflows(nextWorkflows);
      setError(incomplete);
    } catch (err) {
      if (ticket !== asked.current) return;
      setError(err instanceof Error ? err.message : text(locale, "Failed to load work items", "Einträge konnten nicht geladen werden"));
    } finally {
      if (ticket === asked.current) setLoading(false);
    }
  }

  return { items, hasIntakes, workflows, loading, error, refresh };
}
