import { text as t, useLocale } from "../../../i18n/index";
import type { ConnectorSecretRebind } from "../../secretRebind/useConnectorSecretRebind";
import { CredentialInput, FieldError } from "./ConnectorCredentialInput";
import { CLIENT_AUTH_METHODS, clientAuthLabel, oidcText } from "./oidcClientCredentialsModel";
import type { OidcFieldError, OidcFieldNames } from "./oidcClientCredentialsModel";

type Shared = {
  names: OidcFieldNames;
  draft: Record<string, string>;
  set: (field: string, value: string) => void;
  shown: (field: string) => OidcFieldError | null;
  id: (field: string) => string;
  rebind: Pick<ConnectorSecretRebind, "flow">;
};

// Shared client credentials use neutral placeholders.

/** The token endpoint, shown before the client id and secret. */
export function OidcTokenUrlField({ names, draft, set, shown, id, rebind }: Shared) {
  const words = oidcText(useLocale());
  return (
    <CredentialInput
      field={names.tokenUrl}
      label={words.tokenUrlLabel}
      type="url"
      value={draft[names.tokenUrl] ?? ""}
      placeholder="https://"
      help={words.tokenUrlHelp}
      error={shown(names.tokenUrl)}
      id={id}
      rebind={rebind}
      onChange={set}
    />
  );
}

/** Scope and audience (optional), then the client authentication method under "Advanced". */
export function OidcOptionalFields({ names, draft, set, shown, id, rebind }: Shared) {
  const locale = useLocale();
  const words = oidcText(locale);
  const clientAuth = draft[names.clientAuth] ?? "";
  return (
    <>
      <CredentialInput field={names.scope} label={words.scopeLabel} type="text" value={draft[names.scope] ?? ""}
        placeholder="" help={words.scopeHelp} error={shown(names.scope)} id={id} rebind={rebind} onChange={set} />
      <CredentialInput field={names.audience} label={words.audienceLabel} type="text" value={draft[names.audience] ?? ""}
        placeholder="" help={words.audienceHelp} error={shown(names.audience)} id={id} rebind={rebind} onChange={set} />
      <details className="connector-field" open={Boolean(clientAuth) && clientAuth !== CLIENT_AUTH_METHODS[0]}>
        <summary className="connector-field__label">{t(locale, "Advanced", "Erweitert")}</summary>
        <label className="connector-field__label" htmlFor={id(names.clientAuth)}>{words.clientAuthLabel}</label>
        <select id={id(names.clientAuth)} className="connector-field__input" value={clientAuth}
          onChange={(event) => set(names.clientAuth, event.target.value)}>
          <option value="">
            {t(locale, "Default (client id and secret in the request body)", "Standard (Client-ID und Client-Secret im Anfrageinhalt)")}
          </option>
          {CLIENT_AUTH_METHODS.map((method) => <option key={method} value={method}>{clientAuthLabel(method, locale)}</option>)}
        </select>
        <FieldError error={shown(names.clientAuth)} />
      </details>
    </>
  );
}
