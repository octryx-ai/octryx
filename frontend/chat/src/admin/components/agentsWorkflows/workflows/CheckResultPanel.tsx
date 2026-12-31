// One check result: why the turn was held (the blocking failure first), and the way to its session and to the
// workflow definition where the check is changed.
import { chatSessionHref } from "../../../../features/workflowRun/workflowRunModel";
import { formatLocaleDateTime, localTimeZone, useLocale } from "../../../../i18n/index";
import { SidePanel } from "../../../../layout/SidePanel";
import { flowEditorHref } from "../../../editorLinks";
import { Badge } from "../awBadges";
import type { BadgeKind } from "../badgeLabels";
import { orderedOutcomes } from "./checkResultsModel";
import { checkStateKind } from "./checkStateKind";
import { checkTypeText, checkWords, outcomeText } from "./checksText";
import { checkStateLabel, runtimeLabel, type CheckOutcome, type CheckResultRow } from "./workflowsModel";

const outcomeKind = (check: CheckOutcome): BadgeKind =>
  (check.outcome === "passed" ? "active" : check.outcome !== "failed" ? "neutral" : check.blocking ? "danger" : "attention");

function OutcomeItem({ check }: { check: CheckOutcome }) {
  const locale = useLocale();
  const words = checkWords(locale);
  const type = checkTypeText(locale, check.type);
  const failed = check.outcome === "failed";
  return (
    <li className="aw-check-outcome">
      <div className="aw-between">
        <strong>{check.description || type}</strong>
        <Badge kind={outcomeKind(check)}>{outcomeText(locale, check.outcome)}</Badge>
      </div>
      <div className="aw-sub">{`${type} · ${check.blocking ? words.blocking : words.advisory}`}</div>
      {check.detail || failed ? <p>{check.detail || words.noReason}</p> : null}
    </li>
  );
}

type CheckResultPanelProps = {
  row: CheckResultRow;
  workflowId: string | null;
  // False while the workflow list is missing: then nothing can be said about the workflow itself.
  linksKnown: boolean;
  onWorkflows: () => void;
  onClose: () => void;
};

export function CheckResultPanel({ row, workflowId, linksKnown, onWorkflows, onClose }: CheckResultPanelProps) {
  const locale = useLocale();
  const words = checkWords(locale);
  const outcomes = orderedOutcomes(row);
  const state = checkStateLabel(row.state, locale);
  return (
    <SidePanel title={words.panelTitle(state)} subtitle={row.workflowKey} onClose={onClose}
      testId="check-result-panel"
      footer={(
        <>
          {row.sessionId ? <a className="admin-panel__action-btn" href={chatSessionHref(row.sessionId)}>{words.openSession}</a> : null}
          {workflowId ? (
            <a className="admin-panel__action-btn admin-panel__action-btn--primary" href={flowEditorHref(workflowId)}>{words.openDefinition}</a>
          ) : <button type="button" className="admin-panel__action-btn" onClick={onWorkflows}>{words.allWorkflows}</button>}
        </>
      )}>
      <div className="aw-check-result">
        <dl className="aw-kv">
          <dt>{words.result}</dt><dd><Badge kind={checkStateKind(row.state)}>{state}</Badge></dd>
          <dt>{words.when}</dt><dd>{formatLocaleDateTime(locale, row.createdAt, localTimeZone())}</dd>
          <dt>{words.runtime}</dt><dd>{runtimeLabel(row.runtime)}</dd>
          <dt>{words.session}</dt><dd className="aw-mono">{row.sessionId ?? words.notRecorded}</dd>
        </dl>
        {outcomes.length ? (
          <ul className="aw-check-outcomes" aria-label={words.checks}>
            {outcomes.map((check, index) => <OutcomeItem key={`${check.type}-${index}`} check={check} />)}
          </ul>
        ) : <p className="admin-panel__hint">{words.noChecks}</p>}
        {workflowId ? null : <p className="admin-panel__hint">{linksKnown ? words.noWorkflow : words.linksUnavailable}</p>}
      </div>
    </SidePanel>
  );
}
