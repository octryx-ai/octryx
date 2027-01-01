// Start a run from the Runs tab: choose the open Work item, then the workflow and where it runs (RunStart, the same
// form as on a Work item). The platform checks the Workspace scope first and refuses a device that is not the person's.

import { useEffect, useState } from "react";
import { BottomSheet } from "./BottomSheet";
import { Icon } from "./icons";
import { loadTasks } from "./mobileApi";
import { readCases, stateLabel, type Case } from "./mobileTasksModel";
import { RunStart } from "./RunStart";

/** The Workspace's open Work items that match the search, read again a moment after typing stops. */
function useWorkItemSearch(workspace: string) {
  const [items, setItems] = useState<Case[] | null>(null);
  const [query, setQuery] = useState("");
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const reload = () => {
    setFailed(false);
    setItems(null);
    setAttempt((current) => current + 1);
  };
  useEffect(() => {
    let alive = true;
    const timer = window.setTimeout(() => {
      loadTasks({ q: query, limit: 30, project: workspace }).then(
        (raw) => {
          if (!alive) return;
          setItems(readCases(raw, null, { keepOrder: true }));
          setFailed(false);
        },
        () => {
          if (!alive) return;
          setItems([]);
          setFailed(true);
        },
      );
    }, query ? 300 : 0);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [query, workspace, attempt]);
  return { items, query, setQuery, failed, reload };
}

function WorkItemRow({ item, workspace, onChoose }: { item: Case; workspace: string | undefined; onChoose: () => void }) {
  return (
    <li>
      <button type="button" className="m-row m-row-plain" onClick={onChoose}>
        <span className="m-row-text">
          <b>
            {item.key} · {item.title}
          </b>
          <span>{[stateLabel(item.state), workspace].filter(Boolean).join(" · ")}</span>
        </span>
        <Icon name="chevronRight" size={18} className="m-row-chevron" />
      </button>
    </li>
  );
}

function WorkItemPicker({ search, workspaces, onChoose }: {
  search: ReturnType<typeof useWorkItemSearch>;
  workspaces: Record<string, string>;
  onChoose: (item: Case) => void;
}) {
  const { items, query, setQuery, failed, reload } = search;
  return (
    <>
      <p className="m-sheet-hint">A run works on one Work item. Choose it first.</p>
      <label className="m-search">
        <Icon name="search" size={18} />
        <input
          type="search"
          aria-label="Search Work items"
          placeholder="Search key or title"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      </label>
      {items === null && <p className="m-empty">Loading…</p>}
      {failed && (
        <div className="m-empty">
          <p className="m-error" role="alert">The Work items could not be loaded.</p>
          <button type="button" className="m-secondary" onClick={reload}>Reload</button>
        </div>
      )}
      {items?.length === 0 && !failed && <p className="m-empty">No open Work item{query ? ` for “${query}”` : ""}.</p>}
      <ul className="m-rows m-group">
        {(items ?? []).map((item) => (
          <WorkItemRow key={item.id} item={item} workspace={workspaces[item.projectId]} onChoose={() => onChoose(item)} />
        ))}
      </ul>
    </>
  );
}

export function StartRunSheet({
  workspace,
  workspaces,
  onClose,
  onStarted,
}: {
  workspace: string;
  workspaces: Record<string, string>;
  onClose: () => void;
  onStarted: (runId: string, title: string) => void;
}) {
  // Kept here, so "Another Work item" returns to the same search.
  const search = useWorkItemSearch(workspace);
  const [chosen, setChosen] = useState<Case | null>(null);
  return (
    <BottomSheet title={chosen ? `Start a run · ${chosen.key}` : "Start a run"} onClose={onClose}>
      {chosen ? (
        <>
          <button type="button" className="m-text-button m-back-link" onClick={() => setChosen(null)}>
            <Icon name="back" size={18} />
            Another Work item
          </button>
          <p className="m-sheet-hint">{chosen.title}</p>
          <RunStart item={chosen} issueType="" onStarted={(runId) => onStarted(runId, `${chosen.key} · ${chosen.title}`)} />
        </>
      ) : (
        <WorkItemPicker search={search} workspaces={workspaces} onChoose={setChosen} />
      )}
    </BottomSheet>
  );
}
