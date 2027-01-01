import { useId } from "react";
import type { FormEvent } from "react";
import { versionsOf, type ProductVersions } from "../../../features/workspaceKnowledge/productVersions";
import { text, useLocale } from "../../../i18n/index";
import type { EnteredScope, ScopeNote } from "./changesScope";

export type ChangesFields = { product: string; fromVersion: string; toVersion: string; query: string; changesOnly: boolean };
export type ChangesSetters = {
  enter: (next: EnteredScope) => void;
  setQuery: (value: string) => void;
  setChangesOnly: (value: boolean) => void;
};

export function KnowledgeChangesForm({ fields, products, note, busy, complete, setters, onOpenSources, onRun }: {
  fields: ChangesFields; products: ProductVersions; note: ScopeNote | null; busy: boolean; complete: boolean;
  setters: ChangesSetters; onOpenSources: () => void; onRun: (event: FormEvent) => void;
}) {
  const locale = useLocale();
  const id = useId();
  return (
    <form className="user-edit-panel__section" onSubmit={onRun}>
      <div className="user-edit-panel__section-label">
        {text(locale, "What changed between two versions", "Was sich zwischen zwei Versionen geändert hat")}
      </div>
      {/* Before the fields and their button: it says what is suggested, or why nothing can be compared yet. */}
      {note ? <div className="admin-panel__hint knowledge-changes__scope" role="status" data-testid="changes-scope">
        <span>{note.text}{" "}</span>
        {note.openSources ? (
          <button type="button" className="admin-panel__action-btn" onClick={onOpenSources}>
            {text(locale, "Open Sources", "Quellen öffnen")}
          </button>
        ) : null}
      </div> : null}
      <div className="phase20-sources__fields">
        <label className="admin-panel__field"><span>{text(locale, "Product", "Produkt")}</span>
          <input className="admin-panel__input" list={`${id}-products`} value={fields.product}
            onChange={(event) => setters.enter({ product: event.target.value })} />
        </label>
        <label className="admin-panel__field"><span>{text(locale, "From version (optional)", "Von Version (optional)")}</span>
          <input className="admin-panel__input" list={`${id}-versions`} value={fields.fromVersion}
            onChange={(event) => setters.enter({ from: event.target.value })} />
        </label>
        <label className="admin-panel__field"><span>{text(locale, "To version", "Bis Version")}</span>
          <input className="admin-panel__input" list={`${id}-versions`} value={fields.toVersion}
            onChange={(event) => setters.enter({ to: event.target.value })} />
        </label>
        <label className="admin-panel__field"><span>{text(locale, "Topic (optional)", "Thema (optional)")}</span>
          <input className="admin-panel__input" placeholder={text(locale, "e.g. Jackson", "z. B. Jackson")} value={fields.query}
            onChange={(event) => setters.setQuery(event.target.value)} />
        </label>
        <button type="submit" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={busy || !complete}>
          {text(locale, "Show changes", "Änderungen anzeigen")}
        </button>
      </div>
      <datalist id={`${id}-products`}>{Object.keys(products).sort().map((name) => <option key={name} value={name} />)}</datalist>
      <datalist id={`${id}-versions`}>
        {versionsOf(products, fields.product.trim()).map((version) => <option key={version} value={version} />)}
      </datalist>
      <label className="admin-panel__checkbox knowledge-changes__only">
        <input type="checkbox" checked={fields.changesOnly} onChange={(event) => setters.setChangesOnly(event.target.checked)} />
        {text(locale, "Only typed change records", "Nur typisierte Änderungen")}
      </label>
    </form>
  );
}
