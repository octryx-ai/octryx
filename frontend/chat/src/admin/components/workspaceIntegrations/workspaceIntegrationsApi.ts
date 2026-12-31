import { readJson } from "../../../features/format/adminPanelHelpers";

const base = (workspaceId: string) => `/api/v1/workspaces/${encodeURIComponent(workspaceId)}/integrations`;
const one = (workspaceId: string, integrationId: string) => `${base(workspaceId)}/${encodeURIComponent(integrationId)}`;

export function loadIntegrations(workspaceId: string): Promise<unknown> {
  return readJson<unknown>(base(workspaceId));
}

export function createIntegration(workspaceId: string, name: string, scopes: string[]): Promise<unknown> {
  return readJson<unknown>(base(workspaceId), { method: "POST", body: JSON.stringify({ name, scopes }) });
}

export function saveIntegrationScopes(workspaceId: string, integrationId: string, scopes: string[]): Promise<unknown> {
  return readJson<unknown>(one(workspaceId, integrationId), { method: "PATCH", body: JSON.stringify({ scopes }) });
}

export type IntegrationSettings = { callback_hosts?: string[]; daily_cost_cap_usd?: number | null };

export function saveIntegrationSettings(workspaceId: string, integrationId: string, settings: IntegrationSettings): Promise<unknown> {
  return readJson<unknown>(one(workspaceId, integrationId), { method: "PATCH", body: JSON.stringify(settings) });
}

export function createCallbackSecret(workspaceId: string, integrationId: string): Promise<unknown> {
  return readJson<unknown>(`${one(workspaceId, integrationId)}/callback-secret`, { method: "POST" });
}

export function deleteIntegration(workspaceId: string, integrationId: string): Promise<unknown> {
  return readJson<unknown>(one(workspaceId, integrationId), { method: "DELETE" });
}

export function issueIntegrationKey(workspaceId: string, integrationId: string, name: string): Promise<unknown> {
  return readJson<unknown>(`${one(workspaceId, integrationId)}/keys`, { method: "POST", body: JSON.stringify({ name }) });
}

export function rotateIntegrationKey(workspaceId: string, integrationId: string, keyId: string): Promise<unknown> {
  return readJson<unknown>(`${one(workspaceId, integrationId)}/keys/${encodeURIComponent(keyId)}/rotate`, { method: "POST" });
}

export function revokeIntegrationKey(workspaceId: string, integrationId: string, keyId: string): Promise<unknown> {
  return readJson<unknown>(`${one(workspaceId, integrationId)}/keys/${encodeURIComponent(keyId)}`, { method: "DELETE" });
}
