import type { FormEvent } from "react";
import type { ProjectOption } from "../../../chatOptionTypes";
import { useLocale } from "../../../i18n/index";
import { FormSection } from "../../../layout/FormSection";
import { SidePanel } from "../../../layout/SidePanel";
import { bindingsCopy } from "./KnowledgeBindingsCopy";
import { KnowledgeNotice } from "./KnowledgeNotice";
import type { Notice } from "./KnowledgeNotice";

export type BindingForm = { sourceId: string; products: string; reason: string };

// "Read another Workspace": the source Workspace, optional products and a reason; Bind submits the form.
export function BindingAddPanel({ candidates, notice, busy, form, onForm, onSubmit, onClose }: {
  candidates: ProjectOption[];
  notice: Notice | null;
  busy: boolean;
  form: BindingForm;
  onForm: (next: BindingForm) => void;
  onSubmit: (event: FormEvent) => void;
  onClose: () => void;
}) {
  const locale = useLocale();
  const copy = bindingsCopy(locale).form;
  return (
    <SidePanel title={bindingsCopy(locale).add} onClose={onClose} testId="bindings-add-panel"
      footer={(
        <>
          <button type="button" className="admin-panel__action-btn" onClick={onClose}>{copy.cancel}</button>
          <button type="submit" form="knowledge-binding-form" className="admin-panel__action-btn admin-panel__action-btn--primary"
            disabled={busy || !form.sourceId}>{copy.submit}</button>
        </>
      )}>
      {notice ? <KnowledgeNotice notice={notice} /> : null}
      {candidates.length ? null : <p className="admin-panel__note">{copy.none}</p>}
      <form id="knowledge-binding-form" onSubmit={onSubmit}>
        <FormSection title={copy.section}>
          <label className="admin-panel__field"><span>{copy.source}</span>
            <select className="admin-panel__input" value={form.sourceId} onChange={(event) => onForm({ ...form, sourceId: event.target.value })}>
              <option value="">{copy.choose}</option>
              {candidates.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
            </select>
          </label>
          <label className="admin-panel__field"><span>{copy.products}</span>
            <input className="admin-panel__input" placeholder={copy.productsExample} value={form.products}
              onChange={(event) => onForm({ ...form, products: event.target.value })} />
          </label>
          <label className="admin-panel__field"><span>{copy.reason}</span>
            <input className="admin-panel__input" value={form.reason} onChange={(event) => onForm({ ...form, reason: event.target.value })} />
          </label>
        </FormSection>
      </form>
    </SidePanel>
  );
}
