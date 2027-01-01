import { useState } from "react";
import type { SourceConnector, SyncRun } from "../../../../features/workspaceKnowledge/connectorTypes";
import type { InstanceScheduler } from "../../../../features/workspaceKnowledge/connectorFreshness";
import { isLocalSnapshot } from "../../../../features/workspaceKnowledge/gitRepositoryScope";
import { KnowledgeConnectorFreshness } from "../KnowledgeConnectorFreshness";
import { KnowledgeConnectorRun } from "../KnowledgeConnectorRun";
import { SidePanel } from "../../../../layout/SidePanel";
import { text, useLocale } from "../../../../i18n/index";
import { SourceOverview } from "./SourceOverview";
import { SourceSetupDetails } from "./SourceSetupDetails";
import { RestSourceStatus } from "../rest/RestSourceStatus";
import { REST_KIND } from "../../../../features/workspaceKnowledge/rest/restSourceForm";
import { sourcePageHref, syncAvailability } from "./sourceRowModel";
import { containerText } from "./sourceStateText";
import { originText } from "./sourceWords";
import { sourceName, sourceState } from "../../../../features/workspaceKnowledge/sources/sourceState";

export type SourceDetailTab = "overview" | "setup" | "runs" | "freshness";

// One source in the design system's side panel (Knowledge › Sources): Overview, Setup, Runs and Freshness hold the
// source's details. It opens on demand over the list and closes with ✕, Escape or a click beside it. Sync now and Edit
// sit in the footer; Remove stays in the row menu with its confirmation. mode="page" is the same content as a page
// ("Open as page").
export function SourceDetailPanel({
  connector, workspaceId, lastRun, running, busy, mayAuthor, schedulingOn, instance, onClose, onRun, onEdit, mode = "panel",
  onAccessModeChanged, isPlatformAdmin = false, gone = false,
}: {
  connector: SourceConnector; workspaceId: string; lastRun: SyncRun | null; running: boolean; busy: boolean; mayAuthor: boolean;
  schedulingOn: boolean; instance: InstanceScheduler; onClose: () => void; onRun: () => void; onEdit: () => void;
  mode?: "panel" | "page";
  // A Git repository read through a connection: its access mode or its own Git token was changed (the described
  // connector).
  onAccessModeChanged?: (connector: SourceConnector) => void;
  // Presentation only: a platform admin's held-back notice links to the source-permissions switch.
  isPlatformAdmin?: boolean;
  // The source's connector is not installed: its record stays readable, without Edit, Sync now or live status.
  gone?: boolean;
}) {
  const locale = useLocale();
  const [tab, setTab] = useState<SourceDetailTab>("overview");
  const name = sourceName(connector);
  const state = sourceState(connector, running, schedulingOn);
  const sync = syncAvailability(connector, { busy, running, gone });
  const snapshot = isLocalSnapshot(connector);
  const changeable = mayAuthor && sync !== "unsupported";
  const tabs: { key: SourceDetailTab; label: string }[] = [
    { key: "overview", label: text(locale, "Overview", "Übersicht") }, { key: "setup", label: text(locale, "Setup", "Einrichtung") },
    { key: "runs", label: text(locale, "Runs", "Läufe") }, { key: "freshness", label: text(locale, "Freshness", "Aktualität") },
  ];
  const footer = changeable ? (
    <>
      <button type="button" className="admin-panel__action-btn knowledge-source__action" disabled={busy} onClick={onEdit}>{text(locale, "Edit", "Bearbeiten")}</button>
      <button type="button" className="admin-panel__action-btn knowledge-source__action" disabled={sync !== "ready"} onClick={onRun}
        title={sync === "paused" ? text(locale, "Resume the source to sync it", "Zum Synchronisieren die Quelle fortsetzen") : undefined}
        data-testid="source-sync-now">
        {sync === "syncing" ? text(locale, "Syncing…", "Wird synchronisiert…") : text(locale, "Sync now", "Jetzt synchronisieren")}
      </button>
    </>
  ) : undefined;
  return (
    <SidePanel title={name} subtitle={[originText(locale, connector.kind), containerText(locale, connector)].filter(Boolean).join(" · ")}
      onClose={onClose} mode={mode} pageHref={sourcePageHref(workspaceId, connector.connector_key)} footer={footer}
      testId="source-panel"
      tabs={{ tabs, value: tab, onChange: (key) => setTab(key as SourceDetailTab), label: text(locale, `Details of ${name}`, `Details zu ${name}`), idPrefix: "source-detail" }}>
      {tab === "overview" ? (
        <SourceOverview connector={connector} workspaceId={workspaceId} state={state} schedulingOn={schedulingOn}
          editable={changeable} onAccessModeChanged={onAccessModeChanged} />
      ) : null}
      {tab === "overview" && connector.kind === REST_KIND && !gone ?<RestSourceStatus connector={connector} workspaceId={workspaceId} isPlatformAdmin={isPlatformAdmin} /> : null}
      {tab === "setup" ? <SourceSetupDetails connector={connector} name={name} /> : null}
      {tab === "runs" ? <KnowledgeConnectorRun connectorKey={name} run={lastRun} kind={connector.kind} snapshot={snapshot} /> : null}
      {tab === "freshness" ? <KnowledgeConnectorFreshness connector={connector} instance={instance} /> : null}
    </SidePanel>
  );
}
