import type { MouseEvent } from "react";

import { StatusLabel } from "../../../layout/StatusLabel";
import { Mono } from "../../../features/restApis/restApisParts";
import { currentText } from "../observability/opsText";
import type { RestCall } from "./restApisApi";
import { callAdmission, callStatus, isRefusedScope, refusedScopeText } from "./restCallsModel";
import { scopeText } from "./restTestCallModel";

// The cells of one audited REST call, shared by the table and the call's side panel. Links and details keep their
// click to themselves, so using one does not also open the row.

const keepClick = (event: MouseEvent) => event.stopPropagation();

export function ScopeCell({ call }: { call: RestCall }) {
  const scope = call.scope;
  if (scope && isRefusedScope(scope)) return <span className="rst-text" data-testid="rest-call-refused-scope">{refusedScopeText(scope)}</span>;
  // A scope refusal audited before backend carries no scope, and an entry without the role field never recorded one:
  // neither was "none".
  if (!scope || !("role" in scope) || call.failure_category === "scope_violation") {
    return <span className="rst-muted">{currentText("Not recorded for this call", "Für diesen Aufruf nicht erfasst")}</span>;
  }
  const limits = Object.keys(scope.params ?? {}).length + Object.keys(scope.body ?? {}).length + (scope.result_filter ? 1 : 0);
  if (!scope.role) return <span className="rst-muted">{currentText("None applied", "Keine angewendet")}</span>;
  if (!limits) return <span>{`${scope.role} · ${currentText("no scope", "keine Einschränkung")}`}</span>;
  return (
    <details className="rst-scope-details" onClick={keepClick}>
      <summary>{`${scope.role} · ${limits} ${currentText(limits === 1 ? "limit" : "limits", limits === 1 ? "Einschränkung" : "Einschränkungen")}`}</summary>
      <ul>
        {scopeText(scope).split(" · ").map((line) => <li key={line}>{line}</li>)}
      </ul>
    </details>
  );
}

// Under a write's status, what admitted it (backend): the approval, linked to its detail page, or the
// chat's write plan, linked to the chat where it was decided; a read shows nothing.
export function AdmissionCell({ call }: { call: RestCall }) {
  const admission = callAdmission(call);
  if (!admission) return null;
  const approval = admission.label === "Approval";
  const title = approval
    ? currentText("Open the approval: what was asked and who decided", "Freigabe öffnen: was angefragt wurde und wer entschieden hat")
    : currentText("Open the chat where this write plan was decided", "Chat öffnen, in dem dieser Schreibplan entschieden wurde");
  return (
    <span className="rst-row" data-testid="rest-call-admission">
      <span className="rst-muted">{currentText("Admitted by", "Zugelassen durch")}</span>
      {admission.href
        ? <a className="ds-link-button" href={admission.href} onClick={keepClick} title={title}>{currentText(admission.linkText, approval ? "Freigabe ›" : "Schreibplan ›")}</a>
        : <span className="rst-muted">{currentText(admission.label, approval ? "Freigabe" : "Schreibplan")}</span>}
      <span title={admission.id}><Mono>{admission.shortId}</Mono></span>
    </span>
  );
}

export function StatusCell({ call }: { call: RestCall }) {
  const status = callStatus(call);
  return (
    <span className="rst-name">
      <span className="rst-row">
        <StatusLabel label={status.label} tone={status.tone} />
        {status.hint ? <span className="rst-muted">{status.hint}</span> : null}
      </span>
      {call.error ? <span className="rst-call-error" data-testid="rest-call-error">{call.error}</span> : null}
      <AdmissionCell call={call} />
    </span>
  );
}
