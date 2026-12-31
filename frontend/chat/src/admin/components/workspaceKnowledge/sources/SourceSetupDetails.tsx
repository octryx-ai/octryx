import type { SourceConnector } from "../../../../features/workspaceKnowledge/connectorTypes";
import { text, useLocale } from "../../../../i18n/index";
import { ScheduleCell, ScopeCell } from "../KnowledgeConnectorCells";
import { isLocalSnapshot } from "../../../../features/workspaceKnowledge/gitRepositoryScope";
import { cursorWords } from "./sourceStateText";

// The setup of one source in its Details: everything the card leaves out — the full scope, products and version, the per-sync limit, the schedule and the listing
// cursor. Read-only; Edit in the ⋯ menu changes it. The panel title names the source, so the tab has no heading of its
// own and no extra indent.
export function SourceSetupDetails({ connector, name }: { connector: SourceConnector; name: string }) {
  const locale = useLocale();
  return (
    <div data-testid="source-setup" data-source-name={name}>
      <dl className="admin-panel__stack admin-panel__stack--compact" style={{ margin: 0 }}>
        <div>
          <dt className="admin-panel__muted">{text(locale, "Reads", "Liest")}</dt>
          <dd style={{ margin: 0 }}><ScopeCell connector={connector} /></dd>
        </div>
        {isLocalSnapshot(connector) ? (
          <div>
            <dt className="admin-panel__muted">{text(locale, "Fed by", "Gespeist durch")}</dt>
            <dd style={{ margin: 0 }}>{text(locale, "Local snapshot, uploaded by the launcher", "Lokaler Snapshot, vom Launcher hochgeladen")}</dd>
          </div>
        ) : null}
        <div>
          <dt className="admin-panel__muted">{text(locale, "Products", "Produkte")}</dt>
          <dd style={{ margin: 0 }}>
            {connector.products.join(", ") || text(locale, "All", "Alle")}
            {connector.version ? <span className="admin-panel__muted"> · {text(locale, "version", "Version")} {connector.version}</span> : null}
          </dd>
        </div>
        <div>
          <dt className="admin-panel__muted">{text(locale, "Per sync", "Pro Synchronisierung")}</dt>
          <dd style={{ margin: 0 }}>{text(locale, `at most ${connector.max_items_per_run} items`, `höchstens ${connector.max_items_per_run} Elemente`)}</dd>
        </div>
        <div>
          <dt className="admin-panel__muted">{text(locale, "Schedule", "Zeitplan")}</dt>
          <dd style={{ margin: 0 }}><ScheduleCell connector={connector} /></dd>
        </div>
        <div>
          <dt className="admin-panel__muted">{text(locale, "Listing", "Auflistung")}</dt>
          <dd style={{ margin: 0 }}>{cursorWords(locale, connector.cursor)}</dd>
        </div>
      </dl>
    </div>
  );
}
