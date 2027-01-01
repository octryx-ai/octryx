import { useEffect, useState } from "react";

import { formatLocaleDateTime, localTimeZone } from "../../../i18n/index";
import { readRun, type IntakeRun } from "../../../features/work/workIntakeRunsModel";
import { failure, message, say, useFlowText, type Message } from "../flows/flowText";
import { formatDateTime } from "../workUtils";
import { automationText, countsText, outcomeText, triggerText } from "./intakeRunText";
import { loadIntakeRuns } from "./workIntakeApi";

const NOT_LOADED = message("Could not load the run history.", "Der Laufverlauf konnte nicht geladen werden.");

// The last runs of one intake (§3.5), read from `…/intake/{id}/runs`: time, trigger, result and detail
// (the counts, or the failure code with the source's own message).
export function WorkIntakeRunHistory({ workspaceId, intakeId, source, reloadKey }: {
  workspaceId: string;
  intakeId: string;
  /** The name of the intake's source. */
  source: string;
  reloadKey?: string | number;
}) {
  const { locale, t } = useFlowText();
  const [runs, setRuns] = useState<IntakeRun[] | null>(null);
  const [error, setError] = useState<Message | null>(null);

  useEffect(() => {
    let active = true;
    setError(null);
    loadIntakeRuns(workspaceId, intakeId)
      .then((listed) => {
        if (active) setRuns(listed.map((run) => readRun(run)).filter((run): run is IntakeRun => run !== null));
      })
      .catch((err) => {
        if (active) setError(failure(err, NOT_LOADED));
      });
    return () => {
      active = false;
    };
  }, [workspaceId, intakeId, reloadKey]);

  if (error) return <p className="admin-panel__hint" role="alert">{say(locale, error)}</p>;
  if (runs === null) return <p className="admin-panel__hint">{t("Loading run history…", "Laufverlauf wird geladen…")}</p>;
  if (!runs.length) return <p className="admin-panel__hint">{t("No run recorded yet.", "Noch kein Lauf aufgezeichnet.")}</p>;
  const [time, trigger, result, about] = [t("Time", "Zeit"), t("Trigger", "Auslöser"), t("Result", "Ergebnis"), t("Detail", "Details")];
  const at = (value: string | null) => (locale === "de" ? formatLocaleDateTime(locale, value, localTimeZone(), "–") : formatDateTime(value));
  return (
    <table className="admin-panel__table work-cards" data-testid="intake-runs">
      <thead><tr><th>{time}</th><th>{trigger}</th><th>{result}</th><th>{about}</th></tr></thead>
      <tbody>
        {runs.map((run) => {
          const outcome = outcomeText(run, locale, source);
          const detail = outcome.detail ?? countsText(run.summary, locale);
          const automation = outcome.detail ? "" : automationText(run.summary, locale);
          return (
            <tr key={run.id} data-testid="intake-run">
              <td data-label={time}>{at(run.at)}</td>
              <td data-label={trigger}>{triggerText(run.trigger, locale)}</td>
              <td data-label={result}><span className={`work-badge work-badge--${outcome.tone}`}>{outcome.label}</span></td>
              <td data-label={about}>
                {detail || "–"}
                {automation ? <div className="work-intake__muted" data-testid="intake-run-automation">{automation}</div> : null}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
