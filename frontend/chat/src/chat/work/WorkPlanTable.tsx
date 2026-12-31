import { text, useLocale, type Locale } from "../../i18n/index";
import { StatusLabel } from "../../layout/StatusLabel";
import type { WorkChangePlanSummary } from "./workPlanListTypes";
import { openQuestionsText, planNextStep, planStatusText, planStatusTone, planTime } from "./workPlansText";

type WorkPlanTableProps = {
  rows: WorkChangePlanSummary[];
  selectedPlanId: string | null;
  // The plan to review after the open one was decided.
  nextPlanId: string | null;
  onOpenPlan: (plan: WorkChangePlanSummary) => void;
};

const columnNames = (locale: Locale) => ({
  item: text(locale, "Work item", "Vorgang"),
  plan: "Plan",
  status: "Status",
  type: text(locale, "Type", "Art"),
  author: text(locale, "Created by", "Erstellt von"),
  updated: text(locale, "Updated", "Aktualisiert"),
  decided: text(locale, "Decided", "Entschieden"),
  detail: text(locale, "Detail", "Details"),
});

function PlanState({ row, isNext, locale }: { row: WorkChangePlanSummary; isNext: boolean; locale: Locale }) {
  const nextStep = planNextStep(locale, row.status);
  return (
    <span className="work-plan-list__state">
      <span className="work-plan-list__badges">
        <StatusLabel label={planStatusText(locale, row.status)} tone={planStatusTone(row.status)} />
        {isNext ? <span className="work-badge work-badge--attention">{text(locale, "Next to review", "Als Nächstes prüfen")}</span> : null}
      </span>
      {row.open_questions_count > 0 ? (
        <span className="work-plan-list__meta">{openQuestionsText(locale, row.open_questions_count)}</span>
      ) : null}
      {nextStep ? <span className="work-plan-list__next">{nextStep}</span> : null}
    </span>
  );
}

export function WorkPlanTable({ rows, selectedPlanId, nextPlanId, onOpenPlan }: WorkPlanTableProps) {
  const locale = useLocale();
  const names = columnNames(locale);
  return (
    <div className="work-table-wrap">
      <table className="work-table work-cards work-plan-list__table" aria-label={text(locale, "Change Plans", "Änderungspläne")}>
        <thead>
          <tr>{Object.entries(names).map(([key, name]) => <th key={key} scope="col">{name}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className={row.id === selectedPlanId ? "is-selected" : undefined}
              aria-selected={row.id === selectedPlanId}>
              <td data-label={names.item}>
                <strong>{row.work_item.source_key}</strong>
                <span>{row.work_item.title}</span>
              </td>
              <td data-label={names.plan}>
                <strong>v{row.version}</strong>
                <span className="work-plan-list__plan-title">{row.title}</span>
              </td>
              <td data-label={names.status}><PlanState row={row} isNext={row.id === nextPlanId} locale={locale} /></td>
              <td data-label={names.type}>
                {row.plan_type ? row.plan_type.replaceAll("_", " ") : text(locale, "Not recorded", "Nicht erfasst")}
              </td>
              <td data-label={names.author}>{row.created_by_name || text(locale, "Unknown user", "Unbekannte Person")}</td>
              <td data-label={names.updated}>{planTime(locale, row.updated_at || row.created_at)}</td>
              <td data-label={names.decided}>
                {row.decided_at ? planTime(locale, row.decided_at) : text(locale, "Not decided", "Nicht entschieden")}
              </td>
              <td data-label={names.detail}>
                <button type="button" className="work-table__detail" data-plan-id={row.id} onClick={() => onOpenPlan(row)}
                  aria-label={text(locale,
                    `Open ${row.work_item.source_key} plan version ${row.version}, ${planStatusText(locale, row.status)}`,
                    `${row.work_item.source_key}: Planversion ${row.version} öffnen, ${planStatusText(locale, row.status)}`)}>
                  {text(locale, "Open", "Öffnen")}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
