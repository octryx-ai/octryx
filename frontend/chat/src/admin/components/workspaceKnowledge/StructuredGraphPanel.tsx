// Build the deterministic structured graph per layer and read "Handbook vs. reality".
// No model is called: builds run in the knowledge worker; a completed source sync refreshes them.
import { useCallback, useEffect, useState } from "react";
import type { Dispatch, FormEvent, SetStateAction } from "react";
import { useLocale } from "../../../i18n/index";
import { HandbookReportView } from "./HandbookReportView";
import { STRUCTURED_LAYERS, structuredGraphApi } from "./structuredGraphApi";
import type { HandbookReport, StructuredLayer, StructuredStatus } from "./structuredGraphApi";
import { buildText, graphCopy, layerTexts, noticeText, runnerText } from "./StructuredGraphCopy";
import { toggleLayer } from "./structuredGraphModel";
import type { ProfileTarget } from "./structuredProfileModel";
import "./knowledge-packages.css";

type Filters = { parameter: string; file: string; section: string };
const NO_FILTERS: Filters = { parameter: "", file: "", section: "" };

export function StructuredGraphPanel({ workspaceId, onOpenProfile }: {
  workspaceId: string; onOpenProfile?: (target: ProfileTarget) => void;
}) {
  const [status, setStatus] = useState<StructuredStatus | null>(null);
  const [report, setReport] = useState<HandbookReport | null>(null);
  const [layers, setLayers] = useState<StructuredLayer[]>([...STRUCTURED_LAYERS]);
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async (wanted: Filters = NO_FILTERS) => {
    try {
      const [nextStatus, nextReport] = await Promise.all([
        structuredGraphApi.status(workspaceId), structuredGraphApi.report(workspaceId, wanted),
      ]);
      setStatus(nextStatus);
      setReport(nextReport);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, [workspaceId]);

  useEffect(() => { void load(); }, [load]);

  const build = async () => {
    setBusy(true);
    try {
      await structuredGraphApi.build(workspaceId, layers);
      await load(filters);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };
  const clear = () => {
    setFilters(NO_FILTERS);
    void load();
  };

  return (
    <div className="admin-panel__stack knowledge-page">
      <BuildSection status={status} failed={error !== null} layers={layers} setLayers={setLayers} busy={busy} onBuild={() => void build()}
        onRefresh={() => void load(filters)} />
      {error ? <div className="phase20-sources__callout phase20-sources__callout--problem" role="alert">{error}</div> : null}
      {report ? (
        <HandbookSection workspaceId={workspaceId} filters={filters} setFilters={setFilters} onFilter={() => void load(filters)}
          onClear={clear} report={report} onOpenProfile={onOpenProfile} />
      ) : null}
    </div>
  );
}

// The layers with their counts, the latest build and runner report; an author also chooses the layers to build.
function BuildSection({ status, failed, layers, setLayers, busy, onBuild, onRefresh }: {
  status: StructuredStatus | null;
  failed: boolean;
  layers: StructuredLayer[];
  setLayers: Dispatch<SetStateAction<StructuredLayer[]>>;
  busy: boolean;
  onBuild: () => void;
  onRefresh: () => void;
}) {
  const locale = useLocale();
  const copy = graphCopy(locale);
  // The server shows the counts to exactly those who may build.
  const mayBuild = status !== null && status.counts_visible !== false;
  const rows = status ? layerTexts(locale, status) : [];
  return (
    <section aria-label={copy.title} className="knowledge-page__block">
      {/* The page header already carries this title; the section keeps it as its accessible name. */}
      <p className="knowledge-page__text">{copy.intro}</p>
      {mayBuild ? (
        <fieldset className="knowledge-page__fieldset knowledge-page__layers">
          <legend>{copy.layers}</legend>
          {rows.map((row) => (
            <label key={row.layer} className="admin-panel__checkbox">
              <input type="checkbox" checked={layers.includes(row.layer)}
                onChange={() => setLayers((previous) => toggleLayer(previous, row.layer))} />
              <span>{row.label}: {row.text}</span>
            </label>
          ))}
        </fieldset>
      ) : null}
      <p className="knowledge-page__text" role="status">
        {status ? buildText(locale, status.builds[0]) : failed ? copy.unavailable : copy.loading}
      </p>
      {status ? <p className="knowledge-page__text">{runnerText(locale, status.runner)}</p> : null}
      {status && !mayBuild ? <p className="knowledge-page__text" data-testid="structured-graph-rights">{copy.rights}</p> : null}
      <div className="phase20-sources__actions">
        {mayBuild ? (
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary"
            disabled={busy || !layers.length} onClick={onBuild}>{copy.build}</button>
        ) : null}
        <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={onRefresh}>{copy.refresh}</button>
      </div>
    </section>
  );
}

// "Handbook vs. reality": the filters and the report, or why there is none yet.
function HandbookSection({ workspaceId, filters, setFilters, onFilter, onClear, report, onOpenProfile }: {
  workspaceId: string;
  filters: Filters;
  setFilters: (next: Filters) => void;
  onFilter: () => void;
  onClear: () => void;
  report: HandbookReport;
  onOpenProfile?: (target: ProfileTarget) => void;
}) {
  const locale = useLocale();
  const copy = graphCopy(locale);
  const notice = noticeText(locale, report);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onFilter();
  };
  return (
    <section aria-label={copy.handbook} className="knowledge-page__block">
      <h2 className="knowledge-page__title">{copy.handbook}</h2>
      {notice ? <p className="knowledge-page__text" role="status">{notice}</p> : (
        <>
          <form onSubmit={submit} className="knowledge-page__filters">
            {(["parameter", "file", "section"] as const).map((key) => (
              <label key={key} className="admin-panel__field"><span>{copy.filters[key].label}</span>
                <input className="admin-panel__input" placeholder={copy.filters[key].example}
                  value={filters[key]} onChange={(event) => setFilters({ ...filters, [key]: event.target.value })} />
              </label>
            ))}
            <button type="submit" className="admin-panel__action-btn">{copy.filter}</button>
            {Object.values(filters).some(Boolean) ? (
              <button type="button" className="admin-panel__action-btn" onClick={onClear}>{copy.clear}</button>
            ) : null}
          </form>
          <HandbookReportView report={report} workspaceId={workspaceId} onOpenProfile={onOpenProfile} />
        </>
      )}
    </section>
  );
}
