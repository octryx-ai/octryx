import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { ProjectOption } from "../../../chatOptionTypes";
import { splitProducts } from "../../../features/workspaceKnowledge/workspaceKnowledgeRequest";
import { workspaceKnowledgeApi } from "../../../features/workspaceKnowledge/workspaceKnowledgeApi";
import type { BindingsOverview, KnowledgeBinding } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { AdminHeaderActions } from "../../../features/navigation/AdminHeaderSlot";
import { useLocale } from "../../../i18n/index";
import { EmptyLine } from "../../../layout/EmptyLine";
import { BindingAddPanel } from "./KnowledgeBindingsAddPanel";
import type { BindingForm } from "./KnowledgeBindingsAddPanel";
import { bindingsCopy, boundMessage, revokedMessage } from "./KnowledgeBindingsCopy";
import type { BindingMessage } from "./KnowledgeBindingsCopy";
import { BindingTable, IneffectiveBindings } from "./KnowledgeBindingsTable";
import { KnowledgeNotice, LoadProblem } from "./KnowledgeNotice";
import "./knowledge-packages.css";

const EMPTY_FORM: BindingForm = { sourceId: "", products: "", reason: "" };

// The overview, the last message and the busy flag; `run` answers with the new overview or keeps the old one.
function useBindings(workspaceId: string) {
  const [overview, setOverview] = useState<BindingsOverview | null>(null);
  const [message, setMessage] = useState<BindingMessage | null>(null);
  const [busy, setBusy] = useState(false);

  const run = useCallback(async (action: () => Promise<BindingsOverview>, messageOf?: (next: BindingsOverview) => BindingMessage) => {
    setBusy(true);
    try {
      const next = await action();
      setOverview(next);
      setMessage(messageOf ? messageOf(next) : null);
    } catch (err) {
      const problem = err instanceof Error ? err.message : String(err);
      setMessage({ error: true, text: () => problem });
    } finally {
      setBusy(false);
    }
  }, []);
  const load = useCallback(() => run(() => workspaceKnowledgeApi.bindings(workspaceId)), [run, workspaceId]);

  useEffect(() => {
    void load();
  }, [load]);

  return { overview, message, setMessage, busy, run, load };
}

// Which other Workspaces this Workspace reads (a shared library, the main brain), and who reads this one.
// Nothing is copied: each Workspace stays its own database, and search, changes and code impact read across.
// The rules of a binding are in the page help (help/knowledge/knowledgeBindings.md).
export function KnowledgeBindingsPanel({ workspaceId, projects }: { workspaceId: string; projects: ProjectOption[] }) {
  const locale = useLocale();
  const copy = bindingsCopy(locale);
  const { overview, message, setMessage, busy, run, load } = useBindings(workspaceId);
  const [form, setForm] = useState<BindingForm>(EMPTY_FORM);
  const [adding, setAdding] = useState(false);
  const notice = message ? { error: message.error, text: message.text(locale) } : null;

  if (!overview) {
    if (!notice) return <div className="admin-panel__hint" role="status">{copy.loading}</div>;
    return <LoadProblem notice={notice} busy={busy} onRetry={() => void load()} />;
  }

  const bound = new Set(overview.reads_from.filter((item) => item.state === "active").map((item) => item.workspace_id));
  const candidates = projects.filter((project) => project.id !== workspaceId && !bound.has(project.id));
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const { sourceId, products, reason } = form;
    if (!sourceId) return;
    void run(async () => {
      const next = await workspaceKnowledgeApi.bind(workspaceId, {
        source_workspace_id: sourceId, products: splitProducts(products), reason: reason.trim(),
      });
      setForm(EMPTY_FORM);
      setAdding(false);
      return next;
    }, (next) => boundMessage(next, sourceId));
  };
  const revoke = (binding: KnowledgeBinding) => void run(() => workspaceKnowledgeApi.unbind(workspaceId, binding.id),
    () => revokedMessage(binding.workspace_name || binding.workspace_id));
  const open = () => { setMessage(null); setAdding(true); };

  return (
    <div className="admin-panel__stack knowledge-page">
      {overview.may_author ? (
        <AdminHeaderActions>
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" onClick={open}
            data-testid="bindings-add">{copy.add}</button>
        </AdminHeaderActions>
      ) : <p className="knowledge-page__text" data-testid="bindings-rights">{copy.rights}</p>}
      {notice && !adding ? <KnowledgeNotice notice={notice} /> : null}
      <ReadsFromSection overview={overview} busy={busy} onRevoke={revoke} />
      <ReadBySection overview={overview} busy={busy} onRevoke={revoke} />

      {adding && overview.may_author ? (
        <BindingAddPanel candidates={candidates} notice={notice} busy={busy} form={form} onForm={setForm}
          onSubmit={submit} onClose={() => setAdding(false)} />
      ) : null}
    </div>
  );
}

type SectionProps = { overview: BindingsOverview; busy: boolean; onRevoke: (binding: KnowledgeBinding) => void };

function ReadsFromSection({ overview, busy, onRevoke }: SectionProps) {
  const copy = bindingsCopy(useLocale());
  const rows = overview.reads_from;
  return (
    <div className="user-edit-panel__section">
      <div className="user-edit-panel__section-label">{copy.readsFrom(rows.length)}</div>
      <IneffectiveBindings rows={rows} direction="reads_from" workspaceId={overview.workspace_id} />
      {rows.length ? (
        <BindingTable caption={copy.readsFromCaption} rows={rows} direction="reads_from" busy={busy}
          canRevoke={overview.may_author} onRevoke={onRevoke} />
      ) : <EmptyLine text={copy.readsFromEmpty} testId="bindings-empty" />}
    </div>
  );
}

function ReadBySection({ overview, busy, onRevoke }: SectionProps) {
  const copy = bindingsCopy(useLocale());
  const rows = overview.read_by;
  return (
    <div className="user-edit-panel__section">
      <div className="user-edit-panel__section-label">{copy.readBy(rows.length)}</div>
      <IneffectiveBindings rows={rows} direction="read_by" workspaceId={overview.workspace_id} />
      {rows.length ? (
        <BindingTable caption={copy.readByCaption} rows={rows} direction="read_by" busy={busy}
          canRevoke={overview.may_author} onRevoke={onRevoke} />
      ) : <EmptyLine text={copy.readByEmpty} testId="bindings-read-by-empty" />}
    </div>
  );
}
