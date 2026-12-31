import { useState } from "react";
import type { AdminToolCatalogEntry } from "../../features/governance/adminPanelTypes.usersProviders";
import { useLocale } from "../../i18n/index";
import { AdminDefaultToolSetsSection } from "./AdminDefaultToolSetsSection";
import { ActiveFilters } from "./agentsWorkflows/ListFeedback";
import {
  coreFirst,
  filterTools,
  POLICY_FILTERS,
  SOURCE_FILTERS,
  toolAvailability,
  toolSourceLabel,
  type ToolPolicyFilter,
  type ToolSourceFilter,
} from "./toolCatalog/toolCatalogModel";
import { toolCatalogWords } from "./toolCatalog/toolCatalogText";
import { AreaPurpose } from "./workflowSurfaces/AreaPurpose";
import "./toolCatalog/toolCatalog.css";

type AdminToolCatalogTabProps = {
  ctx: Record<string, unknown>;
};

const AVAILABILITY_BADGE = {
  core: "admin-panel__badge",
  change: "admin-panel__badge admin-panel__badge--warning",
  plan: "admin-panel__badge admin-panel__badge--secondary",
  discoverable: "admin-panel__badge admin-panel__badge--inactive",
} as const;

/** The search (shared with the connector catalog) and the source and availability filters. */
function ToolCatalogToolbar({ search, onSearch, sourceFilter, setSourceFilter, policyFilter, setPolicyFilter }: {
  search: string;
  onSearch: (value: string) => void;
  sourceFilter: ToolSourceFilter;
  setSourceFilter: (value: ToolSourceFilter) => void;
  policyFilter: ToolPolicyFilter;
  setPolicyFilter: (value: ToolPolicyFilter) => void;
}) {
  const words = toolCatalogWords(useLocale());
  return (
    <section className="admin-users__toolbar tool-catalog__toolbar">
      <input
        type="search"
        className="admin-users__toolbar-input"
        value={search}
        onChange={(event) => onSearch(event.target.value)}
        placeholder={words.searchPlaceholder}
        aria-label={words.search}
      />
      <select
        className="admin-users__toolbar-select"
        value={sourceFilter}
        onChange={(event) => setSourceFilter(event.target.value as ToolSourceFilter)}
        aria-label={words.filterSource}
      >
        {SOURCE_FILTERS.map((id) => (
          <option key={id} value={id}>
            {words.sources[id]}
          </option>
        ))}
      </select>
      <select
        className="admin-users__toolbar-select"
        value={policyFilter}
        onChange={(event) => setPolicyFilter(event.target.value as ToolPolicyFilter)}
        aria-label={words.filterAvailability}
      >
        {POLICY_FILTERS.map((id) => (
          <option key={id} value={id}>
            {words.policies[id]}
          </option>
        ))}
      </select>
    </section>
  );
}

/** One row per tool: name and description, availability badge and source. */
function ToolCatalogTable({ tools }: { tools: AdminToolCatalogEntry[] }) {
  const locale = useLocale();
  const words = toolCatalogWords(locale);
  return (
    <div className="admin-panel__table-wrap">
      <table className="admin-panel__table tool-catalog__table">
        <thead>
          <tr>
            <th>{words.tool}</th>
            <th>{words.availability}</th>
            <th>{words.source}</th>
          </tr>
        </thead>
        <tbody>
          {tools.map((tool) => {
            const availability = toolAvailability(tool, locale);
            return (
              <tr key={tool.name}>
                <td>
                  <code className="tool-catalog__name">{tool.name}</code>
                  <span className="tool-catalog__desc" title={tool.description || undefined}>
                    {tool.description || words.noDescription}
                  </span>
                </td>
                <td>
                  <span className={AVAILABILITY_BADGE[availability.tone]}>{availability.label}</span>
                </td>
                <td className="admin-panel__cell--muted">{toolSourceLabel(tool, locale)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** How many tools are shown, and how many of all are core or discoverable. */
function ToolCounts({ shown, total, core }: { shown: number; total: number; core: number }) {
  if (useLocale() === "de") return <span>{`Werkzeuge (${shown}/${total}) · ${core} Kern · ${total - core} auffindbar`}</span>;
  return (
    <span>
      Tools ({shown}/{total}) · {core} core · {total - core} discoverable
    </span>
  );
}

// Tools page: the searchable catalog first; the governed default tool sets below, collapsed.
export function AdminToolCatalogTab({ ctx }: AdminToolCatalogTabProps) {
  const words = toolCatalogWords(useLocale());
  const { connectorCatalogSearch, filteredToolCatalog, setConnectorCatalogSearch, toolCatalog } = ctx as Record<
    string,
    any
  >;
  const [sourceFilter, setSourceFilter] = useState<ToolSourceFilter>("all");
  const [policyFilter, setPolicyFilter] = useState<ToolPolicyFilter>("all");
  const allTools = (Array.isArray(toolCatalog) ? toolCatalog : []) as AdminToolCatalogEntry[];
  // The shared search (useAdminCatalogFilters) narrows by name, description and connector.
  const searched = (Array.isArray(filteredToolCatalog) ? filteredToolCatalog : allTools) as AdminToolCatalogEntry[];
  const filtered = coreFirst(filterTools(searched, sourceFilter, policyFilter));
  const search = String(connectorCatalogSearch ?? "").trim();
  const chosen = [
    sourceFilter === "all" ? "" : words.sources[sourceFilter],
    policyFilter === "all" ? "" : words.policies[policyFilter],
  ].filter(Boolean);
  const resetFilters = () => { setConnectorCatalogSearch(""); setSourceFilter("all"); setPolicyFilter("all"); };
  const coreCount = allTools.filter((tool) => tool.is_core).length;

  return (
    <div className="tool-catalog">
      <AreaPurpose
        links={[
          { tab: "workflowList", label: words.workflows },
          { tab: "skills", label: words.skills },
          { tab: "promptCatalog", label: words.toolDescriptions },
        ]}
      />
      <div className="admin-panel__section-header">
        <ToolCounts shown={filtered.length} total={allTools.length} core={coreCount} />
      </div>
      <ToolCatalogToolbar search={connectorCatalogSearch ?? ""} onSearch={setConnectorCatalogSearch}
        sourceFilter={sourceFilter} setSourceFilter={setSourceFilter} policyFilter={policyFilter} setPolicyFilter={setPolicyFilter} />
      {chosen.length ? (
        <ActiveFilters shown={filtered.length} total={allTools.length} noun={words.noun} onReset={resetFilters}
          labels={[...(search ? [words.searchFilter(search)] : []), ...chosen]} />
      ) : null}

      {filtered.length === 0 ? (
        <div className="admin-panel__empty-state">{words.noMatch}</div>
      ) : (
        <ToolCatalogTable tools={filtered} />
      )}

      <AdminDefaultToolSetsSection />
    </div>
  );
}
