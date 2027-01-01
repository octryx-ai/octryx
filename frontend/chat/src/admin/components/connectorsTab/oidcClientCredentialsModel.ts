// Every value is entered by the admin: nothing here names a host, realm, tenant or client id.
import { text as t, type Locale } from "../../../i18n/index";
import { GERMAN_TEST_CODE_HINTS, TEST_CODE_HINTS } from "./connectorTestHints";

export type OidcFieldNames = {
  tokenUrl: string;
  clientId: string;
  clientSecret: string;
  scope: string;
  audience: string;
  clientAuth: string;
};

export const OIDC_MODE = "oidc_client_credentials";

export const CLIENT_AUTH_METHODS = ["client_secret_post", "client_secret_basic"] as const;
export type ClientAuthMethod = (typeof CLIENT_AUTH_METHODS)[number];

export function clientAuthLabel(method: ClientAuthMethod, locale: Locale = "en"): string {
  return method === "client_secret_post"
    ? t(locale, "Client id and secret in the request body (default)", "Client-ID und Client-Secret im Anfrageinhalt (Standard)")
    : t(locale, "Client id and secret as HTTP Basic authentication", "Client-ID und Client-Secret per HTTP-Basic-Authentifizierung");
}

export const OIDC_TEXT = {
  label: "OpenID Connect (client credentials)",
  help: "A technical client registered in your identity provider: its token endpoint, client id and client secret. The connector requests short-lived access tokens itself.",
  tokenUrlLabel: "Token endpoint URL",
  tokenUrlHelp: "Token endpoint of your identity provider (OpenID Connect).",
  clientIdLabel: "Client id",
  clientSecretLabel: "Client secret",
  scopeLabel: "Scope (optional)",
  scopeHelp: "Only when your identity provider requires one; sent as entered.",
  audienceLabel: "Audience (optional)",
  audienceHelp: "Only when your identity provider requires one; sent as entered.",
  clientAuthLabel: "Client authentication (advanced)",
} as const;

export type OidcText = Record<keyof typeof OIDC_TEXT, string>;

const GERMAN_OIDC_TEXT: OidcText = {
  label: "OpenID Connect (Client Credentials)",
  help: "Ein technischer Client in Ihrem Identitätsanbieter: Token-Endpunkt, Client-ID und Client-Secret. Der Connector fordert kurzlebige Zugriffstoken selbst an.",
  tokenUrlLabel: "URL des Token-Endpunkts",
  tokenUrlHelp: "Token-Endpunkt Ihres Identitätsanbieters (OpenID Connect).",
  clientIdLabel: "Client-ID",
  clientSecretLabel: "Client-Secret",
  scopeLabel: "Scope (optional)",
  scopeHelp: "Nur falls Ihr Identitätsanbieter einen Scope verlangt; wird unverändert gesendet.",
  audienceLabel: "Audience (optional)",
  audienceHelp: "Nur falls Ihr Identitätsanbieter eine Audience verlangt; wird unverändert gesendet.",
  clientAuthLabel: "Client-Authentifizierung (erweitert)",
};

export function oidcText(locale: Locale = "en"): OidcText {
  return locale === "de" ? GERMAN_OIDC_TEXT : OIDC_TEXT;
}

export function atlassianOidcFields(product: string): OidcFieldNames {
  return {
    tokenUrl: `${product}_oidc_token_url`,
    clientId: `${product}_oidc_client_id`,
    clientSecret: `${product}_oidc_client_secret`,
    scope: `${product}_oidc_scope`,
    audience: `${product}_oidc_audience`,
    clientAuth: `${product}_oidc_client_auth`,
  };
}


export function oidcSettingFields(names: OidcFieldNames): string[] {
  return [names.tokenUrl, names.scope, names.audience, names.clientAuth];
}

const LOOPBACK = new Set(["localhost", "127.0.0.1", "[::1]", "::1"]);

/** Plain http is accepted only on a loopback host, for local test endpoints. */
export function isLoopbackHost(hostname: string): boolean {
  return LOOPBACK.has(hostname.toLowerCase());
}

export function tokenUrlProblem(value: string, locale: Locale = "en"): string | null {
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    return t(locale, "Enter the full token endpoint URL, starting with https://.",
      "Geben Sie die vollständige URL des Token-Endpunkts ein, beginnend mit https://.");
  }
  if (url.protocol !== "https:" && url.protocol !== "http:") {
    return t(locale, "The token endpoint URL must start with https://.", "Die URL des Token-Endpunkts muss mit https:// beginnen.");
  }
  if (!url.hostname) return t(locale, "The token endpoint URL needs a host name.", "Die URL des Token-Endpunkts benötigt einen Hostnamen.");
  if (url.username || url.password) {
    return t(locale, "Remove the user name or password from the token endpoint URL; the client id and secret have their own fields.",
      "Entfernen Sie Benutzername und Passwort aus der URL des Token-Endpunkts; Client-ID und Client-Secret haben eigene Felder.");
  }
  if (url.protocol === "http:" && !isLoopbackHost(url.hostname)) {
    return t(locale, "The token endpoint must use https://; http is accepted only for a local test endpoint.",
      "Der Token-Endpunkt muss https:// verwenden; http ist nur für einen lokalen Testendpunkt zulässig.");
  }
  if (url.hash) {
    return t(locale, "Remove the fragment (#…) from the token endpoint URL.", "Entfernen Sie das Fragment (#…) aus der URL des Token-Endpunkts.");
  }
  return null;
}

const text = (value: unknown) => (typeof value === "string" ? value.trim() : "");

export type OidcFieldError = { message: string; live: boolean };

export function oidcSettingErrors(names: OidcFieldNames, draft: Record<string, string>, locale: Locale = "en"): Record<string, OidcFieldError> {
  const errors: Record<string, OidcFieldError> = {};
  const tokenUrl = text(draft[names.tokenUrl]);
  if (!tokenUrl) {
    errors[names.tokenUrl] = { message: t(locale, "Enter the token endpoint URL.", "Geben Sie die URL des Token-Endpunkts ein."), live: false };
  } else {
    const problem = tokenUrlProblem(tokenUrl, locale);
    if (problem) errors[names.tokenUrl] = { message: problem, live: true };
  }
  const clientAuth = text(draft[names.clientAuth]);
  if (clientAuth && !(CLIENT_AUTH_METHODS as readonly string[]).includes(clientAuth)) {
    errors[names.clientAuth] = { message: t(locale, "Choose how the client authenticates at the token endpoint.",
      "Wählen Sie, wie sich der Client am Token-Endpunkt authentifiziert."), live: true };
  }
  return errors;
}

/** A stored optional field that is cleared is sent as "", so a removed scope or audience is not kept silently. */
export function oidcSaveFields(
  names: OidcFieldNames,
  draft: Record<string, string>,
  stored: Record<string, unknown> | undefined,
): Record<string, string> {
  const body: Record<string, string> = {};
  for (const field of [names.tokenUrl, names.clientId]) {
    const value = text(draft[field]);
    if (value) body[field] = value;
  }
  for (const field of [names.scope, names.audience, names.clientAuth]) {
    const value = text(draft[field]);
    if (value) body[field] = value;
    else if (text(stored?.[field])) body[field] = "";
  }
  const secret = text(draft[names.clientSecret]);
  if (secret) body[names.clientSecret] = secret;
  return body;
}

export function testCodeHint(code: unknown, locale: Locale = "en"): string | null {
  if (typeof code !== "string") return null;
  return (locale === "de" ? GERMAN_TEST_CODE_HINTS : TEST_CODE_HINTS)[code] ?? null;
}

export function testResultHint(result: unknown, locale: Locale = "en"): string | null {
  if (!result || typeof result !== "object") return null;
  const record = result as Record<string, unknown>;
  // The server's summary is English, so a hint it already holds is recognised by its English wording.
  const english = testCodeHint(record.auth_code);
  if (!english) return null;
  if (typeof record.summary === "string" && record.summary.includes(english)) return null;
  return testCodeHint(record.auth_code, locale);
}
