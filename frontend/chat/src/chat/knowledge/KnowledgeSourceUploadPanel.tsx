import { text, useLocale } from "../../i18n/index";
import { useId, useState } from "react";
import type { FormEvent } from "react";
import { SidePanel } from "../../layout/SidePanel";
import { workspaceKnowledgeApi } from "../../features/workspaceKnowledge/workspaceKnowledgeApi";
import type { UploadResult } from "../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { KnowledgeFileField, KnowledgeUploadGuide } from "../../features/workspaceKnowledge/KnowledgeUploadFields";
import { declaredUploadFile, sourceKeyOf } from "../../features/workspaceKnowledge/knowledgeUploadPolicy";
import type { ChosenUpload } from "../../features/workspaceKnowledge/knowledgeUploadPolicy";
import { UploadProblem, UploadSteps } from "./KnowledgeIngestionStatus";
import { stageOfUpload } from "./uploadProgress";
import type { UploadProgress } from "./uploadProgress";

function UploadOutcome({ result, progress }: { result: UploadResult; progress: UploadProgress | null }) {
  const locale = useLocale();
  const followed = progress && progress.revisionId === result.revision_id ? progress : null;
  return <div role="status">
    {result.created ? <p>{text(locale, `Revision ${result.revision_ordinal} uploaded.`, `Revision ${result.revision_ordinal} hochgeladen.`)}</p>
      : <p>{text(locale, `Revision ${result.revision_ordinal} already holds these exact bytes, so no new revision was created.`,
        `Revision ${result.revision_ordinal} enthält bereits dieselben Daten. Es wurde keine neue Revision erstellt.`)}</p>}
    <UploadSteps stage={followed?.stage ?? stageOfUpload(result)} />
    {followed?.problem ? <UploadProblem problem={followed.problem} /> : null}
  </div>;
}

type UploadFields = { title: string; sourceKey: string; products: string; version: string };
const NO_FIELDS: UploadFields = { title: "", sourceKey: "", products: "", version: "" };

function uploadBody(chosen: ChosenUpload, shownTitle: string, { sourceKey, products, version }: UploadFields): FormData {
  const body = new FormData();
  body.append("file", declaredUploadFile(chosen));
  body.append("source_key", sourceKey.trim() || sourceKeyOf(chosen.file.name));
  body.append("display_title", shownTitle);
  if (products.trim()) body.append("products", products.trim());
  if (products.trim() && version.trim()) body.append("version", version.trim());
  return body;
}

function UploadFieldInputs({ fields, onField }: { fields: UploadFields; onField: (next: Partial<UploadFields>) => void }) {
  const locale = useLocale();
  const { title, sourceKey, products, version } = fields;
  return <>
    <label className="admin-panel__field">{text(locale, "Title (optional)", "Titel (optional)")}<input className="admin-panel__input" value={title} maxLength={300}
      placeholder={text(locale, "Defaults to the file name", "Standardmässig der Dateiname")} onChange={(event) => onField({ title: event.target.value })} /></label>
    <details><summary>{text(locale, "Version and source options", "Version und Quellenoptionen")}</summary>
      <label>{text(locale, "Source key (optional)", "Quellenschlüssel (optional)")}<input className="admin-panel__input" value={sourceKey} maxLength={200}
        onChange={(event) => onField({ sourceKey: event.target.value })} /></label>
      <p className="admin-panel__note">{text(locale, "Reuse a source key to add a new revision of an existing document.", "Verwenden Sie denselben Quellenschlüssel, um eine neue Revision eines Dokuments hinzuzufügen.")}</p>
      <label>{text(locale, "Products (optional)", "Produkte (optional)")}<input className="admin-panel__input" value={products} maxLength={500}
        onChange={(event) => onField({ products: event.target.value })} /></label>
      <label>{text(locale, "Version (requires products)", "Version (erfordert Produkte)")}<input className="admin-panel__input" value={version} maxLength={40}
        disabled={!products.trim()} onChange={(event) => onField({ version: event.target.value })} /></label>
    </details>
  </>;
}

export function KnowledgeSourceUploadPanel({ workspaceId, progress = null, onUploaded, onClose }: {
  workspaceId: string; progress?: UploadProgress | null;
  onUploaded: (result: UploadResult, title: string) => void; onClose: () => void;
}) {
  const locale = useLocale();
  const id = useId();
  const [chosen, setChosen] = useState<ChosenUpload | null>(null);
  const [fields, setFields] = useState(NO_FIELDS);
  const [result, setResult] = useState<UploadResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const close = () => {
    if (busy) return;
    if (!dirty || window.confirm(text(locale, "Discard this document upload and its unsaved fields?", "Upload und ungespeicherte Eingaben verwerfen?"))) onClose();
  };
  const upload = async (event: FormEvent) => {
    event.preventDefault();
    if (!chosen || busy || result) return;
    const shownTitle = fields.title.trim() || chosen.file.name;
    const body = uploadBody(chosen, shownTitle, fields);
    setBusy(true); setError(null); setResult(null);
    try {
      const accepted = await workspaceKnowledgeApi.upload(workspaceId, body);
      setResult(accepted); setDirty(false); onUploaded(accepted, shownTitle);
    }
    catch (failure) { setError(failure instanceof Error ? failure.message : String(failure)); }
    finally { setBusy(false); }
  };
  // The shared side panel over the dimmed list, Cancel and the primary bottom right, like every other
  // create flow. After an upload the panel stays open with the result.
  return <SidePanel title={text(locale, "Add document", "Dokument hinzufügen")} subtitle={text(locale, "Knowledge · Documents", "Wissen · Dokumente")} onClose={close} testId="knowledge-upload-panel"
    footer={<>
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={close}>{result ? text(locale, "Done", "Fertig") : text(locale, "Cancel", "Abbrechen")}</button>
      <button type="submit" form={`${id}-form`} className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={!chosen || busy || Boolean(result)}>
        {busy ? text(locale, "Uploading…", "Wird hochgeladen…") : text(locale, "Upload document", "Dokument hochladen")}</button>
    </>}>
    <form id={`${id}-form`} className="knowledge-upload-drawer__form" onSubmit={(event) => void upload(event)}
      onChange={() => { setDirty(true); setResult(null); }}>
      <fieldset disabled={busy}>
        <legend className="knowledge-upload-drawer__legend">{text(locale, "Document and source options", "Dokument und Quellenoptionen")}</legend>
        <KnowledgeFileField id={`${id}-file`} chosen={chosen} onChange={(next) => { setChosen(next); setResult(null); setError(null); }} />
        <KnowledgeUploadGuide id={`${id}-file`} chosen={chosen} />
        <UploadFieldInputs fields={fields} onField={(next) => setFields((current) => ({ ...current, ...next }))} />
      </fieldset>
      {error ? <p role="alert">{error} {text(locale, "Your entries are kept: try again or choose another file.",
        "Ihre Eingaben bleiben erhalten. Versuchen Sie es erneut oder wählen Sie eine andere Datei.")}</p> : null}
      {result ? <UploadOutcome result={result} progress={progress} /> : null}
    </form>
  </SidePanel>;
}
