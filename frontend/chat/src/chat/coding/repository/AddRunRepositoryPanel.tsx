import { useId } from "react";

import { text, useLocale } from "../../../i18n/index";
import { InstalledConnectorsNotice } from "../../../features/connectors/InstalledConnectorsNotice";
import { SidePanel } from "../../../layout/SidePanel";
import { repoText } from "./repositoriesGerman";
import { RIGHTS, connectionLabel, detectionText } from "./runRepositoryModel";
import { useRunRepositoryForm, type RunRepositoryForm } from "./useRunRepositoryForm";

// Work › Repositories › "Add a repository for runs" (alpha): the connection, owner/name, base branch, an
// optional check of what the repository holds (its apps), the test command and the rights a run has. Before, a run
// repository came only from a Knowledge source or an admin form that needed a server path.
export function AddRunRepositoryPanel({ workspaceId, onClose, onAdded, knowledgeHref }: {
  workspaceId: string; onClose: () => void; onAdded: () => void; knowledgeHref: string;
}) {
  const locale = useLocale();
  const id = useId();
  const form = useRunRepositoryForm(workspaceId, onAdded);
  const { connections, found, busy, error } = form;
  const noConnection = form.installed.status === "ready" && connections !== null && !connections.length;
  return <SidePanel title={repoText(locale, "Add a repository for runs")} subtitle={repoText(locale, "Work · Repositories")} onClose={onClose}
    testId="run-repository-panel"
    footer={<>
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={onClose}>{repoText(locale, "Cancel")}</button>
      <button type="submit" form={`${id}-form`} className="admin-panel__action-btn admin-panel__action-btn--primary"
        disabled={busy || !form.ready || found?.exists === false} data-testid="run-repository-add">
        {repoText(locale, busy ? "Adding…" : "Add repository")}</button>
    </>}>
    {noConnection ? <p className="admin-panel__note" role="status" data-testid="run-repository-no-connection">
      {repoText(locale, "This Workspace has no code connection yet. An admin adds one in Admin › Connections and makes it available here.")}
    </p> : null}
    <InstalledConnectorsNotice installed={form.installed} />
    <form id={`${id}-form`} className="knowledge-upload-drawer__form" onSubmit={(event) => void form.submit(event)}>
      <RepositoryFields form={form} disabled={busy || noConnection || connections === null} />
      <RightsFields form={form} disabled={busy || noConnection} />
      {error ? <p role="alert" data-testid="run-repository-error">{repoText(locale, error)}</p> : null}
      <p className="admin-panel__note">
        {text(locale, "For Knowledge search only, ", "Nur für die Wissenssuche: ")}
        <a href={knowledgeHref}>{text(locale, "add a Knowledge source", "Wissensquelle hinzufügen")}</a>
        {text(locale, " instead.", ".")}
      </p>
    </form>
  </SidePanel>;
}

function RepositoryFields({ form, disabled }: { form: RunRepositoryForm; disabled: boolean }) {
  const locale = useLocale();
  const { found } = form;
  return (
    <fieldset disabled={disabled}>
      <legend className="knowledge-upload-drawer__legend">{repoText(locale, "Repository")}</legend>
      <label className="admin-panel__field">{repoText(locale, "Connection")}
        <select className="admin-panel__input" value={form.connectionId} data-testid="run-repository-connection"
          onChange={(event) => form.changeConnection(event.target.value)}>
          {(form.connections ?? []).map((row) => <option key={row.id} value={row.id}>{connectionLabel(row)}</option>)}
        </select></label>
      <label className="admin-panel__field">{repoText(locale, "Repository (owner/name)")}
        <input className="admin-panel__input" value={form.repository} maxLength={300} placeholder="demo-org/demo-shop"
          data-testid="run-repository-name" onChange={(event) => form.changeRepository(event.target.value)} /></label>
      {form.repository && form.problem ? <p className="admin-panel__note" role="alert">{repoText(locale, form.problem)}</p> : null}
      <label className="admin-panel__field">{repoText(locale, "Base branch")}
        <input className="admin-panel__input" value={form.branch} maxLength={200} data-testid="run-repository-branch"
          onChange={(event) => form.changeBranch(event.target.value)} /></label>
      <p className="work-area__actions">
        <button type="button" className="admin-panel__action-btn" disabled={form.busy || !form.ready}
          data-testid="run-repository-check" onClick={() => void form.check()}>{repoText(locale, "Check repository")}</button>
      </p>
      {found ? <p className="admin-panel__note" role="status" data-testid="run-repository-found">{detectionText(found, locale)}</p> : null}
      <label className="admin-panel__field">{repoText(locale, "Test command (optional)")}
        <input className="admin-panel__input" value={form.test} maxLength={500} placeholder="npm test"
          data-testid="run-repository-test" onChange={(event) => form.setTest(event.target.value)} /></label>
      <p className="admin-panel__note">{repoText(locale, "An app's .octryx/environment.json, when there is one, names its own commands.")}</p>
    </fieldset>
  );
}

function RightsFields({ form, disabled }: { form: RunRepositoryForm; disabled: boolean }) {
  const locale = useLocale();
  const { rights, setRights } = form;
  return (
    <fieldset disabled={disabled}>
      <legend className="knowledge-upload-drawer__legend">{repoText(locale, "What a run may do here")}</legend>
      {RIGHTS.map((right) => <label key={right.key} className="admin-panel__checkbox" title={repoText(locale, right.hint)}>
        <input type="checkbox" checked={rights[right.key]} data-testid={`run-repository-right-${right.key}`}
          onChange={(event) => setRights({ ...rights, [right.key]: event.target.checked })} /> {repoText(locale, right.label)}
      </label>)}
    </fieldset>
  );
}
