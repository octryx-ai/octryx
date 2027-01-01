import { text, useLocale } from "../../i18n/index";
import { useState } from "react";
import { webSearchApi } from "../../features/workspaceKnowledge/workspaceKnowledgeApi";
import type { SourceRequest } from "../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { AdminHeaderActions } from "../../features/navigation/AdminHeaderSlot";
import { KnowledgeResearchSourceDrawer } from "./KnowledgeResearchSourceDrawer";
import { KnowledgeResearchSourceDetail } from "./KnowledgeResearchSourceDetail";
import { KnowledgeResearchPolicy } from "./KnowledgeResearchPolicy";
import { ResearchSourcesFilter, ResearchSourcesTable, type ResearchSourceFilter } from "./ResearchSourcesTable";
import { openProposalsFirst, researchSourceRow } from "./researchSourceRows";
import type { ResearchActionKey } from "./researchSourceRows";
import { useResearchSources } from "./useResearchSources";
import "./knowledge-contribution.css";
import "./knowledge-research.css";

// The one owner page of the workspace's research websites (the web-search source registry): which websites
// research and chat web search may read, which are blocked, and what the research agent proposed. The list is a
// table; a row opens the website in a side panel, where Approve, Block and Remove live (no buttons in rows).
// text(locale, "Add website", "Website hinzufügen") is the page's primary action in the header; what the modes mean is in the page help.
export function KnowledgeResearchSourcesPanel({ workspaceId, mayAuthor }: { workspaceId: string; mayAuthor: boolean }) {
  const locale = useLocale();
  const { overview, busy, error, notice, checkProblem, run, canary } = useResearchSources(workspaceId);
  const [filter, setFilter] = useState<ResearchSourceFilter>("all");
  const [adding, setAdding] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const save = (request: SourceRequest) => void run(() => webSearchApi.put(workspaceId, request), () => setAdding(false));
  const all = overview?.sources ?? [];
  const sources = all.filter((source) => filter === "all" || source.state === filter);
  const context = { locale, mayAuthor, mayEditPlatform: overview?.may_edit_platform === true, origin: window.location.origin };
  const rows = openProposalsFirst(sources.map((source) => researchSourceRow(source, context)));
  const openRow = openId ? all.filter((source) => source.id === openId).map((source) => researchSourceRow(source, context))[0] ?? null : null;
  // The same calls: Approve/Block re-decide the entry, Remove deletes it; no extra prompt. Remove closes
  // the panel, a decision keeps it open on the re-decided entry.
  const decide = (sourceId: string, key: ResearchActionKey) => void run(() => key === "remove"
    ? webSearchApi.remove(workspaceId, sourceId)
    : webSearchApi.decide(workspaceId, sourceId, key), key === "remove" ? () => setOpenId(null) : undefined);
  return <section className="knowledge-contribution" aria-label={text(locale, "Research websites", "Recherche-Websites")}>
    {mayAuthor && overview ? <AdminHeaderActions>
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="research-add-website"
        onClick={() => setAdding(true)}>{text(locale, "Add website", "Website hinzufügen")}</button>
    </AdminHeaderActions> : null}
    {overview ? <KnowledgeResearchPolicy overview={overview} mayAuthor={mayAuthor} busy={busy} problem={checkProblem === null ? null : text(locale, `Provider check failed: ${checkProblem || "no reason given"}.`,
        `Anbieterprüfung fehlgeschlagen – ${checkProblem || "kein Grund angegeben"}.`)}
      onMode={(mode) => void run(() => webSearchApi.setMode(workspaceId, mode))} onCanary={() => void canary()} /> : null}
    {notice ? <p className="admin-panel__note" role="status">{text(locale, `Provider check passed (${notice}).`, `Anbieterprüfung erfolgreich (${notice}).`)}</p> : null}
    {error ? <p role="alert">{error}</p> : null}
    {!overview && !error ? <p role="status">{text(locale, "Loading research websites…", "Recherche-Websites werden geladen…")}</p> : null}
    {overview && all.length ? <ResearchSourcesFilter sources={all} filter={filter} onFilter={setFilter} /> : null}
    {overview ? <ResearchSourcesTable rows={rows} hasSources={all.length > 0} openId={openId} onOpen={setOpenId}
      onShowAll={() => setFilter("all")} onAdd={mayAuthor ? () => setAdding(true) : undefined} /> : null}
    {openRow ? <KnowledgeResearchSourceDetail row={openRow} busy={busy} onDecide={(key) => decide(openRow.id, key)}
      onClose={() => setOpenId(null)} /> : null}
    {adding && mayAuthor && overview ? <KnowledgeResearchSourceDrawer sources={all} mayEditPlatform={overview.may_edit_platform}
      busy={busy} onSave={save} onClose={() => setAdding(false)} /> : null}
  </section>;
}
