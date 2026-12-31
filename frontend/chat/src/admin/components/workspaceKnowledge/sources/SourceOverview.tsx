import { accessModeOf, repositoryConnectionOf, takesGitToken } from "../../../../features/workspaceKnowledge/connectorConfig";
import type { SourceConnector } from "../../../../features/workspaceKnowledge/connectorTypes";
import type { SourceState } from "../../../../features/workspaceKnowledge/sources/sourceState";
import { text, useLocale } from "../../../../i18n/index";
import { StatusLabel } from "../../../../layout/StatusLabel";
import { SourceAccessMode } from "./SourceAccessMode";
import { SourceGitToken } from "./SourceGitToken";
import { SourceTime } from "./SourceTime";
import { cadenceText, servedText, stateReasonText } from "./sourceStateText";
import { stateLabel } from "./sourceWords";

type SourceAccessProps = {
  connector: SourceConnector;
  workspaceId: string;
  editable: boolean;
  onAccessModeChanged?: (connector: SourceConnector) => void;
};

// The Overview tab of a source: its state and why, the last sync, the served items and how the repository is read.
export function SourceOverview({ state, schedulingOn, ...access }: SourceAccessProps & { state: SourceState; schedulingOn: boolean }) {
  const locale = useLocale();
  const { connector } = access;
  const reason = stateReasonText(locale, connector, state, schedulingOn);
  const items = servedText(locale, connector);
  return (
    <dl className="knowledge-source__overview" data-testid="source-overview">
      <div>
        <dt>{text(locale, "State", "Status")}</dt>
        <dd><StatusLabel label={stateLabel(locale, state.word)} tone={state.tone === "warning" ? "attention" : state.word === "Syncing" ? "info" : "neutral"} /></dd>
      </div>
      {reason ? <div><dt>{text(locale, "Why", "Grund")}</dt><dd data-testid="knowledge-source-reason">{reason}</dd></div> : null}
      <div>
        <dt>{text(locale, "Last sync", "Letzte Synchronisierung")}</dt>
        <dd>{state.lastSyncAt === null ? text(locale, "Not synced yet", "Noch nicht synchronisiert") : <SourceTime value={state.lastSyncAt} />} · {cadenceText(locale, connector)}</dd>
      </div>
      {items ? <div><dt>{text(locale, "Items", "Elemente")}</dt><dd>{items}</dd></div> : null}
      <SourceAccessEntries {...access} />
    </dl>
  );
}

// A Git repository's access mode (when it is read through a connection) and its own Git token.
function SourceAccessEntries({ connector, workspaceId, editable, onAccessModeChanged }: SourceAccessProps) {
  const locale = useLocale();
  const connection = repositoryConnectionOf(connector);
  return (
    <>
      {connection ? (
        <div>
          <dt>{text(locale, "Access", "Zugriff")}</dt>
          <dd>
            <SourceAccessMode key={`${connector.connector_key}:${accessModeOf(connector) ?? ""}`} connector={connector}
              workspaceId={workspaceId} editable={editable} onChanged={onAccessModeChanged} />
            <div className="admin-panel__muted">{text(locale, "Through the connection", "Über die Verbindung")} <code>{connection}</code></div>
          </dd>
        </div>
      ) : null}
      {takesGitToken(connector) ? (
        <div>
          <dt>{text(locale, "Git token", "Git-Token")}</dt>
          <dd>
            <SourceGitToken key={`${connector.connector_key}:${connector.git_token?.set_at ?? ""}`} connector={connector}
              workspaceId={workspaceId} editable={editable} onChanged={onAccessModeChanged} />
          </dd>
        </div>
      ) : null}
    </>
  );
}
