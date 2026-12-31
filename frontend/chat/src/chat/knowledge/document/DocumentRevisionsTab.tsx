// The Revisions tab of a document: every revision with its state; a row whose original may be opened shows it in View.
import { text, useLocale } from "../../../i18n/index";
import { originalContentUrl } from "../../../features/workspaceKnowledge/workspaceKnowledgeRequest";
import { DataTable } from "../../../layout/DataTable";
import { StatusLabel } from "../../../layout/StatusLabel";
import { formatSize, mayOpenOriginal, mediaLabel, originalActionLabel, revisionLabel } from "../sourceInventoryModel";
import type { DocumentRevision } from "./DocumentViewTab";

export function DocumentRevisionsTab({ workspaceId, sourceId, revisions, shownId, onView }: {
  workspaceId: string;
  sourceId: string;
  revisions: DocumentRevision[];
  shownId: string | null;
  onView: (revisionId: string) => void;
}) {
  const locale = useLocale();
  return <DataTable<DocumentRevision> label={text(locale, "Revisions", "Revisionen")} testId="document-revisions" rows={revisions}
    rowKey={(revision) => revision.revision_id}
    selectedKey={shownId}
    onOpen={(revision) => { if (mayOpenOriginal(revision.state)) onView(revision.revision_id); }}
    columns={[
      { key: "ordinal", header: "Revision", nowrap: true, render: (revision) => `#${revision.revision_ordinal}` },
      { key: "state", header: text(locale, "State", "Status"), nowrap: true, render: (revision) => <StatusLabel label={revisionLabel(revision.state, locale)} /> },
      { key: "type", header: text(locale, "Type", "Typ"), nowrap: true, render: (revision) => mediaLabel(revision.media_type) },
      { key: "size", header: text(locale, "Size", "Grösse"), nowrap: true, align: "end", render: (revision) => formatSize(revision.byte_size) },
      { key: "passages", header: text(locale, "Passages", "Abschnitte"), nowrap: true, align: "end", render: (revision) => String(revision.span_count) },
      { key: "original", header: "Original", nowrap: true, render: (revision) => mayOpenOriginal(revision.state)
        ? <a href={originalContentUrl(workspaceId, sourceId, revision.revision_id)} target="_blank"
          rel="noopener noreferrer" onClick={(event) => event.stopPropagation()}>{originalActionLabel(revision.media_type, locale)}</a>
        : "—" },
    ]} />;
}
