import { text, useLocale } from "../../../i18n/index";
import { useState } from "react";
import type { SourceDetail } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { SidePanel } from "../../../layout/SidePanel";
import { KnowledgeSourceRemoval } from "../KnowledgeSourceRemoval";
import { isRemovedSource } from "../sourceInventoryModel";
import { removalConsequences, syncedOriginOf } from "../syncedSourceModel";
import { DocumentDiffTab } from "./DocumentDiffTab";
import { DocumentFacts } from "./DocumentFacts";
import { DocumentRevisionsTab } from "./DocumentRevisionsTab";
import { DocumentViewTab } from "./DocumentViewTab";
import type { DocumentRevision } from "./DocumentViewTab";
import { shownRevision } from "./documentViewModel";
import "./knowledge-document.css";

type Tab = "view" | "revisions" | "diff";

// One document in the side panel (or as a page): View the original in place, its Revisions, and the Diff of two.
// The facts on top (where it was synced from, whether it was removed) stay visible on every tab; authors remove
// the document from the footer.
export function KnowledgeDocumentPanel({ workspaceId, sourceId, title, detail, error, mayAuthor, mode = "panel",
  pageHref, backHref, onRemoved, onClose }: {
  workspaceId: string;
  sourceId: string;
  title: string;
  detail: SourceDetail | null;
  error: string | null;
  mayAuthor: boolean;
  mode?: "panel" | "page";
  pageHref?: string;
  backHref?: string;
  onRemoved: () => void;
  onClose: () => void;
}) {
  const locale = useLocale();
  const [tab, setTab] = useState<Tab>("view");
  const [viewId, setViewId] = useState<string | null>(null);
  const removed = isRemovedSource(detail);
  const synced = syncedOriginOf(detail);
  const revisions = (detail?.revisions ?? []) as DocumentRevision[];
  const shown = revisions.find((revision) => revision.revision_id === viewId) ?? shownRevision(revisions);
  const newest = [...revisions].sort((left, right) => right.revision_ordinal - left.revision_ordinal)[0];
  const shownTitle = detail?.display_title ?? title;
  const tabs = {
    label: text(locale, `Views of ${shownTitle}`, `Ansichten von ${shownTitle}`),
    idPrefix: `document-${sourceId}`,
    value: tab,
    onChange: (next: string) => setTab(next as Tab),
    tabs: [
      { key: "view", label: text(locale, "View", "Ansicht") },
      { key: "revisions", label: text(locale, "Revisions", "Revisionen"), count: revisions.length || undefined },
      { key: "diff", label: text(locale, "Diff", "Vergleich"), disabled: revisions.length < 2 },
    ],
  };
  let body;
  if (error) body = <p role="alert">{error}</p>;
  else if (!detail) body = <p role="status">{text(locale, "Loading the document…", "Dokument wird geladen…")}</p>;
  else if (tab === "view") body = <DocumentViewTab workspaceId={workspaceId} sourceId={detail.source_id} revision={shown} />;
  else if (tab === "diff") body = <DocumentDiffTab workspaceId={workspaceId} sourceId={detail.source_id} revisions={revisions} />;
  else {
    body = <DocumentRevisionsTab workspaceId={workspaceId} sourceId={detail.source_id} revisions={revisions}
      shownId={shown?.revision_id ?? null} onView={(revisionId) => { setViewId(revisionId); setTab("view"); }} />;
  }
  const footer = mayAuthor && !removed && detail
    ? <KnowledgeSourceRemoval workspaceId={workspaceId} sourceId={sourceId} title={shownTitle} onRemoved={onRemoved}
      consequences={removalConsequences(synced)} />
    : undefined;
  return <SidePanel title={shownTitle} subtitle={detail ? text(locale, `${revisions.length} revision${revisions.length === 1 ? "" : "s"}`,
      `${revisions.length} Revision${revisions.length === 1 ? "" : "en"}`) : undefined}
    onClose={onClose} mode={mode} pageHref={mode === "panel" ? pageHref : undefined} testId="knowledge-document"
    headerActions={mode === "page" && backHref ? <a className="admin-panel__action-btn" href={backHref}>{text(locale, "← All documents", "← Alle Dokumente")}</a> : undefined}
    tabs={tabs} footer={footer}>
    <DocumentFacts synced={synced} newest={newest} removed={removed} />
    {body}
  </SidePanel>;
}
