import { OpsRefresh } from "../observability/OpsRefresh";
import { useOpsText } from "../observability/opsText";
import { useEffect, useState, type ReactNode } from "react";

import { DataTable, type DataTableColumn } from "../../../layout/DataTable";
import { EmptyLine } from "../../../layout/EmptyLine";
import { SegmentedTabs } from "../../../layout/SegmentedTabs";
import { useActiveWorkspace } from "../../../features/workspace/useActiveWorkspace";
import { ChooseWorkspaceLine } from "../../../features/workspace/ChooseWorkspaceLine";
import { useConfirmAction } from "../../../features/confirm/useConfirmAction";
import { EmergencyStopPanel, HeldStarts, StopHistory } from "./EmergencyStop";
import { stopButtonLabel } from "../../../features/operations/operationsEmergencyStop";
import { type ActionContext } from "../../../features/operations/operationsActions";
import { type OperationsLive, type OpsRun } from "../../../features/operations/operationsTypes";
import { CountBar, type Row } from "./OperationsLiveCells";
import { DevicesTable, SeatsTable } from "./OperationsLiveTables";
import { liveColumns } from "./operationsLiveColumns";
import { liveRowMenu } from "./operationsLiveMenu";
import { updatedText, useOperationsLive } from "../../../features/operations/useOperationsLive";
import { useOpsView } from "../observability/obView";
import "./operations.css";

// Operations › Live: every active run with its state, where it works, its
// last sign of life and its cost; a team run opens into its items. Devices and seats below. Platform admins can widen
// it to all Workspaces; everyone else sees the active Workspace (the server falls back to the Workspace route).

type WorkspaceRef = { id: string; name: string; is_default?: boolean };
type Scope = "workspace" | "all";

export function OperationsLivePage({ projects, isAdmin = false, currentUserId = "" }: {
  projects: WorkspaceRef[]; isAdmin?: boolean; currentUserId?: string;
}) {
  const t = useOpsText();
  const [activeId] = useActiveWorkspace(projects);
  // Starts on the active Workspace: the platform view (and its platform-wide stop) must be chosen on purpose.
  const [scope, setScope] = useState<Scope>("workspace");
  const active = projects.find((project) => project.id === activeId) ?? null;
  const all = isAdmin && (scope === "all" || !active);
  const workspaceId = all ? "" : active?.id ?? "";

  if (!all && !workspaceId) {
    return (
      <section className="ops-page" data-testid="operations-live">
        <ChooseWorkspaceLine projects={projects} purpose={t("to see what runs in it", "um die laufenden Vorgänge zu sehen")} />
      </section>
    );
  }
  return (
    <LiveView key={workspaceId || "all"} workspaceId={workspaceId} workspaceName={all ? "" : active?.name ?? ""}
      isAdmin={isAdmin} me={currentUserId} onShowPlatform={() => setScope("all")}
      scopeTabs={isAdmin ? (
        <SegmentedTabs label="Workspaces" size="small" idPrefix="ops-scope" testId="ops-scope"
          value={all ? "all" : "workspace"} onChange={(key) => setScope(key as Scope)}
          tabs={[...(active ? [{ key: "workspace", label: active.name }] : []), { key: "all", label: t("All workspaces", "Alle Workspaces") }]} />
      ) : null} />
  );
}

// The scope tabs, when the data arrived, Refresh and (where allowed) the emergency stop.
function LiveToolbar({ scopeTabs, loadedAt, now, stopLabel, onRefresh, onStop }: {
  scopeTabs: ReactNode;
  loadedAt: number | null;
  now: number;
  stopLabel: string | null;
  onRefresh: () => void;
  onStop: () => void;
}) {
  const t = useOpsText();
  const seconds = loadedAt === null ? null : Math.max(0, Math.round((now - loadedAt) / 1000));
  const age = seconds === null ? "" : seconds < 2 ? "Gerade aktualisiert" : seconds < 60 ? `Vor ${seconds} s aktualisiert` : `Vor ${Math.floor(seconds / 60)} min aktualisiert`;
  return (
    <div className="ops-toolbar">
      {scopeTabs ?? <span />}
      <div className="ops-toolbar__end">
        <span className="ops-updated" data-testid="ops-updated">{t(updatedText(loadedAt, now), age)}</span>
        <OpsRefresh onRefresh={onRefresh} />
        {stopLabel ? (
          <button type="button" className="ds-btn ds-btn--danger" data-testid="ops-stop" onClick={onStop}>{stopLabel}</button>
        ) : null}
      </div>
    </div>
  );
}

const LIVE_VIEW = { show: "all" };
const needsAttention = (run: OpsRun) => run.state !== "working" || run.problems.length > 0;
const startsOpen = (run: OpsRun) =>
  run.state === "looping" || run.state === "problem" || run.items.some((item) => item.problems.length > 0);

// Which runs the reader opened or closed. A run that opened itself stays open when a refresh changes its state.
function useOpenRuns(live: OperationsLive | null) {
  const [toggled, setToggled] = useState<Record<string, boolean>>({});
  useEffect(() => {
    setToggled((current) => {
      const opened = (live?.runs ?? []).filter((run) => current[run.id] === undefined && startsOpen(run));
      return opened.length ? { ...current, ...Object.fromEntries(opened.map((run) => [run.id, true])) } : current;
    });
  }, [live]);
  const expanded = (run: OpsRun) => toggled[run.id] ?? startsOpen(run);
  const toggle = (run: OpsRun) => setToggled((current) => ({ ...current, [run.id]: !expanded(run) }));
  return { expanded, toggle };
}

// Counts the runs listed below, so a tab's number is always the number of rows it shows.
function RunFilter({ runs, show, onShow }: { runs: OpsRun[]; show: string; onShow: (show: string) => void }) {
  const t = useOpsText();
  return (
    <SegmentedTabs label={t("Runs shown", "Angezeigte Läufe")} size="small" idPrefix="ops-show" value={show} onChange={onShow}
      tabs={[{ key: "all", label: t("All runs", "Alle Läufe"), count: runs.length },
        { key: "attention", label: t("Needs attention", "Handlungsbedarf"), count: runs.filter(needsAttention).length }]} />
  );
}

// Every shown run, followed by its items while it is expanded.
function liveRows(runs: OpsRun[], expanded: (run: OpsRun) => boolean): Row[] {
  return runs.flatMap((run) => [
    { kind: "run" as const, run },
    ...(run.items.length && expanded(run) ? run.items.map((item) => ({ kind: "item" as const, run, item })) : []),
  ]);
}

function LiveLoadError({ scopeTabs, error, onRetry }: { scopeTabs: ReactNode; error: string; onRetry: () => void }) {
  const t = useOpsText();
  return (
    <section className="ops-page" data-testid="operations-live">
      {scopeTabs ? <div className="ops-toolbar">{scopeTabs}</div> : null}
      <EmptyLine text={error} action={{ label: t("Try again", "Erneut versuchen"), onClick: onRetry }} testId="ops-error" />
    </section>
  );
}

function LiveRunsTable({ loading, rows, columns, menu, onShowAll }: {
  loading: boolean;
  rows: Row[];
  columns: DataTableColumn<Row>[];
  menu: (row: Row) => ReactNode;
  // Set while the filter hides runs that are fine.
  onShowAll?: () => void;
}) {
  const t = useOpsText();
  return (
    <DataTable<Row>
      label={t("Active runs", "Aktive Läufe")}
      testId="ops-runs"
      loading={loading}
      loadingLabel={t("the live view", "Live-Ansicht")}
      rows={rows}
      rowKey={(row) => (row.kind === "run" ? row.run.id : `${row.run.id}/${row.item.id}`)}
      empty={onShowAll
        ? { text: t("No run needs attention.", "Kein Lauf benötigt Aufmerksamkeit."), action: { label: t("Show all runs", "Alle Läufe anzeigen"), onClick: onShowAll }, testId: "ops-runs-empty" }
        : { text: t("No run is active right now.", "Derzeit sind keine Läufe aktiv."), testId: "ops-runs-empty" }}
      columns={columns}
      rowMenu={menu}
    />
  );
}

function LiveDevicesAndSeats({ live, elapsed }: { live: OperationsLive; elapsed: number }) {
  const t = useOpsText();
  return (
    <div className="ops-split">
      <div className="ops-split__part">
        <h2 className="ds-section-title ops-section">{t("Devices", "Geräte")}</h2>
        <DevicesTable devices={live.devices} live={live} elapsed={elapsed} />
      </div>
      <div className="ops-split__part">
        <h2 className="ds-section-title ops-section">{t("Seats", "Lizenzen")}</h2>
        <SeatsTable seats={live.seats} />
      </div>
    </div>
  );
}

function LiveView({ workspaceId, workspaceName, isAdmin, me, scopeTabs, onShowPlatform }: {
  workspaceId: string; workspaceName: string; isAdmin: boolean; me: string; scopeTabs: ReactNode; onShowPlatform: () => void;
}) {
  const t = useOpsText();
  const { live, error, loadedAt, now, viaWorkspace, reload } = useOperationsLive(workspaceId);
  const [stopping, setStopping] = useState(false);
  const [stops, setStops] = useState(0);
  // Emergency stop (§5): only for whoever reads this scope through the admin route; the platform for platform admins.
  const allowedStop = live ? stopButtonLabel({ all: !workspaceId, workspaceName, isPlatformAdmin: isAdmin, viaAdminRoute: !viaWorkspace }) : null;
  const stopLabel = allowedStop && t(allowedStop, workspaceId ? `Alles in ${workspaceName} stoppen` : "Alles auf der Plattform stoppen");
  const confirm = useConfirmAction();
  const [notice, setNotice] = useState("");
  const { view, change } = useOpsView("live", LIVE_VIEW);
  const { expanded, toggle } = useOpenRuns(live);
  const elapsed = loadedAt === null ? 0 : (now - loadedAt) / 1000;
  const ctx: ActionContext = { isAdmin, me: live?.viewerId || me, devices: live?.devices ?? [] };

  const runs = live?.runs ?? [];
  const onlyAttention = view.show === "attention";
  const rows = liveRows(onlyAttention ? runs.filter(needsAttention) : runs, expanded);
  const menu = liveRowMenu({ ctx, confirm, reload, setNotice });

  if (error && !live) {
    return <LiveLoadError scopeTabs={scopeTabs} error={error} onRetry={() => void reload()} />;
  }

  const columns = liveColumns({ live, elapsed, expanded, onToggle: toggle });

  return (
    <section className="ops-page" data-testid="operations-live">
      <LiveToolbar scopeTabs={scopeTabs} loadedAt={loadedAt} now={now} stopLabel={stopLabel} onRefresh={() => void reload()}
        onStop={() => setStopping(true)} />
      {error ? <p className="ops-notice ops-notice--problem" role="alert">{error}</p> : null}
      {notice ? <p className="ops-notice" role="status" data-testid="ops-notice">{notice}</p> : null}
      {confirm.notice}
      {stopLabel ? (
        <HeldStarts workspaceId={workspaceId} workspaceName={workspaceId ? workspaceName : ""} reloadKey={stops}
          isPlatformAdmin={isAdmin} onShowPlatform={onShowPlatform}
          onResumed={(result) => { setNotice(result); setStops((n) => n + 1); void reload(); }} />
      ) : null}
      {live ? <CountBar live={live} /> : null}
      <div className="ops-toolbar">
        <h2 className="ds-section-title ops-section">{t("Runs", "Läufe")}</h2>
        {runs.length ? <RunFilter runs={runs} show={view.show} onShow={(show) => change({ show })} /> : null}
      </div>
      <LiveRunsTable loading={live === null} rows={rows} columns={columns} menu={menu}
        onShowAll={onlyAttention && runs.length ? () => change({ show: "all" }) : undefined} />
      {live ? <LiveDevicesAndSeats live={live} elapsed={elapsed} /> : null}
      {stopLabel ? <StopHistory workspaceId={workspaceId} reloadKey={stops} /> : null}
      {stopping && stopLabel ? (
        <EmergencyStopPanel label={stopLabel} workspaceId={workspaceId} onClose={() => setStopping(false)}
          onStopped={(result) => { setStopping(false); setNotice(result); setStops((n) => n + 1); void reload(); }} />
      ) : null}
      {confirm.dialog}
    </section>
  );
}
