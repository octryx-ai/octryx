import { useState } from "react";

import type { ThreadGroup } from "../chatThreadTypes";
import { countThreadStatuses, filterGroupsByStatus, groupTotal } from "./threadStatus";
import type { ThreadStatusFilterValue } from "./threadStatusText";
import type { ThreadBulkController } from "./useThreadBulk";

/** The status filter of the chat list, over the chats the scope and the search show. */
export function useThreadStatusFilter(groups: ThreadGroup[], threadBulk: ThreadBulkController) {
  const [filter, setFilter] = useState<ThreadStatusFilterValue>("all");
  const counts = countThreadStatuses(groups);
  const onChange = (next: ThreadStatusFilterValue) => {
    if (next === filter) {
      return;
    }
    setFilter(next);
    // The server resolves a "Select all" scope without knowing the status, so it would act on hidden chats.
    if (threadBulk.bulkMode) {
      Object.keys(threadBulk.selection.scopes).forEach((projectId) => threadBulk.clearScope(projectId));
    }
  };
  return {
    groups: filterGroupsByStatus(groups, filter),
    active: filter !== "all",
    controls: {
      filter,
      counts,
      loaded: counts.all,
      total: groups.reduce((sum, group) => sum + groupTotal(group), 0),
      onChange,
    },
  };
}
