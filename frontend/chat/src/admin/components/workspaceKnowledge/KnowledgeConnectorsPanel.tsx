import { useInstalledConnectors } from "../../../features/connectors/installedConnectors";
import { ConnectorAccessOverview } from "../../../features/workspaceKnowledge/access/ConnectorAccessOverview";
import { isKnownAbsent } from "../../config/installedProviders";
import { syncAvailability } from "./sources/sourceRowModel";
import { reasonWords } from "./sources/sourceRunText";
import { useRef, useState } from "react";
import { accessModeOf } from "../../../features/workspaceKnowledge/connectorConfig";
import { notGrantedView } from "../../../features/workspaceKnowledge/connectorReasons";
import type { SourceConnector } from "../../../features/workspaceKnowledge/connectorTypes";
import { CONNECTOR_FORM_ID, KnowledgeConnectorForm } from "./KnowledgeConnectorForm";
import { providerKnowledgeUis } from "../../providers/installedKnowledgeUi";
import { KnowledgeSourceList } from "./sources/KnowledgeSourceList";
import { sourceName } from "../../../features/workspaceKnowledge/sources/sourceState";
import { SourceDetailPanel } from "./sources/SourceDetailPanel";
import { SourcesNotice, type SourcesNoticeState } from "./sources/SourcesNotice";
import { accessModeLabel } from "./sources/sourceWords";
import { instanceSchedulerState } from "../../../features/workspaceKnowledge/connectorFreshness";
import { KnowledgeEnablementNotice } from "./KnowledgeEnablementNotice";
import { KnowledgeFirstSource } from "./KnowledgeFirstSource";
import { UnlinkedRepositoriesNotice } from "./UnlinkedRepositoriesNotice";
import { LoadingState } from "../../../layout/LoadingState";
import { SidePanel } from "../../../layout/SidePanel";
import { AdminHeaderActions } from "../../../features/navigation/AdminHeaderSlot";
import { text, useLocale } from "../../../i18n/index";
import type { Locale } from "../../../i18n/index";
import { SourceAclSection } from "./sourceAcl/SourceAclSection";
import { knowledgeSourcesAccess } from "./sourceAcl/knowledgeSourcesAccess";
import { knowledgeConnectorActions, type KnowledgeConnectorActions, type SourcesUi } from "./knowledgeConnectorActions";
import { useKnowledgeConnectorsState, type KnowledgeConnectorsState } from "./useKnowledgeConnectorsState";

type View = {
  s: KnowledgeConnectorsState; a: KnowledgeConnectorActions; ui: SourcesUi; notice: SourcesNoticeState | null;
  workspaceId: string; isPlatformAdmin: boolean;
  // Whether a source's connector is known not to be installed: its record stays, only Remove is left.
  isGone: (connector: SourceConnector) => boolean;
};

// What the detail changed on its source: its own Git token, or its access mode.
function changedWords(locale: Locale, before: SourceConnector, described: SourceConnector): string {
  const name = sourceName(before);
  const configured = Boolean(described.git_token?.configured);
  if ((described.git_token?.set_at ?? null) !== (before.git_token?.set_at ?? null) || configured !== Boolean(before.git_token?.configured)) {
    return text(locale, `Git token of ${name}: ${configured ? "configured" : "removed"}.`, `Git-Token von ${name}: ${configured ? "konfiguriert" : "entfernt"}.`);
  }
  const mode = accessModeOf(described);
  const access = mode ? accessModeLabel(locale, mode) : text(locale, "changed", "geändert");
  return text(locale, `Access of ${name}: ${access}.`, `Zugriff von ${name}: ${access}.`);
}

// The opened source, over the list or as a page.
function sourceDetail({ s, a, ui, workspaceId, isPlatformAdmin, isGone }: View, selected: SourceConnector) {
  const instance = instanceSchedulerState(s.listing);
  // The listing's run stands in until the full one (with its items) is loaded.
  return (
    <SourceDetailPanel key={selected.connector_key} connector={selected} workspaceId={workspaceId} lastRun={s.lastRun ?? selected.last_run} running={s.runningKey === selected.connector_key}
      busy={s.busy} mayAuthor={s.mayAuthor} schedulingOn={instance !== "off"} instance={instanceSchedulerState(s.listing, selected)}
      mode={s.pageView ? "page" : "panel"} isPlatformAdmin={isPlatformAdmin} onClose={a.closeDetail} onRun={() => a.runNow(selected)}
      onAccessModeChanged={(described) => {
        ui.say({ words: (locale) => changedWords(locale, selected, described) });
        void s.refresh().catch(() => undefined);
      }}
      onEdit={() => a.edit(selected)} gone={isGone(selected)} />
  );
}

// The add or edit form of a source, in a side panel.
function sourceFormPanel({ s, a, ui: { locale }, workspaceId, isPlatformAdmin }: View, connectors: SourceConnector[]) {
  const { editing, busy } = s;
  const add = text(locale, "Add source", "Quelle hinzufügen");
  return (
    <SidePanel title={editing ? text(locale, `Edit ${sourceName(editing)}`, `${sourceName(editing)} bearbeiten`) : add} onClose={a.closeForm} testId="source-form-panel"
      // The actions at the bottom right like Add connection, primary last.
      footer={s.formOwnActions ? undefined : <>
        <button type="button" className="admin-panel__action-btn knowledge-source__action" disabled={busy} onClick={a.closeForm}>{text(locale, "Cancel", "Abbrechen")}</button>
        <button type="submit" form={CONNECTOR_FORM_ID} className="admin-panel__action-btn admin-panel__action-btn--primary knowledge-source__action"
          disabled={busy} data-testid="source-form-submit">{editing ? text(locale, "Save", "Speichern") : add}</button>
      </>}>
      {!editing && !connectors.length ? <KnowledgeFirstSource /> : null}
      <KnowledgeConnectorForm key={editing ? `${editing.connector_key}:${JSON.stringify(editing.scope.releases ?? null)}` : "new"}
        editing={editing} busy={busy} instance={instanceSchedulerState(s.listing, editing)}
        onSave={a.save} onCancel={a.closeForm} scopeRefusal={s.scopeRefusal}
        workspaceId={workspaceId} onConnectionSaved={() => void s.refresh().catch(() => undefined)}
        onOwnActions={s.setFormOwnActions} isPlatformAdmin={isPlatformAdmin} saveRefusal={s.saveRefusal} />
    </SidePanel>
  );
}

// The confirmation in progress, what the last action did, and a failed load.
function sourceMessages({ s, ui, notice }: View) {
  return (
    <>
      {s.confirmAction.notice}
      {s.confirmAction.dialog}
      {notice ? <SourcesNotice notice={notice} onDismiss={() => ui.say(null)} /> : null}
      {s.message ? <div className="admin-panel__hint" role="status">{s.message}</div> : null}
    </>
  );
}

// The notices above the list: header action, confirm, enablement, message and unlinked repositories.
function sourcesHead(view: View, connectors: SourceConnector[]) {
  const { s, a, ui: { locale }, workspaceId, isGone } = view;
  const notGrantedLink = notGrantedView(s.saveRefusal)?.href ?? null;
  return (
    <>
      {s.mayAuthor ? (
        <AdminHeaderActions>
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary knowledge-source__action" onClick={a.openAdd}
            data-testid="sources-add">{text(locale, "Add source", "Quelle hinzufügen")}</button>
        </AdminHeaderActions>
      ) : null}
      <KnowledgeEnablementNotice workspaceId={workspaceId} listing={s.listing} hasConnectors={connectors.length > 0}
        mayAuthor={s.mayAuthor} onEnabled={() => void s.refresh().catch(() => undefined)} />
      {/* No page-wide "automatic sync is off" line: it is said at the source (its Freshness tab, and the reason
          of a source that is out of date because of it) and on Problems. */}
      {sourceMessages(view)}
      {notGrantedLink ? (
        <a className="ds-link-button" href={notGrantedLink} data-testid="source-connection-release-link">
          {text(locale, "Open the connection to release it ›", "Verbindung öffnen, um sie freizugeben ›")}
        </a>
      ) : null}
      {s.mayAuthor ? <UnlinkedRepositoriesNotice connectors={connectors.filter((connector) => !isGone(connector))} onEdit={a.edit} /> : null}
    </>
  );
}

// Source Sync connectors of one Workspace: spaces, projects, knowledge bases, records,
// and public GitHub repositories synced into the evidence ledger, each item as a linked revision. Configure and run need the Workspace admin or owner
// role: the listing's may_author hides those controls for readers, and the server enforces it either way.
function useSourcesUi(locale: Locale, selectedKey: KnowledgeConnectorsState["selectedKey"]) {
  const [notice, setNotice] = useState<SourcesNoticeState | null>(null);
  // Read after a long sync, when the render that started it is long gone.
  const openKey = useRef(selectedKey);
  openKey.current = selectedKey;
  const ui: SourcesUi = { locale, say: setNotice, isOpen: (key) => openKey.current === key };
  return { notice, ui };
}

function releaseDrawer({ s, a, workspaceId }: View, connectors: SourceConnector[]) {
  const { releasesKey } = s;
  const kind = connectors.find((connector) => connector.connector_key === releasesKey)?.kind;
  const Drawer = providerKnowledgeUis.find((entry) => entry.kind === kind)?.Drawer;
  if (!releasesKey || !Drawer) return null;
  return (
    <Drawer workspaceId={workspaceId} connectorKey={releasesKey}
      onClose={() => s.setReleasesKey(null)} onSaved={() => void a.releasesSaved(releasesKey)} />
  );
}

export function KnowledgeConnectorsPanel({ workspaceId, isPlatformAdmin = false }: { workspaceId: string; isPlatformAdmin?: boolean }) {
  const locale = useLocale();
  const s = useKnowledgeConnectorsState(workspaceId);
  const installed = useInstalledConnectors();
  const isGone = (connector: SourceConnector) => !providerKnowledgeUis.some((pack) => pack.kind === connector.kind) || isKnownAbsent(installed, connector.kind);
  const { notice, ui } = useSourcesUi(locale, s.selectedKey);
  const a = knowledgeConnectorActions(s, workspaceId, ui);
  const { connectors, mayAuthor } = s;
  if (!connectors) {
    return s.message ? <div className="admin-panel__hint">{s.message}</div> : <LoadingState label={text(locale, "sources", "Quellen")} variant="table" rows={4} />;
  }
  const view: View = { s, a, ui, notice, workspaceId, isPlatformAdmin, isGone };
  const selected = connectors.find((connector) => connector.connector_key === s.selectedKey) ?? null;
  const instance = instanceSchedulerState(s.listing);
  const detail = selected ? sourceDetail(view, selected) : null;
  // "Open as page": the source alone, full width, with a way back to the list.
  if (s.pageView && detail) {
    return (
      <div className="admin-panel__stack">
        <a className="knowledge-sources__back" href={`/chat?area=knowledge&tab=workspaceKnowledge&workspace_id=${encodeURIComponent(workspaceId)}`}>← {text(locale, "All sources", "Alle Quellen")}</a>
        {detail}
        {sourceMessages(view)}
      </div>
    );
  }
  return (
    <div className="admin-panel__stack">
      {sourcesHead(view, connectors)}
      <KnowledgeSourceList connectors={connectors} selectedKey={s.selectedKey} busy={s.busy} runningKey={s.runningKey}
        schedulingOn={instance !== "off"} mayAuthor={mayAuthor} isGone={isGone}
        empty={{ text: text(locale, "No sources yet.", "Noch keine Quellen."),
          action: mayAuthor ? { label: text(locale, "Add source", "Quelle hinzufügen"), onClick: a.openAdd } : undefined, testId: "sources-empty" }}
        actions={{
          onRun: a.runNow, onShow: a.show,
          onEdit: a.edit, onToggle: a.toggle,
          onReleases: (connector) => s.setReleasesKey(connector.connector_key), onDelete: a.remove,
          onOpenUploads: () => s.openAdminTab("knowledgeSources"),
        }} />
      <ConnectorAccessOverview key={workspaceId} connectors={connectors} workspaceId={workspaceId}
        mayAuthor={mayAuthor} isPlatformAdmin={isPlatformAdmin} selectedKey={s.selectedKey}
        verifyState={(connector) => syncAvailability(connector, {
          busy: s.busy, running: s.runningKey === connector.connector_key, gone: isGone(connector),
        })}
        onOpen={a.show} onVerify={a.runNow} reasonWords={reasonWords} />
      {!mayAuthor ? (
        <div className="admin-panel__hint">
          {text(locale, "Only a Workspace admin or owner can change sources.", "Nur ein Workspace-Admin oder -Owner kann Quellen ändern.")}
        </div>
      ) : null}
      {knowledgeSourcesAccess(isPlatformAdmin).aclSwitch ? <SourceAclSection workspaceId={workspaceId} /> : null}

      {releaseDrawer(view, connectors)}

      {detail}

      {mayAuthor && (s.editing ? !isGone(s.editing) : s.adding) ?sourceFormPanel(view, connectors) : null}
    </div>
  );
}
