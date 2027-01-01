import { scheduleOf } from "../../../features/workspaceKnowledge/connectorConfig";
import type { SourceConnector } from "../../../features/workspaceKnowledge/connectorTypes";
import { providerKnowledgeUis } from "../../providers/installedKnowledgeUi";
import { text, useLocale } from "../../../i18n/index";
import { nextDueWords } from "./sources/sourceRunText";
import { intervalWords } from "./sources/sourceWords";

export function ScopeCell({ connector }: { connector: SourceConnector }) {
  const locale = useLocale();
  const Cell = providerKnowledgeUis.find((entry) => entry.kind === connector.kind)?.Cell;
  return Cell ? <Cell connector={connector} /> : <span className="admin-panel__muted">
    {text(locale, "Source provider unavailable", "Quellanbieter nicht verfügbar")}
  </span>;
}

// The schedule as the server stores it; runs also need the Instance switch, which the listing does not report.
export function ScheduleCell({ connector }: { connector: SourceConnector }) {
  const locale = useLocale();
  const schedule = scheduleOf(connector);
  if (!schedule.enabled) return <span className="admin-panel__badge admin-panel__badge--inactive">{text(locale, "off", "aus")}</span>;
  const paused = connector.state === "paused";
  const interval = intervalWords(locale, schedule.interval_minutes);
  return (
    <>
      <span className={`admin-panel__badge ${paused ? "admin-panel__badge--warning" : "admin-panel__badge--active"}`}>
        {text(locale, `every ${interval}`, `alle ${interval}`)}
      </span>
      <div className="admin-panel__muted">
        {paused ? text(locale, "no runs while paused", "keine Läufe, solange pausiert") : nextDueWords(locale, connector)}
      </div>
    </>
  );
}
