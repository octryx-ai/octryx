import { text, useLocale } from "../../../i18n/index";
import { graphErrorText } from "./entityGraphErrors";
import { graphDestination, type GraphNotice } from "./entityGraphPresentation";

type Props = {
  error: string;
  detailError: string;
  loading: boolean;
  notice: GraphNotice | null;
  payloadState: string;
  projectId: string;
  onRetry: () => void;
  onRetryDetail: () => void;
  onReset: () => void;
  onShowList?: () => void;
};

function RetryGraph({ onRetry }: { onRetry: () => void }) {
  return <button type="button" className="admin-panel__action-btn" onClick={onRetry}>
    {text(useLocale(), "Retry graph", "Graph erneut laden")}</button>;
}

function ShowList({ onShowList }: Pick<Props, "onShowList">) {
  const locale = useLocale();
  return onShowList ? <button type="button" className="admin-panel__action-btn" onClick={onShowList}>
    {text(locale, "Show relationship list", "Beziehungsliste zeigen")}</button> : null;
}

function DetailError({ message, onRetry }: { message: string; onRetry: () => void }) {
  const locale = useLocale();
  return <div className="admin-panel__error" role="alert">{graphErrorText(locale, message)}
    <button type="button" className="admin-panel__action-btn" onClick={(event) => {
      // Retrying removes this button. Keep keyboard focus inside the graph stage.
      event.currentTarget.closest(".entity-graph")?.querySelector<HTMLElement>(".entity-graph__detail-title")?.focus();
      onRetry();
    }}>{text(locale, "Retry details", "Details erneut laden")}</button>
  </div>;
}

function Notice({ notice, payloadState, projectId, onRetry, onReset, onShowList }:
  Pick<Props, "payloadState" | "projectId" | "onRetry" | "onReset" | "onShowList"> & { notice: GraphNotice }) {
  const locale = useLocale();
  return <section className="kg-state" role="status">
    <h3 className="kg-state__title">{notice.title}</h3><p className="kg-state__text">{notice.text}</p>
    <div className="kg-state__actions">
      {notice.reset ? <button type="button" className="admin-panel__action-btn" onClick={onReset}>
        {text(locale, "Reset search and filters", "Suche und Filter zurücksetzen")}</button> : <>
        <a className="admin-panel__action-btn" href={graphDestination(projectId, "documents")}>{text(locale, "Open Documents", "Dokumente öffnen")}</a>
        <a className="admin-panel__action-btn" href={graphDestination(projectId, "repositories")}>{text(locale, "Repository explorer", "Repository-Explorer")}</a>
      </>}
      {!["ok", "not_extracted", "no_matches"].includes(payloadState) && <>
        <RetryGraph onRetry={onRetry} /><ShowList onShowList={onShowList} /></>}
    </div>
  </section>;
}

/** The load errors, the loading state and the notice in place of the graph (empty, not configured, no matches). */
export function EntityGraphStatus({ error, detailError, loading, notice, onRetryDetail, ...rest }: Props) {
  const locale = useLocale();
  return <>
    {error ? <div className="admin-panel__error" role="alert">{graphErrorText(locale, error)}
      <RetryGraph onRetry={rest.onRetry} /><ShowList onShowList={rest.onShowList} />
    </div> : null}
    {detailError ? <DetailError message={detailError} onRetry={onRetryDetail} /> : null}
    {loading ? <div className="kg-state kg-state--loading" role="status" aria-busy="true">
      <span className="kg-state__pulse" aria-hidden="true" />
      <p className="kg-state__title">{text(locale, "Loading the graph…", "Graph wird geladen…")}</p>
    </div> : null}
    {notice && !loading ? <Notice {...rest} notice={notice} /> : null}
  </>;
}

export function IncompleteNote({ note, onRetry }: { note: string; onRetry: () => void }) {
  return note ? <p className="kg-bar__note" role="status">{note}{" "}<RetryGraph onRetry={onRetry} /></p> : null;
}
