import { identityPack, identityName } from "../providers/workSources";
// The open tasks (the app must show which tasks are open
// and where they are kept on the platform): every unfinished Work item of the person's Workspaces, by state, mine or
// all, searchable. Tapping one opens it as a case (ticket, run, steering).

import { useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { loadCaseRuns, loadTasks } from "./mobileApi";
import { type MobileError } from "./mobileSession";
import { nextOffset, readCases, readTaskCounts, stateLabel, type Case, type TaskCounts } from "./mobileTasksModel";
import { EpicCards } from "./EpicCards";
import { Icon } from "./icons";
import { TabHeader } from "./PageHeader";
import { keepTaskView, keptTaskView } from "./pageViewMemory";
import { useRefreshEvent } from "./pullToRefresh";
import { TaskRow } from "./TaskRow";

// Tickets count as yours through your linked accounts (never by name); without one, "Mine" stays empty.
export function LinkHint() {
  return (
    <span className="m-link-hint">
      {" "}
      {identityPack ? `Tickets assigned to you in ${identityName} show here once your ${identityName} account is linked (in the web: Profile, Linked accounts).`
        : "Link your account under Profile, Linked accounts."}
    </span>
  );
}

type TaskFilter = { workspace: string; mine: boolean; state: string; search: string };

/** The rows and counts of one filter, page by page; an answer to an older filter is dropped. */
function useTaskRows({ workspace, mine, state, search }: TaskFilter) {
  const [items, setItems] = useState<Case[]>([]);
  const [counts, setCounts] = useState<TaskCounts>({ total: 0, states: [] });
  const [more, setMore] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<"forbidden" | "unavailable" | "">("");
  const runs = useRef<unknown>(null);
  const asked = useRef(0);

  const clear = useCallback(() => {
    setItems([]);
    setCounts({ total: 0, states: [] });
    setMore(null);
  }, []);

  const load = useCallback(
    async (offset = 0) => {
      const ticket = ++asked.current;
      setLoading(true);
      try {
        if (offset === 0 || runs.current === null) {
          const nextRuns = await loadCaseRuns(workspace).catch(() => null);
          if (ticket !== asked.current) return;
          runs.current = nextRuns;
        }
        const page = await loadTasks({ mine, state, q: search, offset, project: workspace });
        if (ticket !== asked.current) return; // a newer filter answered first
        const rows = readCases(page, runs.current, { keepOrder: true });
        setItems((current) => (offset === 0 ? rows : [...current, ...rows]));
        setCounts(readTaskCounts(page));
        setMore(nextOffset(page));
        setError("");
      } catch (reason) {
        if (ticket !== asked.current) return;
        const refused = (reason as MobileError).status === 403;
        if (refused) clear();
        setError(refused ? "forbidden" : "unavailable");
      } finally {
        if (ticket === asked.current) setLoading(false);
      }
    },
    [mine, state, search, workspace, clear],
  );

  useEffect(() => {
    clear();
    void load(0);
  }, [load, clear]);
  const startOver = useCallback(() => {
    ++asked.current;
    runs.current = null;
    setError("");
    clear();
  }, [clear]);
  return { items, counts, more, loading, error, load, startOver };
}

function useTasks(workspace: string, initialMine: boolean) {
  const [kept] = useState(() => keptTaskView(workspace));
  const [mine, setMine] = useState(kept?.mine ?? initialMine);
  const [state, setState] = useState(kept?.state ?? "");
  const [query, setQuery] = useState(kept?.query ?? "");
  const [search, setSearch] = useState(query);
  const { startOver, ...rows } = useTaskRows({ workspace, mine, state, search });
  const { load } = rows;

  useEffect(() => {
    const timer = window.setTimeout(() => setSearch(query), 350);
    return () => window.clearTimeout(timer);
  }, [query]);
  useRefreshEvent(useCallback(() => load(0), [load]));
  useEffect(() => keepTaskView({ workspace, mine, state, query }), [workspace, mine, state, query]);
  // Another Workspace has other items and states: the rows, the counts and the state filter start over.
  const shownWorkspace = useRef(workspace);
  useLayoutEffect(() => {
    if (shownWorkspace.current === workspace) return;
    shownWorkspace.current = workspace;
    startOver();
    setState("");
  }, [workspace, startOver]);
  return { mine, setMine, state, setState, query, setQuery, search, ...rows };
}

function TaskFilters({ tasks }: { tasks: ReturnType<typeof useTasks> }) {
  const { mine, setMine, state, setState, query, setQuery, counts } = tasks;
  return (
    <div className="m-task-filters">
      <div className="m-segment" role="group" aria-label="Whose Work items">
        <button type="button" aria-pressed={!mine} onClick={() => setMine(false)}>
          All
        </button>
        <button type="button" aria-pressed={mine} onClick={() => setMine(true)}>
          Assigned to me
        </button>
      </div>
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
      <div className="m-chips" role="group" aria-label="State">
        <button type="button" className="m-chip" aria-pressed={!state} onClick={() => setState("")}>
          All <span className="m-chip-count">{counts.total}</span>
        </button>
        {counts.states.map((item) => (
          <button
            key={item.state}
            type="button"
            className="m-chip"
            aria-pressed={state === item.state}
            onClick={() => setState(state === item.state ? "" : item.state)}
          >
            {item.label} <span className="m-chip-count">{item.count}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

export function TasksPage({
  workspaces,
  workspace,
  switcher,
  initialMine = false,
  onOpen,
}: {
  initialMine?: boolean;
  workspaces: Record<string, string>;
  // The phone's Workspace choice; "" for all of the person's Workspaces.
  workspace: string;
  switcher: ReactNode;
  onOpen: (item: Case) => void;
}) {
  const tasks = useTasks(workspace, initialMine);
  const { mine, state, search, items, counts, more, loading, error, load } = tasks;

  const shown = state ? (counts.states.find((item) => item.state === state)?.count ?? items.length) : counts.total;

  return (
    <>
      <TabHeader
        title="Work items"
        switcher={switcher}
        subtitle={(error || loading) && !items.length ? undefined : `${shown} open${mine ? " · assigned to you" : ""}`}
      />
      <main className="m-body">
        <TaskFilters tasks={tasks} />
        {error && (
          <p className="m-banner m-banner-problem" role="alert">
            {error === "forbidden" ? "Your role does not show Work items." : "The tasks could not be loaded."}
            {!loading && !items.length && error === "unavailable" &&
              <button className="m-more" type="button" onClick={() => void load(0)}>Retry</button>}
          </p>
        )}
        {!error && !loading && items.length === 0 && (
          <p className="m-empty">
            {mine ? "Nothing open is assigned to you" : "Nothing open"}
            {state ? ` in ${stateLabel(state)}` : ""}
            {search ? ` for “${search}”` : ""}.
            {mine && !state && !search && <LinkHint />}
          </p>
        )}
        <EpicCards items={items} onOpen={onOpen} />
        <ul className="m-rows m-group">
          {items.map((item) => (
            <TaskRow key={item.id} item={item} workspace={workspaces[item.projectId] ?? ""} onOpen={onOpen} />
          ))}
        </ul>
        {loading && <p className="m-empty">Loading…</p>}
        {!loading && more !== null && (
          <button type="button" className="m-more" onClick={() => void load(more)}>
            Show more
          </button>
        )}
      </main>
    </>
  );
}
