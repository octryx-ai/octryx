import { useOpsText } from "./opsText";
import { useCallback, useState } from "react";

import type { ReadJsonFn } from "../../hooks/useAdminTabLoader.types";
import { useOpsView, type AddressFilters } from "./obView";
import { RUN_OUTCOMES, runsQuery, type RunPage, type RunRow } from "./runsModel";
import { useObLoad, usePageInRange } from "./useObLoad";

const RUNS_VIEW = { windowHours: 24, workspaceId: "", source: "", outcome: "", query: "", page: 1 };

// `?outcome=` in the address (e.g. needs_clarification) preselects the filter.
const ADDRESS: AddressFilters<typeof RUNS_VIEW> = {
  names: ["outcome"],
  read: (search) => {
    const outcome = new URLSearchParams(search).get("outcome") ?? "";
    return (RUN_OUTCOMES as string[]).includes(outcome) ? { outcome } : null;
  },
};

// The runs page's filters, the loaded page (a search waits 250 ms) and the opened run.
export function useRunsPage(readJson: ReadJsonFn) {
  const { view, change, reset, filtered } = useOpsView("runs", RUNS_VIEW, ADDRESS);
  const t = useOpsText();
  const list = useObLoad<RunPage>(readJson, runsQuery(view), t("Runs could not be loaded.", "Die Läufe konnten nicht geladen werden."), view.query ? 250 : 0);
  const [openRun, setOpenRun] = useState<RunRow | null>(null);
  const setPage = useCallback((page: number) => change({ page }), [change]);
  const pages = usePageInRange(list, view.page, setPage);
  return { view, change, reset, filtered, list, pages, setPage, openRun, setOpenRun };
}

export type RunsPageState = ReturnType<typeof useRunsPage>;
