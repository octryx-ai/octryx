import { text, useLocale } from "../../i18n/index";
import { useAdminNavigation } from "../navigation/adminNavigation";
import type { AdminTab } from "../governance/adminPanelTypes.governance";
import { requestDocumentUpload } from "./knowledgeEntryIntent";
import { keepWorkspaceInUrl } from "./knowledgeNavigation";
import { approveActionLabel, hasNoDocuments, researchCounts } from "./knowledgeEntryModel";
import { statusItems } from "./knowledgeEntryStatus";
import { KnowledgeFirstStep } from "./KnowledgeFirstStep";
import type { EntryOverview } from "./useKnowledgeEntryOverview";
import { useKnowledgePermissions } from "./useKnowledgePermissions";
import "./knowledge-entry.css";

// The top of Knowledge → Search: one short status line ("6 sources · up to date", the count opening Sources) with
// the actions that open the owning pages. Nothing is changed here. `isAdmin`: the Sources page is admin-only.
export function KnowledgeEntryOverview({ overview, isAdmin = false }: { overview: EntryOverview; isAdmin?: boolean }) {
  const locale = useLocale();
  const navigation = useAdminNavigation();
  // Every action keeps the selected workspace in the URL so the next page opens the same workspace.
  const openAdminTab = (tab: AdminTab) => { keepWorkspaceInUrl(overview.workspaceId); navigation.openAdminTab(tab); };
  const mayAuthor = useKnowledgePermissions(overview.workspaceId);
  // A workspace with a source that has not synced anything yet is not offered "connect a source" again.
  const noConnectors = !overview.connectorsFailed && overview.connectors?.connectors.length === 0;
  const empty = hasNoDocuments(overview.listing) && noConnectors;
  const proposals = overview.research ? researchCounts(overview.research).proposed : 0;
  const upload = () => { requestDocumentUpload(overview.workspaceId); openAdminTab("knowledgeSources"); };
  const linkSources = (isAdmin || mayAuthor) && Boolean(overview.connectors);
  return <section className={`knowledge-entry${empty ? " knowledge-entry--empty" : ""}`} aria-label={text(locale, "What this workspace knows", "Wissen in diesem Workspace")}>
    <div className="knowledge-entry__bar">
      <dl className="knowledge-entry__status">
        {statusItems(overview, Date.now(), locale).map((item) => <div key={item.key}
          className={`knowledge-entry__item knowledge-entry__item--${item.tone}`}>
          <dt className="knowledge-entry__sr-only">{item.label}</dt>
          <dd>{item.key === "sources" && linkSources
            ? <button type="button" className="knowledge-entry__link"
              onClick={() => openAdminTab("workspaceKnowledge")}>{item.text}</button>
            : item.text}</dd>
        </div>)}
      </dl>
      <div className="knowledge-entry__actions">
        {mayAuthor
          ? <button type="button" className="admin-panel__action-btn"
            onClick={upload}>{text(locale, "Upload document", "Dokument hochladen")}</button>
          : <button type="button" className="admin-panel__action-btn" onClick={() => openAdminTab("knowledgeSources")}>
            {text(locale, "Open documents", "Dokumente öffnen")}</button>}
        {/* Research proposals waiting for a decision are the one reason to act here; otherwise the sidebar suffices. */}
        {mayAuthor && proposals > 0 ? <button type="button" className="admin-panel__action-btn"
          onClick={() => openAdminTab("knowledgeResearch")}>{text(locale, approveActionLabel(overview.research), `Recherche-Websites freigeben (${proposals})`)}</button> : null}
      </div>
    </div>
    {/* A company's first source is a connected system; an upload comes second. */}
    {empty ? <KnowledgeFirstStep mayAuthor={mayAuthor} onConnect={() => openAdminTab("workspaceKnowledge")} /> : null}
  </section>;
}
