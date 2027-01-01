// The provider fields of the Register OIDC provider form.
import type { Dispatch, SetStateAction } from "react";

import { text, useLocale } from "../../../i18n/index";
import type { NewOidcProvider } from "./oidcProviderDraft";

type FieldSpec = {
  key: keyof NewOidcProvider;
  label: [english: string, german: string];
  required?: boolean;
  secret?: boolean;
  placeholder?: [english: string, german: string];
};

const FIELDS: FieldSpec[] = [
  { key: "name", label: ["Provider name", "Anbietername"], required: true },
  { key: "issuerUrl", label: ["Issuer URL", "Aussteller-URL"] },
  { key: "discoveryUrl", label: ["Discovery URL (optional)", "Discovery-URL (optional)"],
    placeholder: ["e.g. https://login.example.com/.well-known/openid-configuration", "z. B. https://login.example.com/.well-known/openid-configuration"] },
  { key: "clientId", label: ["Client ID", "Client-ID"] },
  { key: "clientSecret", label: ["Client secret", "Client-Geheimnis"], secret: true, placeholder: ["Stored securely", "Wird sicher gespeichert"] },
  { key: "scopes", label: ["Scopes", "Scopes"] },
];

export function OidcProviderCreateFields({ value, onChange }: {
  value: NewOidcProvider;
  onChange: Dispatch<SetStateAction<NewOidcProvider>>;
}) {
  const locale = useLocale();
  return (
    <>
      {FIELDS.map((field) => (
        <label key={field.key} className="admin-panel__field">
          <span>{text(locale, ...field.label)}</span>
          <input
            type={field.secret ? "password" : undefined}
            className="admin-panel__input"
            required={field.required}
            value={value[field.key]}
            onChange={(event) =>
              onChange((current) => ({
                ...current,
                [field.key]: event.target.value,
              }))
            }
            autoComplete={field.secret ? "off" : undefined}
            placeholder={field.placeholder ? text(locale, ...field.placeholder) : undefined}
          />
        </label>
      ))}
    </>
  );
}
