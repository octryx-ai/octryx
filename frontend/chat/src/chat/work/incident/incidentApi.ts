import { readJson } from "../../../features/format/adminPanelHelpers";

const item = (id: string) => `/api/v1/secure-work/work-items/${encodeURIComponent(id)}`;
const analysisSettings = (projectId: string) => `/api/v1/secure-work/work-item-analysis-settings/${encodeURIComponent(projectId)}`;

export function loadAnalysis(workItemId: string): Promise<unknown> {
  return readJson<unknown>(`${item(workItemId)}/analysis`);
}

export function startAnalysis(workItemId: string): Promise<unknown> {
  return readJson<unknown>(`${item(workItemId)}/analyze`, { method: "POST", body: JSON.stringify({}) });
}

export function loadAnalysisSettings(projectId: string): Promise<unknown> {
  return readJson<unknown>(analysisSettings(projectId));
}

export function saveAnalysisSettings(projectId: string, settings: Record<string, unknown>): Promise<unknown> {
  return readJson<unknown>(analysisSettings(projectId), { method: "PUT", body: JSON.stringify(settings) });
}
