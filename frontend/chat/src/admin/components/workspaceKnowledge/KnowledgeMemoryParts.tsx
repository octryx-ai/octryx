// The parts of a Workspace's memory page: the capture switch, and one row per memory with its actions.
import { useEffect, useRef } from "react";
import { formatLocaleDateTime, localTimeZone, text, useLocale } from "../../../i18n/index";
import { KnowledgeMemoryLineage } from "./KnowledgeMemoryLineage";
import { memoryApi } from "./memoryApi";
import type { MemoryItem, MemoryOverview } from "./memoryApi";
import { authorLabel, classLabel, MEMORY_NOTICES, originText, scopeLabel, stateLabel } from "./memoryText";
import type { RunMemoryAction } from "./useMemoryOverview";

const STATE_BADGE: Record<MemoryItem["state"], string> = {
  confirmed: "admin-panel__badge--active",
  observed: "admin-panel__badge--warning",
  contradicted: "admin-panel__badge--danger",
  superseded: "admin-panel__badge--inactive",
  expired: "admin-panel__badge--inactive",
  forgotten: "admin-panel__badge--inactive",
  promoted: "admin-panel__badge--secondary",
};

function MemoryText({ item, onSelect }: { item: MemoryItem; onSelect: (id: string) => void }) {
  const locale = useLocale();
  if (item.text === null) {
    return <span className="admin-panel__muted">{text(locale, "Forgotten: the text was erased.", "Vergessen: Der Text wurde gelöscht.")}</span>;
  }
  const origin = originText(locale, item);
  return (
    <>
      <div className="knowledge-memory__text">{item.text}</div>
      <div className="admin-panel__muted" title={formatLocaleDateTime(locale, item.created_at, localTimeZone(), "") || undefined}>
        {/* Marking the entry first keeps it in the address, so Back returns to it. */}
        {item.session_link ? <a href={item.session_link} onClick={() => onSelect(item.id)}>{origin}</a> : origin}
        {item.recorded_by ? ` · ${item.recorded_by}` : ""}
        {item.product ? ` · ${item.product}` : ""}
      </div>
    </>
  );
}

// Automatic capture at turn end.
export function MemorySwitches({ overview, workspaceId, busy, run }: {
  overview: MemoryOverview;
  workspaceId: string;
  busy: boolean;
  run: RunMemoryAction;
}) {
  const locale = useLocale();
  return (
    <div>
      <label className="admin-panel__checkbox">
        <input type="checkbox" checked={overview.automatic_capture} disabled={busy || !overview.may_author}
          onChange={(event) => {
            const enabled = event.target.checked;
            void run(() => memoryApi.setAutomaticCapture(workspaceId, enabled),
              enabled ? MEMORY_NOTICES.captureOn : MEMORY_NOTICES.captureOff);
          }} />
        {text(locale, "Capture memories automatically after each turn (inferred by the agent, shown as unconfirmed)",
          "Erinnerungen nach jeder Antwort automatisch erfassen (vom Agenten abgeleitet, als unbestätigt angezeigt)")}
      </label>
      {overview.may_author ? null : (
        <div className="admin-panel__muted">
          {text(locale, "Needs the Workspace admin or owner role.", "Erfordert die Rolle Admin oder Owner im Workspace.")}
        </div>
      )}
    </div>
  );
}

type RowProps = {
  item: MemoryItem;
  // Every loaded memory, so a row finds its versions even when the filter hides them.
  known: MemoryItem[];
  selectedId: string;
  onSelect: (id: string) => void;
  workspaceId: string;
  busy: boolean;
  run: RunMemoryAction;
  correct: (item: MemoryItem) => void;
  forget: (item: MemoryItem) => void;
};

// Confirm, correct and forget as the memory's state allows; a forgotten memory has nothing left to erase.
function MemoryRowActions({ item, workspaceId, busy, run, correct, forget }: RowProps) {
  const locale = useLocale();
  return (
    <div className="admin-users__row-actions">
      {item.state === "observed" ? (
        <button type="button" className="admin-panel__action-btn" disabled={busy}
          onClick={() => void run(() => memoryApi.confirm(workspaceId, item.id), MEMORY_NOTICES.confirmed)}>
          {text(locale, "Confirm", "Bestätigen")}
        </button>
      ) : null}
      {["observed", "confirmed", "contradicted"].includes(item.state) ? (
        <button type="button" className="admin-panel__action-btn" disabled={busy} aria-haspopup="dialog"
          onClick={() => correct(item)}>{text(locale, "Correct", "Korrigieren")}</button>
      ) : null}
      {item.state !== "forgotten" ? (
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--danger"
          disabled={busy} onClick={() => forget(item)}>{text(locale, "Forget", "Vergessen")}</button>
      ) : null}
    </div>
  );
}

function MemoryRow({ columns, ...props }: RowProps & { columns: string[] }) {
  const locale = useLocale();
  const { item, known, selectedId, onSelect } = props;
  const row = useRef<HTMLTableRowElement>(null);
  const selected = selectedId === item.id;
  useEffect(() => {
    if (!selected) return;
    row.current?.scrollIntoView?.({ block: "nearest" });
    row.current?.focus?.({ preventScroll: true });
  }, [selected]);
  const [memory, scope, kind, author, state] = columns;
  return (
    <tr ref={row} role="row" className="knowledge-memory__row" tabIndex={-1} aria-current={selected ? "true" : undefined}>
      <td role="cell" data-label={memory} style={{ minWidth: "min(18rem, 100%)" }}>
        <MemoryText item={item} onSelect={onSelect} />
        <KnowledgeMemoryLineage item={item} items={known} onSelect={onSelect} />
      </td>
      <td role="cell" data-label={scope}>{scopeLabel(locale, item.scope)}</td>
      <td role="cell" data-label={kind}>{classLabel(locale, item.class)}</td>
      <td role="cell" data-label={author} className="admin-panel__muted">{authorLabel(locale, item.author_class)}</td>
      <td role="cell" data-label={state}>
        <span className={`admin-panel__badge ${STATE_BADGE[item.state] ?? ""}`}>{stateLabel(locale, item.state)}</span>
      </td>
      <td role="cell">{item.may_change ? <MemoryRowActions {...props} /> : null}</td>
    </tr>
  );
}

export function MemoryTable({ items, ...rowProps }: Omit<RowProps, "item"> & { items: MemoryItem[] }) {
  const locale = useLocale();
  const columns = [text(locale, "Memory", "Erinnerung"), text(locale, "Scope", "Geltungsbereich"), text(locale, "Class", "Art"),
    text(locale, "Author", "Herkunft"), text(locale, "State", "Status")];
  return (
    <div className="admin-panel__table-wrap phase20-sources__stack">
      <table className="admin-panel__table phase20-sources__table" role="table" aria-label={text(locale, "Memories", "Erinnerungen")}>
        <thead role="rowgroup">
          <tr role="row">
            {columns.map((label) => <th key={label} role="columnheader" scope="col">{label}</th>)}
            <th role="columnheader" scope="col" aria-label={text(locale, "Actions", "Aktionen")} />
          </tr>
        </thead>
        <tbody role="rowgroup">
          {items.map((item) => <MemoryRow key={item.id} {...rowProps} item={item} columns={columns} />)}
        </tbody>
      </table>
    </div>
  );
}
