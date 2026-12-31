import { ConnectorBrandIcon } from "../../../features/connectors/ConnectorBrandIcon";
import type { IntakeSource, IntakeSummary } from "../../../features/work/intake/workIntakeTypes";
import { useFlowText } from "../flows/flowText";
import { connectionLabel, gapSource, knowledgeLabel, workLabel, workSourcesSummary } from "./workIntakeModel";

export type WorkIntakeActions = {
  onOpenConnectors: () => void;
  onSetUp: (sourceKind: string) => void;
  onEdit: (intake: IntakeSummary) => void;
  onPreview: (intake: IntakeSummary) => void;
};

// Every source of the Workspace: its connection, and whether it flows into Knowledge and Work.
export function IntakeSourcesCard({ sources, workspaceName, actions }: {
  sources: IntakeSource[]; workspaceName: string; actions: WorkIntakeActions;
}) {
  const { locale, t } = useFlowText();
  return (
    <section className="admin-panel__card">
      <div className="admin-panel__section-header">
        <span>{t("Sources of", "Quellen von")} {workspaceName}</span>
        <span className="work-badge work-badge--neutral">{workSourcesSummary(sources, locale)}</span>
      </div>
      <div className="work-intake__overview" role="table" aria-label={t("Sources", "Quellen")}>
        <div className="work-intake__row work-intake__row--head" role="row">
          <span role="columnheader">{t("Source", "Quelle")}</span><span role="columnheader">{t("Connection", "Verbindung")}</span>
          <span role="columnheader">{t("In Knowledge", "Im Wissen")}</span><span role="columnheader">{t("In Work", "Im Arbeitsbereich")}</span><span />
        </div>
        {sources.map((source) => (
          <SourceRow key={source.kind} source={source} actions={actions} />
        ))}
      </div>
    </section>
  );
}

// The connected source that reaches Knowledge but not Work yet, with the way to set it up.
export function IntakeGapNotice({ sources, actions }: { sources: IntakeSource[]; actions: WorkIntakeActions }) {
  const { t } = useFlowText();
  const gap = gapSource(sources);
  if (!gap) return null;
  return (
    <div className="work-gap" role="status">
      {gap.label} {t("is connected and synced into Knowledge, but nothing flows into Work yet.",
        "ist mit dem Wissen synchronisiert. Bisher gelangen keine Einträge in den Arbeitsbereich.")}{" "}
      <button type="button" className="work-link" onClick={() => actions.onSetUp(gap.kind)}>
        {t(`Set up ${gap.label} intake`, `Eingang für ${gap.label} einrichten`)}
      </button>
    </div>
  );
}

function SourceRow({ source, actions }: { source: IntakeSource; actions: WorkIntakeActions }) {
  const { locale, t } = useFlowText();
  const connection = source.connections.length
    ? <><span className="work-intake__ok">✓</span> {source.connections.map((entry) => connectionLabel(entry, locale)).join(", ")}</>
    : <span className="work-intake__no">✗ {t("not connected", "nicht verbunden")}</span>;
  const knowledge = knowledgeLabel(source, locale);
  let work: JSX.Element;
  let action: JSX.Element | null = null;
  if (source.work_state === "not_a_work_source") {
    work = <span className="work-intake__off">{t("not a work source", "keine Arbeitsquelle")}</span>;
  } else if (source.work_state === "no_connection") {
    work = <span className="work-intake__off">–</span>;
    action = <button type="button" className="admin-panel__action-btn" onClick={actions.onOpenConnectors}>{t("Connect", "Verbinden")}</button>;
  } else if (source.work_state === "set_up") {
    work = <><span className="work-intake__ok">✓</span> {workLabel(source, locale)}</>;
    action = (
      <button type="button" className="admin-panel__action-btn"
        onClick={() => document.getElementById("work-intake-list")?.scrollIntoView({ behavior: "smooth" })}>
        {t("Open", "Öffnen")}
      </button>
    );
  } else {
    work = <span className="work-intake__no">✗ {t("no intake", "kein Eingang")}</span>;
    action = (
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary"
        onClick={() => actions.onSetUp(source.kind)}>
        {t("Set up intake", "Eingang einrichten")}
      </button>
    );
  }
  return (
    <div className="work-intake__row" role="row" data-testid={`intake-source-${source.kind}`}>
      <span className="work-intake__source" role="cell">
        <ConnectorBrandIcon kind={source.kind} label={source.label} />
        <b>{source.label}</b>
      </span>
      <span role="cell">{connection}</span>
      <span role="cell">{knowledge ? <><span className="work-intake__ok">✓</span> {knowledge}</> : <span className="work-intake__off">–</span>}</span>
      <span role="cell">{work}</span>
      <span role="cell">{action}</span>
    </div>
  );
}
