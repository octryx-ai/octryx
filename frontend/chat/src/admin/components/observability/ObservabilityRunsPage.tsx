import { useOpsText } from "./opsText";
import type { ReadJsonFn } from "../../hooks/useAdminTabLoader.types";
import { LoadProblem, ListTotal } from "./obList";
import { Pager } from "./obPager";
import { RunDrawer } from "./RunDrawer";
import { WorkflowRunsSection } from "./WorkflowRunsSection";
import { RunsTable, RunsToolbar } from "./ObservabilityRunsParts";
import type { ProjectOption } from "./obUi";
import { windowLabel } from "./runsModel";
import { useRunsPage } from "./useRunsPage";
import "./observability.css";

type Props = { projects: ProjectOption[]; readJson: ReadJsonFn };

// Observability → Runs: every run of every source in a bounded window, paged on the server.
export function ObservabilityRunsPage({ projects, readJson }: Props) {
  const t = useOpsText();
  const state = useRunsPage(readJson);
  const { view, list, pages, setPage, openRun, setOpenRun } = state;
  const { data, error, loading, reload } = list;

  return (
    <div className="ob-page" data-testid="observability-runs">
      <WorkflowRunsSection readJson={readJson} />
      <RunsToolbar state={state} projects={projects} />
      {error ? <LoadProblem text={error} busy={loading} onRetry={() => void reload()} /> : null}
      <RunsTable state={state} onOpen={setOpenRun} />
      <div className="ob-between">
        <ListTotal list={list} text={data ? `${data.total} ${t("of", "von")} ${data.total_in_window} ${t("runs in", "Läufe in")} ${windowLabel(data.window_hours)}` : ""} />
        <Pager page={view.page} pages={pages} onPage={setPage} />
      </div>
      {openRun ? (
        <RunDrawer
          runKey={openRun.run_key}
          row={openRun}
          readJson={readJson}
          onClose={() => setOpenRun(null)}
        />
      ) : null}
    </div>
  );
}
