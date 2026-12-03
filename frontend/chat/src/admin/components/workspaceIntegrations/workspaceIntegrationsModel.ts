// Settings › Workspace › Integrations: the server's answer read into what the section shows.

export type IntegrationKey = {
  id: string;
  name: string;
  prefix: string;
  scopes: string[];
  createdAt: string | null;
  lastUsedAt: string | null;
  expiresAt: string | null;
  revokedAt: string | null;
};

export type Integration = {
  id: string;
  name: string;
  scopes: string[];
  keys: IntegrationKey[];
  callbackHosts: string[];
  hasCallbackSecret: boolean;
  dailyCostCapUsd: number | null;
};

export type IntegrationsAnswer = { items: Integration[]; scopes: string[] };

export type IssuedKey = { integrationId: string; name: string; secret: string };

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const text = (value: unknown): string | null => (typeof value === "string" && value ? value : null);

const texts = (value: unknown): string[] => (Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : []);

function readKey(value: unknown): IntegrationKey | null {
  if (!isRecord(value) || !text(value.id)) return null;
  return {
    id: String(value.id),
    name: text(value.name) ?? "",
    prefix: text(value.key_prefix) ?? "",
    scopes: texts(value.scopes),
    createdAt: text(value.created_at),
    lastUsedAt: text(value.last_used_at),
    expiresAt: text(value.expires_at),
    revokedAt: text(value.revoked_at),
  };
}

function readIntegration(value: unknown): Integration | null {
  if (!isRecord(value) || !text(value.id) || !text(value.name)) return null;
  const keys = Array.isArray(value.keys) ? value.keys.map(readKey) : [];
  if (keys.some((key) => key === null)) return null;
  return {
    id: String(value.id), name: String(value.name), scopes: texts(value.scopes), keys: keys as IntegrationKey[],
    callbackHosts: texts(value.callback_hosts), hasCallbackSecret: value.has_callback_secret === true,
    dailyCostCapUsd: typeof value.daily_cost_cap_usd === "number" ? value.daily_cost_cap_usd : null,
  };
}

/** `null` when the answer is not a list of integrations. */
export function readIntegrations(payload: unknown): IntegrationsAnswer | null {
  if (!isRecord(payload) || !Array.isArray(payload.items)) return null;
  const items = payload.items.map(readIntegration);
  if (items.some((item) => item === null)) return null;
  return { items: items as Integration[], scopes: texts(payload.scopes) };
}

/** The secret of a key the server just issued; it is shown once and never again. */
export function readIssuedKey(integrationId: string, payload: unknown): IssuedKey | null {
  if (!isRecord(payload) || !text(payload.api_key)) return null;
  return { integrationId, name: text(payload.name) ?? "", secret: String(payload.api_key) };
}

export function readCallbackSecret(integrationId: string, payload: unknown): IssuedKey | null {
  if (!isRecord(payload) || !text(payload.callback_secret)) return null;
  return { integrationId, name: "callback secret", secret: String(payload.callback_secret) };
}

export function keyState(key: IntegrationKey, now: Date = new Date()): "active" | "revoked" | "expired" {
  if (key.revokedAt) return "revoked";
  if (key.expiresAt && new Date(key.expiresAt) <= now) return "expired";
  return "active";
}

export function toggledScope(scopes: string[], scope: string): string[] {
  return scopes.includes(scope) ? scopes.filter((item) => item !== scope) : [...scopes, scope].sort();
}

/** The cap the field holds: `null` clears it, `undefined` is not a number of dollars. */
export function costCapValue(text: string): number | null | undefined {
  const trimmed = text.trim();
  if (!trimmed) return null;
  const value = Number(trimmed);
  return Number.isFinite(value) && value >= 0 ? value : undefined;
}
