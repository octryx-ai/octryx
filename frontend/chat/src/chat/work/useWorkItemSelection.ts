import { useEffect, useState } from "react";

import { loadWorkItem } from "./workPlanListApi";
import type { WorkItem } from "./workItemTypes";

export type WorkItemSelection = {
  item: WorkItem | null;
  loading: boolean;
  error: string | null;
};

// The full Work Item behind a selected id. The Work Item list loads at most 1000 records,
// so a plan row or a `work_item_id` link can point outside it; then the item is read by id from the
// scoped detail endpoint. A plan summary is never used in its place.
// `revision` counts the changes made from the open detail: the item is read again but stays on screen meanwhile, so
// the detail keeps the result it reports. A new `reloadToken` starts over.
export function useWorkItemSelection(
  selectedItemId: string | null,
  items: WorkItem[],
  reloadToken: number,
  load: (workItemId: string) => Promise<WorkItem> = loadWorkItem,
  revision = 0,
): WorkItemSelection {
  const listed = selectedItemId ? items.find((item) => item.id === selectedItemId) || null : null;
  const isListed = listed !== null;
  const [fetched, setFetched] = useState<{ id: string; reloadToken: number; item: WorkItem | null; error: string | null } | null>(null);

  useEffect(() => {
    if (!selectedItemId || isListed) {
      setFetched(null);
      return undefined;
    }
    let active = true;
    const answer = { id: selectedItemId, reloadToken, item: null, error: null };
    setFetched((shown) => (shown?.item && shown.id === selectedItemId && shown.reloadToken === reloadToken ? shown : answer));
    load(selectedItemId)
      .then((item) => {
        if (active) setFetched({ ...answer, item });
      })
      .catch((err: unknown) => {
        if (active) {
          setFetched({ ...answer, error: err instanceof Error ? err.message : "The Work Item could not be loaded." });
        }
      });
    return () => {
      active = false;
    };
  }, [selectedItemId, isListed, reloadToken, load, revision]);

  if (!selectedItemId) return { item: null, loading: false, error: null };
  if (listed) return { item: listed, loading: false, error: null };
  if (!fetched || fetched.id !== selectedItemId) return { item: null, loading: true, error: null };
  return { item: fetched.item, loading: !fetched.item && !fetched.error, error: fetched.error };
}
