import { NO_FOLLOW_UP, switchedOffTypes, triageRoutingError } from "./triageRoutingModel";
import { TriageRoutingActions, TriageRoutingRows } from "./TriageRoutingRows";
import { useTriageRouting } from "./useTriageRouting";

import { say, useFlowText } from "../flows/flowText";

// Which workflow a triaged Work item continues with, per type (spec B/C §1). The triage's
// confirmed Definition of Ready names the type; its follow-up run starts once, for the same item, requester and
// responsible person. A type without a workflow starts nothing (the triage run says "No route for type …").
export function TriageRoutingSettingsCard({ projectId }: { projectId: string }) {
  const { locale, t } = useFlowText();
  const { routing, workflows, problem, busy, message, setRows, save } = useTriageRouting(projectId);

  if (problem) return <p className="work-area__error" role="alert" data-testid="triage-routing-error">{say(locale, problem)}</p>;
  if (!routing) return <p className="work-detail__empty" role="status">{t("Loading the triage routing…", "Triage-Zuordnung wird geladen…")}</p>;

  const rows = routing.rows;
  const error = triageRoutingError(rows, locale);
  const removed = switchedOffTypes(rows, routing.defaults);
  const readOnly = !routing.canEdit;

  return (
    <section className="work-config__section" aria-label={t("Triage routing", "Triage-Zuordnung")} data-testid="triage-routing">
      <header className="work-config__header">
        <div>
          <div className="work-area__eyebrow">{t("Triage routing", "Triage-Zuordnung")}</div>
          <h2>{t("After the triage, by type", "Folgeworkflow nach Typ")}</h2>
        </div>
      </header>
      <p className="work-detail__empty">
        {t("Once triage is confirmed, the type determines the follow-up workflow. The item, requester and owner stay the same. Incidents skip triage.",
          "Nach der Triage bestimmt der Typ den Folgeworkflow. Vorgang, anfragende und zuständige Person bleiben gleich. Störungen überspringen die Triage.")}
      </p>
      <TriageRoutingRows rows={rows} workflows={workflows} readOnly={readOnly} busy={busy} setRows={setRows} />
      {!readOnly && removed.length ? <p className="work-note" role="status">
        {t("Saving disables the default follow-up for", "Speichern deaktiviert den Standard-Folgeschritt für")} {removed.join(", ")}.
      </p> : null}
      {error ? <p className="work-area__error" role="alert" data-testid="triage-routing-invalid">{error}</p> : null}
      {readOnly ? <p className="work-detail__empty">{t("Read-only: Workspace admins and owners change the routing.", "Schreibgeschützt. Nur Administratoren und Eigentümer des Workspace können die Zuordnung ändern.")}</p> : (
        <TriageRoutingActions busy={busy} invalid={Boolean(error)} onSave={() => void save()}
          onAdd={() => setRows([...rows, { type: "", workflowKey: NO_FOLLOW_UP }])} />
      )}
      {message ? <p className={message.ok ? "work-area__notice" : "work-area__error"} role={message.ok ? "status" : "alert"}>{say(locale, message.text)}</p> : null}
    </section>
  );
}
