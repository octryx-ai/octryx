import type { AtlassianProduct, AtlassianAuthMode } from "../../providers/signinTypes";
export type { AtlassianProduct, AtlassianAuthMode, Signin } from "../../providers/signinTypes";
import { providerSignins } from "../../providers/installedSignins";
// Atlassian sign-in methods, their fields per product and the saved method of a connector.
import type { AdminConnector } from "../../../features/governance/adminPanelTypes.usersProviders";
import { text as t, type Locale } from "../../../i18n/index";
import {
  atlassianOidcFields,
  oidcSettingFields,
  oidcText,
} from "./oidcClientCredentialsModel";

export type AtlassianLocation = "cloud" | "own";
export type StoredAuthMode = AtlassianAuthMode | "none" | "unknown";

export const AUTH_MODES: readonly AtlassianAuthMode[] = [
  "cloud_api_token",
  "basic",
  "bearer_pat",
  "oidc_client_credentials",
];

/** The own-instance methods, in the order the form offers them. */
export const OWN_INSTANCE_MODES: readonly AtlassianAuthMode[] = ["basic", "bearer_pat", "oidc_client_credentials"];

export type AuthModeFields = {
  principal: string | null;
  secret: string;
  principalLabel: string;
  secretLabel: string;
  label: string;
  help: string;
};

export const PRODUCT_LABEL = Object.fromEntries(providerSignins.map(({ key, label }) => [key, label]));
const MODE_FIELDS = Object.fromEntries(providerSignins.map(({ key, fields }) => [key, fields]));
export const usesWikiPath = (product: AtlassianProduct) => providerSignins.some((item) => item.key === product && item.wiki);

export function authModeField(product: AtlassianProduct): string {
  return `${product}_auth_mode`;
}

export function authUrlField(product: AtlassianProduct): string {
  return `${product}_url`;
}

/** UI-only draft key for "own instance" chosen before its sign-in method. Never sent. */
export function authLocationDraftKey(product: AtlassianProduct): string {
  return `__${product}_auth_location`;
}

export function authModeFields(
  product: AtlassianProduct,
  mode: AtlassianAuthMode,
  locale: Locale = "en",
): AuthModeFields {
  const fields = MODE_FIELDS[product][mode];
  const name = PRODUCT_LABEL[product];
  if (mode === "cloud_api_token") {
    const wiki = usesWikiPath(product) ? t(locale, ` The ${name} URL ends with /wiki.`, ` Die ${name}-URL endet auf /wiki.`) : "";
    return {
      ...fields,
      principalLabel: t(locale, "Atlassian account email", "E-Mail des Atlassian-Kontos"),
      secretLabel: t(locale, "API token", "API-Token"),
      label: "Atlassian Cloud",
      help: t(locale, `The email of the Atlassian account and an API token created at id.atlassian.com (Security, API tokens).${wiki}`,
        `Die E-Mail des Atlassian-Kontos und ein unter id.atlassian.com (Security, API tokens) erstelltes API-Token.${wiki}`),
    };
  }
  if (mode === "basic") {
    return {
      ...fields,
      principalLabel: t(locale, "Username", "Benutzername"),
      secretLabel: t(locale, "Password", "Passwort"),
      label: t(locale, "Username and password", "Benutzername und Passwort"),
      help: t(locale, `A ${name} account's username and password. Some installations turn basic sign-in off; then use a personal access token.`,
        `Benutzername und Passwort eines ${name}-Kontos. Manche Installationen deaktivieren diese Anmeldung; verwenden Sie dann ein persönliches Zugriffstoken.`),
    };
  }
  if (mode === "oidc_client_credentials") {
    const oidc = oidcText(locale);
    return {
      ...fields,
      principalLabel: oidc.clientIdLabel,
      secretLabel: oidc.clientSecretLabel,
      label: oidc.label,
      help: oidc.help,
    };
  }
  const token = t(locale, "Personal access token", "Persönliches Zugriffstoken");
  return {
    ...fields,
    principalLabel: "",
    secretLabel: token,
    label: token,
    help: t(locale, `A personal access token created in the ${name} profile (Personal access tokens). No username is needed.`,
      `Ein im ${name}-Profil erstelltes persönliches Zugriffstoken (Personal access tokens). Ein Benutzername ist nicht nötig.`),
  };
}

/** Every field the guided sign-in owns, so the generic panel and save loop leave them alone. */
export function authOwnedFields(product: AtlassianProduct): string[] {
  const fields = new Set<string>([
    authUrlField(product),
    authModeField(product),
  ]);
  for (const mode of AUTH_MODES) {
    const { principal, secret } = MODE_FIELDS[product][mode];
    if (principal) fields.add(principal);
    fields.add(secret);
  }
  for (const field of oidcSettingFields(atlassianOidcFields(product))) fields.add(field);
  return Array.from(fields);
}

export function locationOf(mode: AtlassianAuthMode): AtlassianLocation {
  return mode === "cloud_api_token" ? "cloud" : "own";
}

export function isMode(value: unknown): value is AtlassianAuthMode {
  return (
    typeof value === "string" &&
    (AUTH_MODES as readonly string[]).includes(value)
  );
}

export function text(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

/** The saved sign-in method: none when absent, unknown for a non-contract value. */
export function storedAuthMode(
  product: AtlassianProduct,
  connector: AdminConnector,
): StoredAuthMode {
  const raw = connector.public_fields?.[authModeField(product)];
  if (isMode(raw)) return raw;
  return raw !== undefined && raw !== null && raw !== "" ? "unknown" : "none";
}
