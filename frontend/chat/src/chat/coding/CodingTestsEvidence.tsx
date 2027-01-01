import type { CodingValidationEvidence, WorkCodingObservability } from "./codingTypes";
import { text, useLocale, type Locale } from "../../i18n/index";
import { detailText } from "./codingDetailGerman";
import { statusText, toolCallsText, validationText } from "./codingDetailText";
import { readRecordList, validationTone } from "./codingEvidenceModel";
import type { WorkChangePlan } from "../work/workChangePlanTypes";

type UnknownRecord = Record<string, unknown>;

// The Tests view: recorded validation and the plan's checks are separate sections. A
// planned check is intent and never shown as a result.
export function CodingTestsEvidence({
  sourceFields,
  latestPlan,
  observability,
  validation,
}: {
  sourceFields: UnknownRecord | null;
  latestPlan: Pick<WorkChangePlan, "validation_plan" | "version"> | null;
  observability: WorkCodingObservability | null;
  validation: CodingValidationEvidence;
}) {
  const locale = useLocale();
  const toolCalls = toolCallsText(locale, validation);
  return (
    <div className="coding-detail__stack">
      <section className="coding-detail__evidence" aria-label={detailText(locale, "Recorded validation")}>
        <h3>{detailText(locale, "Recorded validation")}</h3>
        <p>
          <span className={`work-badge work-badge--${validationTone(validation)}`}>{validationText(locale, validation)}</span>
        </p>
        <RecordedResults results={sourceFields?.validation_results} />
        {observability && toolCalls ? (
          <p>{toolCalls}. {text(locale, "Tool activity does not confirm that checks passed.",
            "Tool-Aktivität bestätigt nicht, dass Prüfungen bestanden sind.")}</p>
        ) : (
          <p className="work-detail__empty">{detailText(locale, "No agent runtime record is linked, so no tool calls are recorded.")}</p>
        )}
      </section>
      <PlannedChecks latestPlan={latestPlan} />
    </div>
  );
}

function RecordedResults({ results }: { results: unknown }) {
  const locale = useLocale();
  // Well-formed result records only; a missing or malformed field is "not recorded".
  const resultList = readRecordList(results);
  const resultEntries = resultList?.records ?? null;
  return (
    <>
      {resultEntries === null ? (
        <p className="work-detail__empty">{detailText(locale, "No validation results are recorded on the source task.")}</p>
      ) : resultEntries.length === 0 ? (
        resultList?.unrecognized ? null
          : <p className="work-detail__empty">{detailText(locale, "The source task records no validation results (0).")}</p>
      ) : (
        <ul>
          {resultEntries.map((entry, index) => (
            <li key={`result-${index}`}>
              <span>{checkText(entry)}</span>{" "}
              <span className="work-badge">{resultStatusText(locale, entry)}</span>
            </li>
          ))}
        </ul>
      )}
      {resultList?.unrecognized ? (
        <p className="coding-detail__warning">
          {text(locale,
            `${resultList.unrecognized} recorded ${resultList.unrecognized === 1 ? "entry is" : "entries are"} not readable, so the validation outcome stays open.`,
            `${resultList.unrecognized} ${resultList.unrecognized === 1 ? "erfasster Eintrag ist" : "erfasste Einträge sind"} nicht lesbar, daher bleibt das Validierungsergebnis offen.`)}
        </p>
      ) : null}
    </>
  );
}

function PlannedChecks({ latestPlan }: { latestPlan: Pick<WorkChangePlan, "validation_plan" | "version"> | null }) {
  const locale = useLocale();
  const plannedChecks = Array.isArray(latestPlan?.validation_plan) ? latestPlan.validation_plan : [];
  return (
    <section className="coding-detail__evidence" aria-label={detailText(locale, "Planned checks")}>
      <h3>{detailText(locale, "Planned checks")}{latestPlan ? ` (${text(locale, "plan", "Plan")} v${latestPlan.version})` : ""}</h3>
      <p className="work-detail__empty">
        {detailText(locale, "The plan's intended checks. They are not results until a run records them.")}
      </p>
      {plannedChecks.length === 0 ? (
        <p className="work-detail__empty">{detailText(locale, "The plan lists no checks.")}</p>
      ) : (
        <ul>
          {plannedChecks.map((entry, index) => (
            <li key={`planned-${index}`}>{checkText(entry)}</li>
          ))}
        </ul>
      )}
    </section>
  );
}

function checkText(entry: unknown): string {
  if (typeof entry === "string") return entry;
  const fields = entry && typeof entry === "object" && !Array.isArray(entry) ? (entry as UnknownRecord) : null;
  const named = fields ? fields.command ?? fields.name ?? fields.check ?? fields.title : null;
  return typeof named === "string" && named ? named : JSON.stringify(entry);
}

function resultStatusText(locale: Locale, entry: unknown): string {
  const fields = entry && typeof entry === "object" && !Array.isArray(entry) ? (entry as UnknownRecord) : null;
  const status = fields ? fields.status ?? fields.result ?? fields.outcome ?? fields.conclusion : null;
  return typeof status === "string" && status ? statusText(locale, status.replaceAll("_", " ")) : detailText(locale, "no status recorded");
}
