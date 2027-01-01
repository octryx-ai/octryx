import { useEffect, useRef } from "react";

import { text, useLocale, type Locale } from "../../i18n/index";
import { StatusLabel } from "../../layout/StatusLabel";
import { TableFrame, type TableHeading } from "../../foundry/TableFrame";
import { SeatCell } from "../../features/cost/SeatCell";
import {
  chatSessionHref, opensChat, SAMPLE_RUN_LABEL, SAMPLE_RUN_TEXT, sampleRunBadge,
} from "../../features/workflowRun/workflowRunModel";
import { costText, resultText, runName, runSeat, runTone, runWorkflowTitle, type WorkRunRow } from "./workRunsModel";
import {
  runFollowUpText, runReasonIsCut, runRepeatText, runSeatHeading, runSeatLabels, runStatusText, runStepText,
} from "./workRunsText";
import { WorkRunsTime } from "./WorkRunsTime";

type RowActions = { onOpen: (run: WorkRunRow) => void; onTokens: (run: WorkRunRow) => void };

const NUM = "work-runs__num";
const columnNames = (locale: Locale) => ({
  run: text(locale, "Run", "Lauf"),
  workflow: "Workflow",
  step: text(locale, "Step", "Schritt"),
  result: text(locale, "Result", "Ergebnis"),
  cost: text(locale, "API cost", "API-Kosten"),
  seat: runSeatHeading(locale),
  started: text(locale, "Started", "Gestartet"),
  tokens: "Tokens",
});
type ColumnNames = ReturnType<typeof columnNames>;

const headings = (names: ColumnNames): TableHeading[] => [
  { id: "run", label: names.run },
  { id: "workflow", label: names.workflow },
  { id: "step", label: names.step },
  { id: "result", label: names.result },
  { id: "cost", label: names.cost, className: NUM },
  { id: "seat", label: names.seat, className: NUM },
  { id: "started", label: names.started },
  { id: "tokens", label: names.tokens, hidden: true },
];

function RunResult({ run }: { run: WorkRunRow }) {
  const locale = useLocale();
  const shown = resultText(run);
  const followUp = runFollowUpText(locale, run);
  return (
    <>
      {run.pull_request?.url ? (
        <a href={run.pull_request.url} target="_blank" rel="noreferrer">{shown}</a>
      ) : runReasonIsCut(run) ? (
        <details className="work-runs__reason">
          <summary>{shown}</summary>
          <p>{run.stop_reason}</p>
        </details>
      ) : <span>{shown}</span>}
      {followUp ? <p className="work-runs__follow-up">{followUp}</p> : null}
    </>
  );
}

// Relative start times can coincide. Keep a short identifier visible on touch screens too.
function RunName({ run, repeated, onOpen }: { run: WorkRunRow; repeated: boolean; onOpen: RowActions["onOpen"] }) {
  const locale = useLocale();
  const detail = repeated ? runRepeatText(locale, run) : undefined;
  const detailId = `work-run-detail-${run.id}`;
  return (
    <>
      {run.session_id && opensChat(run) ? (
        <a className="work-runs__link" href={chatSessionHref(run.session_id)}
          title={detail ?? text(locale, "Open this run's details in its chat", "Details dieses Laufs in seinem Chat öffnen")}
          aria-describedby={detail ? detailId : undefined} onClick={() => onOpen(run)}>{runName(run)}</a>
      ) : <span title={detail}>{runName(run)}</span>}
      {sampleRunBadge(run) ? (
        <>
          {" "}
          <span className="work-badge work-badge--info"
            title={text(locale, SAMPLE_RUN_TEXT, "Ein Beispiellauf: ein echter Lauf aus einer anderen Installation, hier importiert.")}>
            {text(locale, SAMPLE_RUN_LABEL, "Beispiellauf")}
          </span>
        </>
      ) : null}
      {detail ? <small data-testid="run-short-id" aria-hidden="true"> · {run.id.slice(0, 8)}</small> : null}
      {detail ? <span id={detailId} className="ds-visually-hidden" data-testid="work-runs-repeat">{detail}</span> : null}
    </>
  );
}

function RunTableRow({ run, names, repeated, marked, onOpen, onTokens }: RowActions & {
  run: WorkRunRow; names: ColumnNames; repeated: boolean; marked: boolean;
}) {
  const locale = useLocale();
  const row = useRef<HTMLTableRowElement>(null);
  const step = runStepText(locale, run);
  // Coming back from a run: its row is in view.
  useEffect(() => {
    if (marked) row.current?.scrollIntoView?.({ block: "nearest" });
  }, [marked]);
  return (
    <tr ref={row} role="row" className={marked ? "is-marked" : undefined} aria-current={marked ? "true" : undefined}>
      <td role="cell" data-label={names.run}><RunName run={run} repeated={repeated} onOpen={onOpen} /></td>
      <td role="cell" data-label={names.workflow}>{runWorkflowTitle(run)}</td>
      <td role="cell" data-label={names.step}>
        <span className="work-runs__step">
          <StatusLabel label={runStatusText(locale, run)} tone={runTone(run)} />
          {step ? <span>{step}</span> : null}
        </span>
      </td>
      <td role="cell" data-label={names.result}><RunResult run={run} /></td>
      <td role="cell" data-label={names.cost} className={NUM}>{costText(run.cost)}</td>
      <td role="cell" data-label={names.seat} className={NUM}>
        <SeatCell figures={runSeat(run)} labels={runSeatLabels(locale)} empty="–" />
      </td>
      <td role="cell" data-label={names.started}><WorkRunsTime value={run.created_at} /></td>
      <td role="cell">
        <button type="button" className="ds-btn ds-btn--sm" data-testid="work-runs-tokens"
          aria-label={text(locale, `Tokens of ${runName(run)}`, `Tokens von ${runName(run)}`)} onClick={() => onTokens(run)}>
          Tokens
        </button>
      </td>
    </tr>
  );
}

export function WorkRunsTable({ runs, repeated, markedRun, onOpen, onTokens }: RowActions & {
  runs: WorkRunRow[]; repeated: Set<string>; markedRun: string;
}) {
  const locale = useLocale();
  const names = columnNames(locale);
  return (
    <div className="work-table-wrap work-runs__table-wrap">
      <TableFrame caption={text(locale, "Runs", "Läufe")} headings={headings(names)} tableClass="work-table work-runs__table"
        hiddenClass="ds-visually-hidden">
        <tbody role="rowgroup">
          {runs.map((run) => (
            <RunTableRow key={run.id} run={run} names={names} repeated={repeated.has(run.id)} marked={run.id === markedRun}
              onOpen={onOpen} onTokens={onTokens} />
          ))}
        </tbody>
      </TableFrame>
    </div>
  );
}
