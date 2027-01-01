import { AdminDetailFacts } from "../../../features/navigation/AdminDetailFacts";
import { SidePanel } from "../../../layout/SidePanel";
import { StatusLabel } from "../../../layout/StatusLabel";
import { useOpsText } from "../observability/opsText";
import type { RestCall } from "./restApisApi";
import { callTimeText, callUser, callWorkspace } from "./restCallLabels";
import { AdmissionCell, ScopeCell } from "./RestCallCells";
import { callAdmission, callStatus, durationText, operationOfTool } from "./restCallsModel";

// One audited call explained: what happened and why, under which role and limits, who ran it and what admitted it.
export function RestCallPanel({ call, onClose }: { call: RestCall; onClose: () => void }) {
  const t = useOpsText();
  const status = callStatus(call);
  return (
    <SidePanel title={operationOfTool(call.tool_name)} subtitle={t("REST API call", "REST-API-Aufruf")} onClose={onClose} testId="rest-call-panel"
      headerActions={<StatusLabel label={status.label} tone={status.tone} />}>
      <AdminDetailFacts testId="rest-call-facts" facts={[
        { label: t("Reason", "Grund"), value: status.hint },
        { label: t("Error", "Fehler"), value: call.error ? <span className="rst-call-error">{call.error}</span> : null },
        { label: t("HTTP status", "HTTP-Status"), value: call.http_status === null ? t("No answer recorded", "Keine Antwort erfasst") : String(call.http_status) },
        { label: t("Scope", "Datenbereich"), value: <ScopeCell call={call} /> },
        { label: t("Admission", "Zulassung"), value: callAdmission(call) ? <AdmissionCell call={call} /> : null },
        { label: t("Records", "Datensätze"), value: call.status === "succeeded" ? t(`${call.records} kept, ${call.dropped_out_of_scope} dropped as out of scope`,
          `${call.records} behalten, ${call.dropped_out_of_scope} außerhalb des Datenbereichs verworfen`) : null },
        { label: t("User", "Benutzer"), value: callUser(call) },
        { label: "Workspace", value: callWorkspace(call) },
        { label: t("Started", "Gestartet"), value: callTimeText(call.started_at) || t("Not recorded", "Nicht erfasst") },
        { label: t("Duration", "Dauer"), value: durationText(call.duration_ms) },
      ]} />
    </SidePanel>
  );
}
