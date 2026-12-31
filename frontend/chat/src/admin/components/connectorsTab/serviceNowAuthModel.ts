import { SERVICENOW_OIDC_FIELDS } from "../../providers/servicenow/oidcFields";
import type { AdminConnector } from "../../../features/governance/adminPanelTypes.usersProviders";
import { text as t, type Locale } from "../../../i18n/index";
import { missingValueText, newSecretText } from "./credentialTexts";
import {
  isLoopbackHost,
  oidcSaveFields,
  oidcSettingErrors,
  oidcSettingFields,
  oidcText,
} from "./oidcClientCredentialsModel";
import type { OidcFieldError } from "./oidcClientCredentialsModel";

// How the ServiceNow connector signs in (extension). Pure: no requests, no React.
//
// Frozen contract: the non-secret preset field `servicenow_auth_mode` is one of
// - `oidc_client_credentials`: a token from the identity provider (servicenow_token_url, servicenow_client_id,
//   secret servicenow_client_secret, optional servicenow_oauth_scope, servicenow_oidc_audience,
//   servicenow_oidc_client_auth);
// - `oauth_password`: ServiceNow's own OAuth with the password grant (servicenow_token_url, servicenow_client_id,
//   secret servicenow_client_secret, servicenow_username, secret servicenow_password, optional servicenow_oauth_scope);
// - `bearer_token`: a stored bearer token (secret servicenow_token);
// - `basic`: servicenow_username and the secret servicenow_password.
// Only the explicit mode's credentials are used. A connector without a saved mode cannot be saved until the admin
// picks a method.

export type ServiceNowAuthMode = "oidc_client_credentials" | "oauth_password" | "bearer_token" | "basic";
export type StoredServiceNowMode = ServiceNowAuthMode | "none" | "unknown";

export const SERVICENOW_AUTH_MODE_FIELD = "servicenow_auth_mode";
export const SERVICENOW_URL_FIELD = "servicenow_url";
export const SERVICENOW_AUTH_MODES: readonly ServiceNowAuthMode[] = ["oidc_client_credentials", "oauth_password", "bearer_token", "basic"];

export type FieldSpec = { field: string; label: string };
type ModeSpec = { label: string; help: string; principals: FieldSpec[]; secrets: FieldSpec[] };
export type ServiceNowModeFields = ModeSpec & {
  principal: string | null;
  secret: string;
  principalLabel: string;
  secretLabel: string;
};

function modeSpec(mode: ServiceNowAuthMode, locale: Locale): ModeSpec {
  const oidc = oidcText(locale);
  const clientId: FieldSpec = { field: SERVICENOW_OIDC_FIELDS.clientId, label: oidc.clientIdLabel };
  const clientSecret: FieldSpec = { field: SERVICENOW_OIDC_FIELDS.clientSecret, label: oidc.clientSecretLabel };
  const username: FieldSpec = { field: "servicenow_username", label: t(locale, "Username", "Benutzername") };
  const password: FieldSpec = { field: "servicenow_password", label: t(locale, "Password", "Passwort") };
  if (mode === "oidc_client_credentials") {
    return {
      label: t(locale, "OpenID Connect / OAuth client credentials", "OpenID Connect / OAuth Client Credentials"),
      help: t(locale, "A client registered in your identity provider or in ServiceNow: token endpoint, client id and client secret. Tokens are requested and renewed by the connector.",
        "Ein Client in Ihrem Identitätsanbieter oder in ServiceNow: Token-Endpunkt, Client-ID und Client-Secret. Der Connector fordert Token an und erneuert sie."),
      principals: [clientId],
      secrets: [clientSecret],
    };
  }
  if (mode === "oauth_password") {
    return {
      label: t(locale, "OAuth (username and password)", "OAuth (Benutzername und Passwort)"),
      help: t(locale, "ServiceNow's own OAuth with the password grant: an OAuth client (id and secret) plus the integration user's username and password. Tokens are requested and renewed by the connector.",
        "OAuth von ServiceNow mit Password-Grant: ein OAuth-Client (ID und Secret) sowie Benutzername und Passwort des Integrationsbenutzers. Der Connector fordert Token an und erneuert sie."),
      principals: [clientId, username],
      secrets: [clientSecret, password],
    };
  }
  if (mode === "bearer_token") {
    const label = t(locale, "Bearer token", "Bearer-Token");
    return {
      label,
      help: t(locale, "An access token issued for the connector; it is sent as is until it is replaced here.",
        "Ein für den Connector ausgestelltes Zugriffstoken; es wird unverändert gesendet, bis Sie es hier ersetzen."),
      principals: [],
      secrets: [{ field: "servicenow_token", label }],
    };
  }
  return {
    label: t(locale, "Username and password", "Benutzername und Passwort"),
    help: t(locale, "A ServiceNow account's username and password (Basic authentication).",
      "Benutzername und Passwort eines ServiceNow-Kontos (Basic-Authentifizierung)."),
    principals: [username],
    secrets: [password],
  };
}

/** A method's fields; `principal`/`secret` name the first of each (the single-credential methods' only ones). */
export function serviceNowModeFields(mode: ServiceNowAuthMode, locale: Locale = "en"): ServiceNowModeFields {
  const spec = modeSpec(mode, locale);
  return {
    ...spec,
    principal: spec.principals[0]?.field ?? null,
    principalLabel: spec.principals[0]?.label ?? "",
    secret: spec.secrets[0].field,
    secretLabel: spec.secrets[0].label,
  };
}

/** The methods that request a token at `servicenow_token_url`. */
export function usesTokenUrl(mode: ServiceNowAuthMode | null): boolean {
  return mode === "oidc_client_credentials" || mode === "oauth_password";
}

const text = (value: unknown) => (typeof value === "string" ? value.trim() : "");
const isMode = (value: unknown): value is ServiceNowAuthMode =>
  typeof value === "string" && (SERVICENOW_AUTH_MODES as readonly string[]).includes(value);

const CREDENTIAL_PRINCIPALS = ["servicenow_client_id", "servicenow_username"];
const CREDENTIAL_SECRETS = ["servicenow_client_secret", "servicenow_token", "servicenow_password"];

/** Every field the guided sign-in owns, so the generic panel and save loop leave them alone. */
export function serviceNowOwnedFields(): string[] {
  return Array.from(new Set([
    SERVICENOW_URL_FIELD,
    SERVICENOW_AUTH_MODE_FIELD,
    ...CREDENTIAL_PRINCIPALS,
    ...CREDENTIAL_SECRETS,
    ...oidcSettingFields(SERVICENOW_OIDC_FIELDS),
  ]));
}

export function storedServiceNowMode(connector: AdminConnector): StoredServiceNowMode {
  const raw = connector.public_fields?.[SERVICENOW_AUTH_MODE_FIELD];
  if (isMode(raw)) return raw;
  return raw !== undefined && raw !== null && raw !== "" ? "unknown" : "none";
}

export type ServiceNowAuthView = {
  stored: StoredServiceNowMode;
  mode: ServiceNowAuthMode | null;
  switching: boolean;
  /** Whether the first secret of the method may be left blank (kept). */
  secretKeepable: boolean;
  /** Per secret field of the method: leaving it blank keeps the stored one. */
  keepable: Record<string, boolean>;
  errors: Record<string, OidcFieldError>;
};

/** Why a ServiceNow instance URL cannot be used, or null. */
export function serviceNowUrlProblem(value: string, locale: Locale = "en"): string | null {
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    return t(locale, "Enter the full instance URL, starting with https://.",
      "Geben Sie die vollständige Instanz-URL ein, beginnend mit https://.");
  }
  if (url.protocol !== "https:" && !(url.protocol === "http:" && isLoopbackHost(url.hostname))) {
    return t(locale, "The ServiceNow URL must start with https:// (http only for a local test instance).",
      "Die ServiceNow-URL muss mit https:// beginnen (http nur für eine lokale Testinstanz).");
  }
  if (url.username || url.password) {
    return t(locale, "Remove the user name or password from the URL; enter credentials in the fields below.",
      "Entfernen Sie Benutzername und Passwort aus der URL; geben Sie Zugangsdaten in den Feldern unten ein.");
  }
  if (url.search || url.hash) {
    return t(locale, "Remove the query string or fragment from the ServiceNow URL.",
      "Entfernen Sie Abfrageparameter und Fragment aus der ServiceNow-URL.");
  }
  return null;
}

/** The instance's own token endpoint, `<instance URL>/oauth_token.do`, as a prefill for the password grant; null for
 * an unusable instance URL. Nothing else is assumed: the admin can change it. */
export function defaultServiceNowTokenUrl(instanceUrl: string): string | null {
  const value = text(instanceUrl);
  if (!value || serviceNowUrlProblem(value)) return null;
  return `${value.replace(/\/+$/, "")}/oauth_token.do`;
}

function urlError(url: string, locale: Locale): OidcFieldError | null {
  if (!url) return { message: t(locale, "Enter the ServiceNow instance URL.", "Geben Sie die URL der ServiceNow-Instanz ein."), live: false };
  const problem = serviceNowUrlProblem(url, locale);
  return problem ? { message: problem, live: true } : null;
}

function missingModeError(stored: StoredServiceNowMode, locale: Locale): OidcFieldError {
  return stored === "unknown"
    ? { message: t(locale, "The saved sign-in method is not recognised. Choose one before saving.",
      "Die gespeicherte Anmeldemethode ist unbekannt. Wählen Sie vor dem Speichern eine aus."), live: true }
    : { message: t(locale, "Choose how ServiceNow signs in.", "Wählen Sie die Anmeldemethode für ServiceNow."), live: false };
}

export function serviceNowAuthView(connector: AdminConnector, draft: Record<string, string>, locale: Locale = "en"): ServiceNowAuthView {
  const stored = storedServiceNowMode(connector);
  const chosen = text(draft[SERVICENOW_AUTH_MODE_FIELD]);
  const mode = isMode(chosen) ? chosen : null;
  const switching = Boolean(mode) && (stored === "unknown" || (isMode(stored) && stored !== mode));
  const errors: Record<string, OidcFieldError> = {};
  const keepable: Record<string, boolean> = {};

  const urlProblem = urlError(text(draft[SERVICENOW_URL_FIELD]), locale);
  if (urlProblem) errors[SERVICENOW_URL_FIELD] = urlProblem;

  const spec = mode ? modeSpec(mode, locale) : null;
  if (!spec) {
    errors[SERVICENOW_AUTH_MODE_FIELD] = missingModeError(stored, locale);
  } else {
    // Both token methods validate the token URL the same way (https, loopback http for tests, no user info).
    if (usesTokenUrl(mode)) Object.assign(errors, oidcSettingErrors(SERVICENOW_OIDC_FIELDS, draft, locale));
    for (const principal of spec.principals) {
      if (!text(draft[principal.field])) errors[principal.field] = { message: missingValueText(principal.label, locale), live: false };
    }
    for (const secret of spec.secrets) {
      keepable[secret.field] = Boolean(connector.secret_status?.[secret.field]) && !switching;
      if (!text(draft[secret.field]) && !keepable[secret.field]) {
        errors[secret.field] = {
          message: switching ? newSecretText(secret.label, locale) : missingValueText(secret.label, locale),
          live: false,
        };
      }
    }
  }
  const first = spec ? spec.secrets[0].field : "";
  return { stored, mode, switching, secretKeepable: Boolean(keepable[first]), keepable, errors };
}

/** The sign-in part of the save body: the URL and the chosen method's fields, never another method's. */
export function serviceNowAuthSaveFields(connector: AdminConnector, draft: Record<string, string>): Record<string, unknown> {
  const view = serviceNowAuthView(connector, draft);
  const body: Record<string, unknown> = {};
  const url = text(draft[SERVICENOW_URL_FIELD]);
  if (url) body[SERVICENOW_URL_FIELD] = url;
  if (!view.mode) return body;
  body[SERVICENOW_AUTH_MODE_FIELD] = view.mode;
  if (view.mode === "oidc_client_credentials") {
    return { ...body, ...oidcSaveFields(SERVICENOW_OIDC_FIELDS, draft, connector.public_fields) };
  }
  const spec = modeSpec(view.mode, "en");
  if (view.mode === "oauth_password") {
    const tokenUrl = text(draft[SERVICENOW_OIDC_FIELDS.tokenUrl]);
    if (tokenUrl) body[SERVICENOW_OIDC_FIELDS.tokenUrl] = tokenUrl;
    const scope = text(draft[SERVICENOW_OIDC_FIELDS.scope]);
    if (scope) body[SERVICENOW_OIDC_FIELDS.scope] = scope;
    else if (text(connector.public_fields?.[SERVICENOW_OIDC_FIELDS.scope])) body[SERVICENOW_OIDC_FIELDS.scope] = "";
  }
  for (const principal of spec.principals) if (text(draft[principal.field])) body[principal.field] = text(draft[principal.field]);
  for (const secret of spec.secrets) if (text(draft[secret.field])) body[secret.field] = text(draft[secret.field]);
  return body;
}

/** One line about what is saved; never claims the credentials work. */
export function storedServiceNowSummary(connector: AdminConnector, locale: Locale = "en"): string {
  const stored = storedServiceNowMode(connector);
  if (stored === "none") return t(locale, "No sign-in method is saved yet.", "Noch keine Anmeldemethode gespeichert.");
  if (stored === "unknown") return t(locale, "The saved sign-in method is not recognised.", "Die gespeicherte Anmeldemethode ist unbekannt.");
  // A field label inside an English sentence: only its first letter lower case ("token endpoint URL").
  const inSentence = (label: string) => (locale === "de" ? label : label.charAt(0).toLowerCase() + label.slice(1));
  const spec = modeSpec(stored, locale);
  const missing = [
    usesTokenUrl(stored) && !text(connector.public_fields?.[SERVICENOW_OIDC_FIELDS.tokenUrl]) && inSentence(oidcText(locale).tokenUrlLabel),
    ...spec.principals.map((principal) => !text(connector.public_fields?.[principal.field]) && inSentence(principal.label)),
    ...spec.secrets.map((secret) => !connector.secret_status?.[secret.field] && inSentence(secret.label)),
  ].filter(Boolean);
  // That a save does not verify the sign-in is in the Connector settings help.
  return missing.length
    ? t(locale, `Saved: ${spec.label}, incomplete (missing ${missing.join(" and ")}).`,
      `Gespeichert: ${spec.label}, unvollständig (es fehlt: ${missing.join(" und ")}).`)
    : t(locale, `Saved: ${spec.label}.`, `Gespeichert: ${spec.label}.`);
}
