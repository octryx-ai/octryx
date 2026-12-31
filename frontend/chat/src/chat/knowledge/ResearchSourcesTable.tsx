import { text, useLocale } from "../../i18n/index";
import type { TrustedSource } from "../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { DataTable } from "../../layout/DataTable";
import { StatusLabel } from "../../layout/StatusLabel";
import { STATE_TONES } from "./researchSourceRows";
import type { ResearchSourceRow } from "./researchSourceRows";

export type ResearchSourceFilter = "all" | TrustedSource["state"];

export function ResearchSourcesFilter({ sources, filter, onFilter }: {
  sources: TrustedSource[];
  filter: ResearchSourceFilter;
  onFilter: (filter: ResearchSourceFilter) => void;
}) {
  const locale = useLocale();
  const proposals = sources.filter((source) => source.state === "proposed").length;
  return <div className="knowledge-contribution__inline">
    <label>{text(locale, "Show", "Anzeigen")}<select className="admin-panel__input" value={filter} onChange={(event) => onFilter(event.target.value as ResearchSourceFilter)}>
      <option value="all">{text(locale, "All decisions", "Alle Entscheidungen")} ({sources.length})</option>
      <option value="proposed">{text(locale, "Awaiting review", "Zu prüfen")} ({proposals})</option>
      <option value="trusted">{text(locale, "Approved", "Freigegeben")}</option><option value="blocked">{text(locale, "Blocked", "Gesperrt")}</option>
    </select></label>
  </div>;
}

export function ResearchSourcesTable({ rows, hasSources, openId, onOpen, onShowAll, onAdd }: {
  rows: ResearchSourceRow[];
  // With sources in the registry, an empty table means the filter hides them.
  hasSources: boolean;
  openId: string | null;
  onOpen: (id: string) => void;
  onShowAll: () => void;
  // Absent for a viewer who may not add websites.
  onAdd?: () => void;
}) {
  const locale = useLocale();
  return <DataTable<ResearchSourceRow> label={text(locale, "Research websites", "Recherche-Websites")} testId="research-websites-table" rows={rows}
    rowKey={(row) => row.id} onOpen={(row) => onOpen(row.id)} selectedKey={openId}
    empty={hasSources ? { text: text(locale, "No websites with this decision.", "Keine Websites mit dieser Entscheidung."), action: { label: text(locale, "Show all", "Alle anzeigen"), onClick: onShowAll } }
      : { text: text(locale, "No research websites yet.", "Noch keine Recherche-Websites."), action: onAdd ? { label: text(locale, "Add website", "Website hinzufügen"), onClick: onAdd } : undefined }}
    columns={[
      { key: "website", header: "Website", grow: true, render: (row) => <div className="knowledge-research__site">
        <strong className="knowledge-research__domain">{row.pattern}</strong>
        <span className="knowledge-research__reason" title={row.reasonTitle}>{row.reason}</span>
      </div> },
      { key: "decision", header: text(locale, "Decision", "Entscheidung"), width: "9.5rem", nowrap: true,
        render: (row) => <StatusLabel label={row.stateLabel} tone={STATE_TONES[row.state]} /> },
      { key: "scope", header: text(locale, "Applies to", "Gültig für"), width: "9rem", nowrap: true, render: (row) => row.meta[0].value },
      { key: "origin", header: text(locale, "Proposed by", "Vorgeschlagen von"), width: "9rem", nowrap: true, render: (row) => row.meta[2].value },
    ]} />;
}
