import type { AdminConnector } from "../../../features/governance/adminPanelTypes.usersProviders";
import { text as t, type Locale } from "../../../i18n/index";
import {
  atlassianOidcFields,
  oidcSaveFields,
  oidcText,
} from "./oidcClientCredentialsModel";
import {
  authModeField,
  authModeFields,
  authUrlField,
  storedAuthMode,
  text,
  type AtlassianProduct,
} from "./atlassianAuthModes";
import { atlassianAuthView } from "./atlassianAuthView";

export function atlassianAuthSaveFields(
  product: AtlassianProduct,
  connector: AdminConnector,
  draft: Record<string, string>,
): Record<string, unknown> {
  const view = atlassianAuthView(product, connector, draft);
  const body: Record<string, unknown> = {};
  const url = text(draft[authUrlField(product)]);
  if (url) body[authUrlField(product)] = url;
  if (view.mode) {
    const fields = authModeFields(product, view.mode);
    body[authModeField(product)] = view.mode;
    if (fields.principal) {
      const principal = text(draft[fields.principal]);
      if (principal) body[fields.principal] = principal;
    }
    const secret = text(draft[fields.secret]);
    if (secret) body[fields.secret] = secret;
    if (view.mode === "oidc_client_credentials") {
      Object.assign(body, oidcSaveFields(atlassianOidcFields(product), draft, connector.public_fields));
    }
  }
  return body;
}

export function storedAuthSummary(
  product: AtlassianProduct,
  connector: AdminConnector,
  locale: Locale = "en",
): string {
  const stored = storedAuthMode(product, connector);
  if (stored === "none") return t(locale, "No sign-in method is saved yet.", "Noch keine Anmeldemethode gespeichert.");
  if (stored === "unknown")
    return t(locale, "The saved sign-in method is not recognised.", "Die gespeicherte Anmeldemethode ist unbekannt.");
  // German nouns keep their capital inside a sentence.
  const inSentence = (label: string) => (locale === "de" ? label : label.charAt(0).toLowerCase() + label.slice(1));
  const fields = authModeFields(product, stored, locale);
  const tokenUrl = atlassianOidcFields(product).tokenUrl;
  const missing = [
    stored === "oidc_client_credentials" &&
      !text(connector.public_fields?.[tokenUrl]) &&
      inSentence(oidcText(locale).tokenUrlLabel),
    fields.principal &&
      !text(connector.public_fields?.[fields.principal]) &&
      inSentence(fields.principalLabel),
    !connector.secret_status?.[fields.secret] &&
      inSentence(fields.secretLabel),
  ].filter(Boolean);
  const where =
    stored === "cloud_api_token"
      ? "Atlassian Cloud"
      : `${t(locale, "Own instance", "Eigene Instanz")} · ${fields.label}`;
  return missing.length
    ? t(locale, `Saved: ${where}, incomplete (missing ${missing.join(" and ")}).`,
      `Gespeichert: ${where}, unvollständig (es fehlt: ${missing.join(" und ")}).`)
    : t(locale, `Saved: ${where}.`, `Gespeichert: ${where}.`);
}
