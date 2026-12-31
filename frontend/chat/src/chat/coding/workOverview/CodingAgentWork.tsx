import { useRef, type ReactNode } from "react";

import { useLocale } from "../../../i18n/index";
import { replaceCodingWorkItemUrl } from "../codingAreaBrowser";
import { CodingMissingSessionNotice } from "../CodingQueueEmptyState";
import type { CodingAreaState, useCodingAreaSessions } from "../useCodingAreaSessions";
import { WorkOverview, WorkViewSwitch } from "./WorkOverview";
import { overviewWord } from "./workOverviewWords";

type AgentWorkProps = {
  state: CodingAreaState;
  lists: ReturnType<typeof useCodingAreaSessions>;
  // The session list with its detail, shown as the second view.
  children: ReactNode;
};

/** The two views of the Coding page's one session list; selection, detail and filters stay in the page's state. */
export function CodingAgentWork({ state, lists, children }: AgentWorkProps) {
  const locale = useLocale();
  const region = useRef<HTMLDivElement>(null);
  const { selectedId, sessionView, setSessionView } = state;

  function select(id: string) {
    if (id !== selectedId) {
      state.setSelectedId(id);
      state.setActiveTab("overview");
    }
    replaceCodingWorkItemUrl(id);
  }

  function load(id: string) {
    if (id === selectedId) state.setDetailReload((count) => count + 1);
    select(id);
  }

  function open(id: string) {
    select(id);
    setSessionView("list");
    // The pressed button leaves the page with the overview, so the keyboard position moves to what stays.
    region.current?.focus();
  }

  return (
    <div className="coding-agent-work" ref={region} role="group" tabIndex={-1} aria-label={overviewWord(locale, "region")}>
      <WorkViewSwitch view={sessionView} onChange={setSessionView} />
      {sessionView === "list" ? children : (
        <>
          <WorkOverview sessions={lists.filteredSessions} selectedId={selectedId} detail={lists.shownDetail}
            detailLoading={state.detailLoading} needsMeOnly={state.needsMeOnly} onNeedsMeOnly={state.setNeedsMeOnly}
            onLoad={load} onOpen={open} />
          {!lists.selectedSession && lists.selectedWorkItem ? (
            <CodingMissingSessionNotice workItem={lists.selectedWorkItem} onStart={() => state.setStartDialogOpen(true)} />
          ) : null}
        </>
      )}
    </div>
  );
}
