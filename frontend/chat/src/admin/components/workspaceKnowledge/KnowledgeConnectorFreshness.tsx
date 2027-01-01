import type { SourceConnector } from "../../../features/workspaceKnowledge/connectorTypes";
import { isLocalSnapshot } from "../../../features/workspaceKnowledge/gitRepositoryScope";
import { runPageCounts } from "../../../features/workspaceKnowledge/connectorFreshness";
import type { InstanceScheduler } from "../../../features/workspaceKnowledge/connectorFreshness";
import { text, useLocale } from "../../../i18n/index";
import type { Locale } from "../../../i18n/index";
import {
  instanceWords,
  lastFullPassWords,
  nextRunWords,
  pageCountsWords,
  runModeWords,
  withheldWords,
} from "./sources/sourceRunText";

// How the last run listed the source and what it changed, or why there is none, and whether one is running now.
function LastRunText({ connector, locale }: { connector: SourceConnector; locale: Locale }) {
  const run = connector.last_run;
  const counts = runPageCounts(run?.report);
  const mode = runModeWords(locale, connector.kind, run?.report);
  return (
    <>
      {run ? (
        <>
          {mode ? <span data-testid="freshness-mode">{mode} · </span> : null}
          <span>{pageCountsWords(locale, connector.kind, counts)}</span>
        </>
      ) : isLocalSnapshot(connector) ? (
        text(locale, "Uploaded by the launcher; no sync runs.", "Vom Launcher hochgeladen; keine Synchronisierungsläufe.")
      ) : (
        text(locale, "Not run yet.", "Noch kein Lauf.")
      )}
      {connector.running ? (
        <span className="admin-panel__muted">{" "}{text(locale, "A run is in progress.", "Ein Lauf ist im Gang.")}</span>
      ) : null}
    </>
  );
}

// How fresh one connector's knowledge is: how the last run listed the source and what it changed, the
// last clean full pass, the next scheduled run, whether this instance runs schedules at all (when the server says),
// and why restricted items are missing. What a full pass does is page help (help/knowledge/workspaceKnowledge.md). Read-only. The run's state badge and times stay in the table and the last-run section
// (not repeated here).
export function KnowledgeConnectorFreshness({
  connector,
  instance,
}: {
  connector: SourceConnector;
  instance: InstanceScheduler;
}) {
  const locale = useLocale();
  const withheld = withheldWords(locale, connector.kind, connector.last_run?.report);
  return (
    // A tab of the source's side panel, whose title names the source: no heading, no extra indent.
    <div data-testid="connector-freshness">
      <dl
        className="admin-panel__stack admin-panel__stack--compact"
        style={{ margin: 0 }}
      >
        <div>
          <dt className="admin-panel__muted">{text(locale, "Last run", "Letzter Lauf")}</dt>
          <dd style={{ margin: 0 }} data-testid="freshness-last-run">
            <LastRunText connector={connector} locale={locale} />
          </dd>
        </div>
        <div>
          <dt className="admin-panel__muted">{text(locale, "Last full pass", "Letzter vollständiger Durchlauf")}</dt>
          <dd style={{ margin: 0 }} data-testid="freshness-full-pass">
            {lastFullPassWords(locale, connector.kind, connector.cursor)}
          </dd>
        </div>
        <div>
          <dt className="admin-panel__muted">{text(locale, "Next run", "Nächster Lauf")}</dt>
          <dd style={{ margin: 0 }} data-testid="freshness-next-run">
            {nextRunWords(locale, connector, instance)}
          </dd>
        </div>
        {instance !== "unknown" ? <div>
          <dt className="admin-panel__muted">
            {text(locale, "Scheduled runs on this instance", "Geplante Läufe auf dieser Instanz")}
          </dt>
          <dd
            style={{ margin: 0 }}
            data-testid="freshness-instance"
            data-instance={instance}
          >
            {instanceWords(locale, instance)}
          </dd>
        </div> : null}
      </dl>
      {withheld ? (
        <div
          className="admin-panel__hint"
          role="note"
          data-testid="freshness-withheld"
          style={{ margin: "0.5rem 0 0" }}
        >
          {withheld}
        </div>
      ) : null}
    </div>
  );
}
