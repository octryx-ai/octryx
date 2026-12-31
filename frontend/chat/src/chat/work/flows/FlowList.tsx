// The list part of Work › Flows: all, active or paused flows with the next run first, or why there is none to show.
import { useRef, useState, type ReactNode } from "react";

import { filterFlows, orderFlows, type FlowFilter } from "./flowListModel";
import { useFlowText } from "./flowText";
import type { Flow } from "./workFlowsModel";

type FlowListProps = { flows: Flow[] | null; problem: string; onReload: () => void; children: (flow: Flow) => ReactNode };

export function FlowList({ flows, problem, onReload, children }: FlowListProps) {
  const { t } = useFlowText();
  const [filter, setFilter] = useState<FlowFilter>("all");
  const select = useRef<HTMLSelectElement>(null);
  const shown = orderFlows(filterFlows(flows ?? [], filter));
  return (
    <>
      {problem ? <FlowLoadProblem text={problem} onReload={onReload} /> : null}
      {flows === null && !problem ? <p className="work-flows__hint" role="status">{t("Loading the flows…", "Flows werden geladen…")}</p> : null}
      {flows?.length === 0 && !problem ? <p className="work-flows__hint">{t("No flow yet in this Workspace.", "In diesem Workspace gibt es noch keinen Flow.")}</p> : null}
      {flows?.length ? (
        <div className="work-flows__filter">
          <select ref={select} className="admin-users__toolbar-select" aria-label={t("Show flows", "Flows anzeigen")} value={filter}
            onChange={(event) => setFilter(event.target.value as FlowFilter)}>
            <option value="all">{t("All flows", "Alle Flows")}</option>
            <option value="active">{t("Active only", "Nur aktive")}</option>
            <option value="paused">{t("Paused only", "Nur pausierte")}</option>
          </select>
          <span role="status">{t(`${shown.length} of ${flows.length} flows`, `${shown.length} von ${flows.length} Flows`)}</span>
        </div>
      ) : null}
      {flows?.length && !shown.length ? (
        <p className="work-flows__hint">
          {filter === "paused" ? t("No paused flow.", "Kein pausierter Flow.") : t("No active flow.", "Kein aktiver Flow.")}{" "}
          <button type="button" className="work-area__button" onClick={() => { select.current?.focus(); setFilter("all"); }}>{t("Show all flows", "Alle Flows anzeigen")}</button>
        </p>
      ) : null}
      {shown.map((flow) => children(flow))}
    </>
  );
}

export function FlowLoadProblem({ text, onReload }: { text: string; onReload: () => void }) {
  const { t } = useFlowText();
  return (
    <div className="work-flows__load-problem" role="alert">
      <span>{text}</span>
      <button type="button" className="work-area__button" onClick={onReload}>{t("Reload", "Neu laden")}</button>
    </div>
  );
}
