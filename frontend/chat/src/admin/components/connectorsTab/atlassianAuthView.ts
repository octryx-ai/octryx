// Validation view of the Atlassian sign-in form: URL problems, chosen method, field errors.
import type { AdminConnector } from "../../../features/governance/adminPanelTypes.usersProviders";
import { text as t, type Locale } from "../../../i18n/index";
import { atlassianOidcFields, oidcSettingErrors } from "./oidcClientCredentialsModel";
import { missingValueText, newSecretText } from "./credentialTexts";
import {
  PRODUCT_LABEL,
  usesWikiPath,
  authLocationDraftKey,
  authModeField,
  authModeFields,
  authUrlField,
  isMode,
  locationOf,
  storedAuthMode,
  text,
  type AtlassianAuthMode,
  type AtlassianLocation,
  type AtlassianProduct,
  type StoredAuthMode,
} from "./atlassianAuthModes";

export type AuthFieldError = { message: string; live: boolean };

export type AtlassianAuthView = {
  product: AtlassianProduct;
  stored: StoredAuthMode;
  /** The chosen explicit method, or null (nothing chosen yet, or own instance without a method). */
  mode: AtlassianAuthMode | null;
  location: AtlassianLocation | null;
  /** The chosen method differs from the saved explicit (or unrecognised) one. */
  switching: boolean;
  /** Leaving the secret blank keeps the stored one. */
  secretKeepable: boolean;
  urlNote: string | null;
  /** The URL is Atlassian Cloud but Cloud is not chosen. */
  cloudSuggested: boolean;
  errors: Record<string, AuthFieldError>;
};

export function atlassianUrlProblem(
  product: AtlassianProduct,
  value: string,
  locale: Locale = "en",
): string | null {
  const name = PRODUCT_LABEL[product];
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    const example = `https://your-site.atlassian.net${usesWikiPath(product) ? "/wiki" : ""}`;
    return t(locale, `Enter a full URL such as ${example}.`, `Geben Sie eine vollständige URL ein, zum Beispiel ${example}.`);
  }
  if (url.protocol !== "https:" && url.protocol !== "http:") {
    return t(locale, `The ${name} URL must start with https:// (or http:// for an http-only installation).`,
      `Die ${name}-URL muss mit https:// beginnen (oder mit http:// bei einer reinen http-Installation).`);
  }
  if (url.username || url.password)
    return t(locale, "Remove the user name or password from the URL; enter credentials in the fields below.",
      "Entfernen Sie Benutzername und Passwort aus der URL; geben Sie Zugangsdaten in den Feldern unten ein.");
  if (!url.hostname) return t(locale, `The ${name} URL needs a host name.`, `Die ${name}-URL benötigt einen Hostnamen.`);
  if (url.search || url.hash)
    return t(locale, `Remove the query string or fragment from the ${name} URL.`,
      `Entfernen Sie Abfrageparameter und Fragment aus der ${name}-URL.`);
  return null;
}

function isCloudHost(value: string): boolean {
  try {
    return new URL(value).hostname.toLowerCase().endsWith(".atlassian.net");
  } catch {
    return false;
  }
}

function chosenMode(
  product: AtlassianProduct,
  draft: Record<string, string>,
): AtlassianAuthMode | null {
  const value = text(draft[authModeField(product)]);
  return isMode(value) ? value : null;
}

type AuthErrors = Record<string, AuthFieldError>;

/** Adds the base URL's error to `errors` and returns the URL's note (plain http). */
function urlCheck(
  product: AtlassianProduct,
  mode: AtlassianAuthMode | null,
  url: string,
  errors: AuthErrors,
  locale: Locale,
): string | null {
  const urlField = authUrlField(product);
  let urlNote: string | null = null;
  if (!url) {
    errors[urlField] = {
      message: t(locale, `Enter the ${PRODUCT_LABEL[product]} base URL.`, `Geben Sie die Basis-URL von ${PRODUCT_LABEL[product]} ein.`),
      live: false,
    };
  } else {
    const problem = atlassianUrlProblem(product, url, locale);
    if (problem) errors[urlField] = { message: problem, live: true };
    else {
      if (url.toLowerCase().startsWith("http://")) {
        urlNote = t(locale,
          "http sends the credentials unencrypted. Use https unless this installation only serves http; the egress policy decides which hosts are reachable.",
          "http überträgt die Zugangsdaten unverschlüsselt. Verwenden Sie https, ausser die Installation unterstützt nur http; die Egress-Richtlinie bestimmt, welche Hosts erreichbar sind.");
      }
      if (
        usesWikiPath(product) &&
        mode === "cloud_api_token" &&
        isCloudHost(url)
      ) {
        const path = new URL(url).pathname.replace(/\/+$/, "");
        if (!path.endsWith("/wiki")) {
          errors[urlField] = {
            message: t(locale, `A ${PRODUCT_LABEL[product]} Cloud URL ends with /wiki, for example https://your-site.atlassian.net/wiki.`,
              `Eine ${PRODUCT_LABEL[product]}-Cloud-URL endet auf /wiki, zum Beispiel https://your-site.atlassian.net/wiki.`),
            live: true,
          };
        }
      }
    }
  }
  return urlNote;
}

/** Adds the sign-in method's error when no method is chosen. */
function missingModeError(
  product: AtlassianProduct,
  stored: StoredAuthMode,
  location: AtlassianLocation | null,
  errors: AuthErrors,
  locale: Locale,
): void {
  const modeField = authModeField(product);
  if (location === "own") {
    errors[modeField] = {
      message: t(locale, "Choose how your own instance signs in.", "Wählen Sie die Anmeldemethode Ihrer eigenen Instanz."),
      live: false,
    };
  } else if (stored === "unknown") {
    errors[modeField] = {
      message: t(locale, "The saved sign-in method is not recognised. Choose one before saving.",
        "Die gespeicherte Anmeldemethode ist unbekannt. Wählen Sie vor dem Speichern eine aus."),
      live: true,
    };
  } else {
    errors[modeField] = {
      message: t(locale, `Choose how ${PRODUCT_LABEL[product]} signs in.`, `Wählen Sie die Anmeldemethode für ${PRODUCT_LABEL[product]}.`),
      live: false,
    };
  }
}

/** Adds the chosen method's field errors and returns whether a blank secret keeps the stored one. */
function modeFieldErrors(
  product: AtlassianProduct,
  connector: AdminConnector,
  draft: Record<string, string>,
  mode: AtlassianAuthMode,
  switching: boolean,
  errors: AuthErrors,
  locale: Locale,
): boolean {
  const fields = authModeFields(product, mode, locale);
  if (mode === "oidc_client_credentials") {
    Object.assign(errors, oidcSettingErrors(atlassianOidcFields(product), draft, locale));
  }
  if (fields.principal) {
    const principal = text(draft[fields.principal]);
    if (!principal) {
      errors[fields.principal] = {
        message: missingValueText(fields.principalLabel, locale),
        live: false,
      };
    } else if (mode === "cloud_api_token" && !principal.includes("@")) {
      errors[fields.principal] = {
        message: t(locale, "Atlassian Cloud signs in with the Atlassian account email address.",
          "Atlassian Cloud verwendet zur Anmeldung die E-Mail-Adresse des Atlassian-Kontos."),
        live: true,
      };
    }
  }
  const secretKeepable = Boolean(connector.secret_status?.[fields.secret]) && !switching;
  if (!text(draft[fields.secret]) && !secretKeepable) {
    errors[fields.secret] = {
      // "new" only where a stored secret exists but is not reused.
      message:
        switching
          ? newSecretText(fields.secretLabel, locale)
          : missingValueText(fields.secretLabel, locale),
      live: false,
    };
  }
  return secretKeepable;
}

export function atlassianAuthView(
  product: AtlassianProduct,
  connector: AdminConnector,
  draft: Record<string, string>,
  locale: Locale = "en",
): AtlassianAuthView {
  const stored = storedAuthMode(product, connector);
  const mode = chosenMode(product, draft);
  const draftLocation = text(draft[authLocationDraftKey(product)]);
  const location: AtlassianLocation | null = mode
    ? locationOf(mode)
    : draftLocation === "cloud" || draftLocation === "own"
      ? draftLocation
      : null;
  const switching =
    Boolean(mode) &&
    (stored === "unknown" || (isMode(stored) && stored !== mode));
  const errors: AuthErrors = {};

  const url = text(draft[authUrlField(product)]);
  const urlNote = urlCheck(product, mode, url, errors, locale);
  const cloudSuggested =
    Boolean(url) && isCloudHost(url) && location !== "cloud";

  let secretKeepable = false;
  if (!mode) missingModeError(product, stored, location, errors, locale);
  else secretKeepable = modeFieldErrors(product, connector, draft, mode, switching, errors, locale);

  return {
    product,
    stored,
    mode,
    location,
    switching,
    secretKeepable,
    urlNote,
    cloudSuggested,
    errors,
  };
}
