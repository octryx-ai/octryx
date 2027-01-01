import { providerAccess } from "../../providers/installedAccess";
import type { AccessField, ProviderAccess } from "./accessFieldTypes";

const accessOf = (type: string) => providerAccess.find((item) => item.key === type);

export const authModeField = (fields: AccessField[]): AccessField | null =>
  fields.find((field) => field.key.endsWith("_auth_mode")) ?? null;

function inMode(access: ProviderAccess, key: string, mode: string): boolean {
  const { modes, modePrefix } = access;
  if (modePrefix?.mode === mode && key.startsWith(modePrefix.prefix)) return true;
  if (Object.hasOwn(modes, mode) && modes[mode].includes(key)) return true;
  return !access.reserved?.(key) && !Object.values(modes).some((keys) => keys.includes(key));
}

export function visibleAccessFields(type: string, fields: AccessField[], values: Record<string, string>): AccessField[] {
  const access = accessOf(type);
  const deployment = access?.deploymentMode?.(values);
  const modeField = deployment?.field ?? authModeField(fields)?.key;
  const mode = deployment?.mode ?? (modeField ? values[modeField] ?? "" : "");
  const marked = !deployment && fields.some((field) => field.authKinds.length > 0);
  return fields.filter((field) => {
    if (access?.visible && !access.visible(field.key, values)) return false;
    if (!modeField) return true;
    if (field.key === modeField) return !deployment?.fixed;
    if (marked) return field.authKinds.length === 0 || field.authKinds.includes(mode);
    return !access || inMode(access, field.key, mode);
  });
}

export function accessFieldText(type: string, field: AccessField, values: Record<string, string>): AccessField {
  const copy = accessOf(type)?.fieldText?.(field.key, values);
  return copy ? { ...field, label: copy.label, placeholder: copy.placeholder || field.placeholder } : field;
}

export const accessLabel = (type: string, key: string, values: Record<string, string>, label: string) =>
  accessOf(type)?.fieldText?.(key, values)?.label ?? label;

export function accessOptionLabel(type: string, key: string, option: string): string | null {
  return accessOf(type)?.optionLabel?.(key, option) ?? null;
}

export function accessFieldOptions(type: string, field: AccessField, values: Record<string, string>, options: string[]): string[] {
  return accessOf(type)?.options?.(field.key, values, options) ?? options;
}

export function withAccessValue(type: string, values: Record<string, string>, key: string, text: string): Record<string, string> {
  const next = { ...values, [key]: text };
  accessOf(type)?.changed?.(key, next);
  return next;
}

export function effectiveAuthKind(type: string, auth: string, values: Record<string, string>): string {
  const deployment = accessOf(type)?.deploymentMode?.(values);
  return !auth && deployment?.fixed ? deployment.mode : auth;
}

export function lowerFirst(text: string): string {
  return /^[A-Z][a-z]/.test(text) ? text.charAt(0).toLowerCase() + text.slice(1) : text;
}

export const AUTH_KIND_LABELS: Record<string, string> = {
  cloud_api_token: "Cloud: email and API token",
  basic: "User and password",
  bearer_pat: "Personal access token",
  bearer_token: "Bearer token",
  oidc_client_credentials: "OpenID Connect client credentials",
  oauth_password: "OAuth with user and password",
  token: "Token",
  none: "No sign-in",
};
