import { askReporterPath } from "../../../features/securityControls/securityControlsModel";
import { readJson } from "../../../features/format/adminPanelHelpers";

// A person posts the reporter questions an automatic analysis only proposed (no body).
export function askReporter(workItemId: string, analysisId: string): Promise<unknown> {
  return readJson<unknown>(askReporterPath(workItemId, analysisId), { method: "POST" });
}
