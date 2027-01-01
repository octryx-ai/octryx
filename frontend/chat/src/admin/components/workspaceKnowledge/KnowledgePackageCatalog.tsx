import { useState } from "react";
import type { FormEvent } from "react";
import { PACKAGE_ROLES } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import type { CatalogEntry, KnowledgePackage, PackageDocument } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { TableFrame } from "../../../foundry/TableFrame";
import { useLocale } from "../../../i18n/index";
import { EmptyLine } from "../../../layout/EmptyLine";
import { AdvancedSection } from "../../../layout/FormSection";
import { packagesCopy, packageWord } from "./KnowledgePackagesCopy";

type Props = {
  pkg: KnowledgePackage;
  busy: boolean;
  onTrustSource: (pattern: string) => void;
  onDecide: (decisions: Record<string, "accepted" | "rejected">) => void;
  onAdd: (entry: CatalogEntry) => void;
  // Answers whether the change was saved; a refused one keeps the row's form open.
  onEdit: (documentId: string, entry: CatalogEntry) => Promise<boolean>;
  onRemove: (documentId: string) => void;
};

const EMPTY: CatalogEntry = { url: "", title: "", version: null, role: "reference" };

function EntryForm({ initial, label, busy, onSubmit, onCancel }: {
  initial: CatalogEntry;
  label: string;
  busy: boolean;
  onSubmit: (entry: CatalogEntry) => void;
  onCancel?: () => void;
}) {
  const locale = useLocale();
  const copy = packagesCopy(locale).catalog;
  const [entry, setEntry] = useState<CatalogEntry>(initial);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit({ ...entry, version: entry.version?.trim() || null });
  };
  return (
    <form onSubmit={submit} className="phase20-sources__fields">
      <label className="admin-panel__field"><span>{copy.address}</span>
        <input className="admin-panel__input" placeholder="https://…" value={entry.url}
          onChange={(event) => setEntry({ ...entry, url: event.target.value })} />
      </label>
      <label className="admin-panel__field"><span>{copy.entryTitle}</span>
        <input className="admin-panel__input" value={entry.title} onChange={(event) => setEntry({ ...entry, title: event.target.value })} />
      </label>
      <label className="admin-panel__field"><span>{copy.versionOptional}</span>
        <input className="admin-panel__input" value={entry.version ?? ""}
          onChange={(event) => setEntry({ ...entry, version: event.target.value })} />
      </label>
      <label className="admin-panel__field"><span>{copy.role}</span>
        <select className="admin-panel__input" value={entry.role} onChange={(event) => setEntry({ ...entry, role: event.target.value })}>
          {PACKAGE_ROLES.map((role) => <option key={role} value={role}>{packageWord(locale, role)}</option>)}
        </select>
      </label>
      <div className="phase20-sources__actions">
        <button type="submit" className="admin-panel__action-btn" disabled={busy || !entry.url || !entry.title}>{label}</button>
        {onCancel ? <button type="button" className="admin-panel__action-btn" onClick={onCancel}>{copy.cancel}</button> : null}
      </div>
    </form>
  );
}

function SourceBadge({ document, busy, onTrustSource }: {
  document: PackageDocument;
  busy: boolean;
  onTrustSource: Props["onTrustSource"];
}) {
  const copy = packagesCopy(useLocale()).catalog;
  const pattern = document.source_pattern;
  if (document.source_state === "trusted") return null;
  if (document.source_state === "blocked") {
    return <div className="knowledge-page__small"><strong>{copy.blocked}</strong>{copy.blockedText}</div>;
  }
  return (
    <div className="phase20-sources__actions knowledge-page__small">
      <span><strong>{copy.newSource}</strong> <code>{pattern ?? "?"}</code> {copy.notTrusted}</span>
      {pattern ? (
        <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={() => onTrustSource(pattern)}>{copy.trust}</button>
      ) : null}
    </div>
  );
}

type RowProps = Pick<Props, "busy" | "onTrustSource" | "onDecide" | "onEdit" | "onRemove"> & { document: PackageDocument };

function DocumentRow({ document, busy, onTrustSource, onDecide, onEdit, onRemove }: RowProps) {
  const locale = useLocale();
  const copy = packagesCopy(locale).catalog;
  const [editing, setEditing] = useState(false);
  const fixed = document.state === "ingested";
  const untrusted = document.source_state !== "trusted";
  const save = async (entry: CatalogEntry) => {
    if (await onEdit(document.id, entry)) setEditing(false);
  };
  if (editing) {
    return (
      <tr role="row">
        <td role="cell" colSpan={6}>
          <EntryForm initial={{ url: document.url, title: document.title, version: document.version, role: document.role }}
            label={copy.save} busy={busy} onCancel={() => setEditing(false)}
            onSubmit={(entry) => void save(entry)} />
        </td>
      </tr>
    );
  }
  return (
    <tr role="row">
      <td role="cell" data-label={copy.accept}>
        <label className="admin-panel__checkbox knowledge-page__check">
          <input type="checkbox" aria-label={copy.acceptOne(document.title)}
            disabled={fixed || busy || (untrusted && document.state !== "accepted")}
            title={untrusted ? copy.trustFirst : undefined} checked={document.state === "accepted" || fixed}
            onChange={(event) => onDecide({ [document.id]: event.target.checked ? "accepted" : "rejected" })} />
        </label>
      </td>
      <td role="cell" data-label={copy.source}>
        <a href={document.url} target="_blank" rel="noopener noreferrer">{document.title}</a>
        {document.rationale ? <div className="admin-panel__cell--muted knowledge-page__small">{document.rationale}</div> : null}
        <SourceBadge document={document} busy={busy} onTrustSource={onTrustSource} />
      </td>
      <td role="cell" data-label={copy.version}>{document.version ?? "—"}</td>
      <td role="cell" data-label={copy.role}>{packageWord(locale, document.role)}</td>
      <td role="cell" data-label={copy.state}>
        {packageWord(locale, document.state)}
        {document.outcome && document.outcome !== document.state
          ? <div className="admin-panel__cell--muted">{packageWord(locale, document.outcome)}</div> : null}
      </td>
      <td role="cell">
        {!fixed ? (
          <div className="admin-users__row-actions">
            <button type="button" className="admin-panel__action-btn" aria-label={copy.editOne(document.title)}
              onClick={() => setEditing(true)} disabled={busy}>{copy.edit}</button>
            <button type="button" className="admin-panel__action-btn admin-panel__action-btn--danger" aria-label={copy.removeOne(document.title)}
              onClick={() => onRemove(document.id)} disabled={busy}>{copy.remove}</button>
          </div>
        ) : null}
      </td>
    </tr>
  );
}

// The catalog of one package: research proposals and the author's own entries, all editable until ingested.
export function KnowledgePackageCatalog({ pkg, busy, onTrustSource, onDecide, onAdd, onEdit, onRemove }: Props) {
  const copy = packagesCopy(useLocale()).catalog;
  const proposed = pkg.documents.filter((document) => document.state === "proposed" && document.source_state === "trusted");
  const headings = [
    { id: "accept", label: copy.accept }, { id: "source", label: copy.source }, { id: "version", label: copy.version },
    { id: "role", label: copy.role }, { id: "state", label: copy.state }, { id: "actions", label: copy.actions, hidden: true },
  ];
  return (
    <div className="knowledge-page__block">
      <div className="phase20-sources__actions">
        <div className="user-edit-panel__section-label knowledge-page__label">{copy.title(pkg.documents.length)}</div>
        {proposed.length ? (
          <button type="button" className="admin-panel__action-btn" disabled={busy}
            onClick={() => onDecide(Object.fromEntries(proposed.map((document) => [document.id, "accepted" as const])))}>
            {copy.acceptAll(proposed.length)}
          </button>
        ) : null}
      </div>
      {pkg.documents.length ? (
        <div className="admin-panel__table-wrap phase20-sources__stack">
          <TableFrame caption={copy.caption(pkg.title)} headings={headings} tableClass="admin-panel__table phase20-sources__table"
            hiddenClass="ds-visually-hidden">
            <tbody role="rowgroup">
              {pkg.documents.map((document) => (
                <DocumentRow key={document.id} document={document} busy={busy} onTrustSource={onTrustSource}
                  onDecide={onDecide} onEdit={onEdit} onRemove={onRemove} />
              ))}
            </tbody>
          </TableFrame>
        </div>
      ) : <EmptyLine text={copy.empty} testId="package-catalog-empty" />}
      <AdvancedSection label={copy.addTitle} defaultOpen={!pkg.documents.length} testId="package-add-source">
        <EntryForm key={pkg.documents.length} initial={EMPTY} label={copy.add} busy={busy} onSubmit={onAdd} />
      </AdvancedSection>
    </div>
  );
}
