import { text, useLocale } from "../../i18n/index";
import { indexingJobs, plural } from "../../features/knowledge/knowledgeEntryModel";
import type { SourceListing } from "../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { StatusLabel } from "../../layout/StatusLabel";
import { STAGE_LABEL, STAGE_TEXT, STAGE_TONE, uploadSteps } from "./uploadProgress";
import type { IngestionStage, UploadProgress } from "./uploadProgress";

const STAGE_DE: Record<IngestionStage, [string, string]> = {
  processing: ["In Verarbeitung", "Das Dokument wird verarbeitet und ist noch nicht durchsuchbar."],
  processed: ["Wartet auf Indexierung", "Die Abschnitte warten auf die Indexierung. Das Dokument ist noch nicht durchsuchbar."],
  indexed: ["Durchsuchbar", "Die Indexierung ist abgeschlossen. Das Dokument ist durchsuchbar."],
  not_current: ["Nicht aktuell", "Diese Revision wurde ersetzt oder entfernt. Öffnen Sie das Dokument für die Revisionsübersicht."],
};
const STEP_DE = { done: "abgeschlossen", current: "läuft", waiting: "noch nicht gestartet" };
const STEP_WORD = { done: "done", current: "in progress", waiting: "not started" };

export function UploadProblem({ problem }: { problem: NonNullable<UploadProgress["problem"]> }) {
  const locale = useLocale();
  return <p className="admin-panel__note">{problem.kind === "missing"
    ? text(locale, "The uploaded revision is not listed yet.", "Die hochgeladene Revision ist noch nicht aufgeführt.")
    : text(locale, `The status could not be read: ${problem.detail}`, `Status nicht verfügbar – ${problem.detail}`)}</p>;
}

export function UploadSteps({ stage }: { stage: IngestionStage }) {
  const locale = useLocale();
  return <>
    {stage === "not_current" ? null : <ol className="phase20-sources__steps" aria-label={text(locale, "Upload status", "Upload-Status")}>
      {uploadSteps(stage).map((step, index) => <li key={step.label} data-state={step.state}>
        <span aria-hidden="true">{step.state === "done" ? "✓" : step.state === "current" ? "…" : "○"}</span> {text(locale, step.label, ["Hochgeladen", "Verarbeitet", "Indexiert"][index])}
        <span className="ds-visually-hidden">: {text(locale, STEP_WORD[step.state], STEP_DE[step.state])}</span>
      </li>)}
    </ol>}
    <p className="admin-panel__note">{text(locale, STAGE_TEXT[stage], STAGE_DE[stage][1])}</p>
  </>;
}

export function StageLabel({ stage }: { stage: IngestionStage }) {
  const locale = useLocale();
  return <StatusLabel label={text(locale, STAGE_LABEL[stage], STAGE_DE[stage][0])} tone={STAGE_TONE[stage]} />;
}

export function UploadNotice({ progress, onOpen, onCheck, onDismiss }: {
  progress: UploadProgress; onOpen: () => void; onCheck: () => void; onDismiss: () => void;
}) {
  const locale = useLocale();
  return <div className="phase20-sources__callout" data-testid="knowledge-upload-notice">
    <div role="status">
      <strong>{progress.title}</strong> · {text(locale, "revision", "Revision")} {progress.ordinal} <StageLabel stage={progress.stage} />
      <p>{text(locale, STAGE_TEXT[progress.stage], STAGE_DE[progress.stage][1])}</p>
      {progress.problem ? <UploadProblem problem={progress.problem} /> : null}
      {progress.paused ? <p>{text(locale, "Automatic checks have stopped. Check again, or ask a platform operator if this does not change.", "Die automatischen Prüfungen sind beendet. Prüfen Sie erneut oder fragen Sie den Plattformbetrieb.")}</p> : null}
    </div>
    <div className="phase20-sources__actions">
      <button type="button" className="admin-panel__action-btn" onClick={onOpen}>{text(locale, "Open document", "Dokument öffnen")}</button>
      {progress.paused ? <button type="button" className="admin-panel__action-btn" onClick={onCheck}>{text(locale, "Check again", "Erneut prüfen")}</button> : null}
      <button type="button" className="admin-panel__action-btn" onClick={onDismiss}>{text(locale, "Dismiss", "Ausblenden")}</button>
    </div>
  </div>;
}

// The listing counts indexing jobs of the whole Workspace; it does not name their documents.
export function IndexingSummary({ listing }: { listing: SourceListing }) {
  const locale = useLocale();
  const { waiting, failed } = indexingJobs(listing);
  if (!waiting && !failed) return null;
  return <div className="phase20-sources__callout" role="status" data-testid="knowledge-indexing-summary">
    {locale === "de" ? <>
      {waiting ? <p>{waiting} {waiting === 1 ? "Indexauftrag wartet" : "Indexaufträge warten"}. Betroffene Dokumente sind noch nicht vollständig durchsuchbar.</p> : null}
      {failed ? <p>{failed} {failed === 1 ? "Indexauftrag ist" : "Indexaufträge sind"} fehlgeschlagen. Prüfen Sie die Revisionen und informieren Sie den Plattformbetrieb.</p> : null}
    </> : <>
    {waiting ? <p>{plural(waiting, "indexing job is", "indexing jobs are")} waiting in this Workspace. Affected documents are not fully searchable yet.</p> : null}
    {failed ? <p><strong>{plural(failed, "indexing job", "indexing jobs")} failed.</strong> Open a document and check its
      revisions to see whether it is indexed, and ask a platform operator to look at the failed work.</p> : null}
    </>}
  </div>;
}

export function OriginFilter({ options, value, onChange }: { options: string[]; value: string; onChange: (value: string) => void }) {
  const locale = useLocale();
  if (options.length < 2) return null;
  return <select className="admin-panel__input phase20-sources__filter" aria-label={text(locale, "Origin of the loaded documents", "Herkunft der geladenen Dokumente")}
    data-testid="knowledge-origin-filter" value={value} onChange={(event) => onChange(event.target.value)}>
    <option value="">{text(locale, "All origins", "Alle Herkunftsorte")}</option>
    {options.map((option) => <option key={option} value={option}>{locale === "de" ? option.replace(/^From /, "Aus ").replace(/^Uploaded$/, "Hochgeladen") : option}</option>)}
  </select>;
}
