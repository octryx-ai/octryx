import { currentText, useOpsText } from "./opsText";
import { Badge } from "./obUi";
import { formatDuration, formatMoney } from "./obFormat";
import { outcomeLabel, outcomeTone, runTimeline, type RunDetail, type RunRow } from "./runsModel";
import type { RunContent } from "./useRunDetail";

function stepLabel(step: RunDetail["steps"][number]): string {
  if (step.gate) return `${step.gate.label || step.gate.gate}: ${step.gate.status}${step.gate.reason ? ` (${step.gate.reason})` : ""}`;
  const tokens = step.tokens_in || step.tokens_out ? ` · ${step.tokens_in} in / ${step.tokens_out} out` : "";
  return `${currentText("Model call", "Modellaufruf")} · ${step.model || step.provider || currentText("unknown model", "unbekanntes Modell")}${tokens}`;
}

function offset(start: string | null, time: string | null): string {
  if (!start || !time) return "–";
  return formatDuration(Math.max(0, new Date(time).getTime() - new Date(start).getTime()));
}

// Workspace, user, outcome and cost, from the list row when there is one.
export function RunFacts({ row, detail }: { row?: RunRow; detail: RunDetail | null }) {
  const t = useOpsText();
  const outcome = row?.outcome ?? detail?.outcome ?? null;
  return (
    <div className="ob-kv">
      <div><b>Workspace</b>{row?.workspace_name ?? detail?.workspace_name ?? t("No Workspace", "Kein Workspace")}</div>
      <div><b>{t("User", "Benutzer")}</b>{row?.user_name ?? detail?.user_name ?? "–"}</div>
      <div><b>{t("Outcome", "Ergebnis")}</b><Badge tone={outcomeTone(outcome)}>{outcomeLabel(outcome)}</Badge></div>
      <div>
        <b>{t("Cost", "Kosten")}</b>
        {(row?.cost_state ?? detail?.cost.state) === "unpriced" ? <Badge tone="attention">{t("! unpriced", "! ohne Preis")}</Badge>
          : (row?.cost_state ?? detail?.cost.state) === "not_billed" ? t("seat · not billed", "Lizenz · nicht abgerechnet")
            : formatMoney(row?.cost ?? detail?.cost.total ?? null)}
      </div>
    </div>
  );
}

const LastProblem = () => <div className="ob-sub ob-last-problem">{currentText("Last problem recorded in this run", "Letztes erfasstes Problem in diesem Lauf")}</div>;

// The model calls, gates and tool calls in the order they happened, with their offset from the start.
export function RunSteps({ detail }: { detail: RunDetail }) {
  const t = useOpsText();
  const start = detail?.started_at ?? detail?.steps[0]?.time ?? null;
  return (
    <section className="work-detail__section">
      <h3>{t("Steps", "Schritte")}</h3>
      <div className="ob-steps">
        {runTimeline(detail).map((entry, index) => entry.kind === "step" ? (
          <div className="ob-step" key={index}>
            <span className="ob-mono">{offset(start, entry.step.time)}</span>
            <span>{stepLabel(entry.step)}{entry.lastProblem ? <LastProblem /> : null}</span>
            <Badge tone={outcomeTone(entry.step.outcome)}>{outcomeLabel(entry.step.outcome)}</Badge>
          </div>
        ) : (
          <div className="ob-step" key={index}>
            <span className="ob-mono">{offset(start, entry.tool.time)}</span>
            <span>
              {t("Tool ·", "Werkzeug ·")} {entry.tool.tool}{entry.tool.duration_ms !== null ? ` · ${formatDuration(entry.tool.duration_ms)}` : ""}
              {entry.lastProblem ? <LastProblem /> : null}
            </span>
            <Badge tone={entry.tool.status === "success" ? "active" : "danger"}>
              {entry.tool.status === "success" ? "ok" : entry.tool.status.replace(/_/g, " ")}
            </Badge>
          </div>
        ))}
      </div>
      {detail.steps_truncated ? <span className="ob-muted">{t("Only the first 200 steps are shown.", "Es werden nur die ersten 200 Schritte angezeigt.")}</span> : null}
    </section>
  );
}

// The gates that stopped this run, and the cost per model.
export function RunDecisionsAndCost({ detail }: { detail: RunDetail }) {
  const t = useOpsText();
  const gates = (detail?.steps ?? []).filter((step) => step.gate);
  return (
    <>
      <section className="work-detail__section">
        <h3>{t("Decisions in this run", "Entscheidungen in diesem Lauf")}</h3>
        {gates.length ? gates.map((step, index) => (
          <div className="ob-row" key={`gate-${index}`}>
            <Badge tone="danger">{step.gate?.status.replace(/_/g, " ")}</Badge>
            <span>{step.gate?.label}{step.gate?.reason ? `: ${step.gate.reason}` : ""}</span>
          </div>
        )) : <span className="ob-muted">{t("No gate stopped this run.", "Keine Prüfstelle hat diesen Lauf gestoppt.")}</span>}
      </section>
      {detail.cost.by_model.length ? (
        <section className="work-detail__section">
          <h3>{t("Cost", "Kosten")}</h3>
          {detail.cost.by_model.map((item) => (
            <div className="ob-between" key={`${item.model}-${item.state}`}>
              <span>{item.model || t("unknown model", "unbekanntes Modell")} · {item.calls} {item.calls === 1 ? t("call", "Aufruf") : t("calls", "Aufrufe")}</span>
              {item.state === "unpriced" ? <Badge tone="attention">{t("! no price", "! kein Preis")}</Badge>
                : item.state === "not_billed" ? <span className="ob-muted">{t("not billed", "nicht abgerechnet")}</span> : <span>{formatMoney(item.cost)}</span>}
            </div>
          ))}
        </section>
      ) : null}
    </>
  );
}

// The effective setup (when asked for) and the content, hidden until the audited read.
export function RunSetupAndContent({ detail, showSetup, content, onShowContent }: {
  detail: RunDetail;
  showSetup: boolean;
  content: RunContent | null;
  onShowContent: () => void;
}) {
  const t = useOpsText();
  return (
    <>
      {showSetup && detail.effective_setup ? (
        <section className="work-detail__section">
          <h3>{t("Effective setup", "Wirksame Konfiguration")}</h3>
          <span className="ob-muted">{t("The execution profile this run was frozen under (bounded, secrets redacted).", "Das für diesen Lauf festgelegte Ausführungsprofil. Umfang begrenzt, Geheimnisse geschwärzt.")}</span>
          <pre className="ob-diff">{JSON.stringify(detail.effective_setup, null, 2)}</pre>
        </section>
      ) : null}
      <section className="work-detail__section">
        <h3>{t("Content", "Inhalt")}</h3>
        {content ? (
          <pre className="ob-diff">{JSON.stringify(content, null, 2)}</pre>
        ) : (
          <>
            <span className="ob-muted">{t("Hidden by default. Secrets are redacted; viewing the content is written to the audit log.", "Standardmäßig verborgen. Geheimnisse sind geschwärzt. Das Öffnen wird im Auditprotokoll erfasst.")}</span>
            <div>
              <button type="button" className="admin-panel__action-btn" onClick={onShowContent}>
                {t("Show content (audited)", "Inhalt anzeigen (protokolliert)")}
              </button>
            </div>
          </>
        )}
      </section>
    </>
  );
}
