import { channelHelp } from "./channelHelp";
import { useId, useState, type Dispatch, type ReactNode, type SetStateAction } from "react";
import { text, useLocale } from "../../i18n/index";
import { channelFieldLabel, channelOptionLabel } from "./channelConfigText";
import type { AdminChannelConfigFieldRow } from "./channelTypes";

type AdminChannelConfigFieldsProps = {
  configFields: AdminChannelConfigFieldRow[];
  channelConfigJson: string;
  setChannelConfigJson: (value: string) => void;
  channelFormValues: Record<string, unknown>;
  setChannelFormValues: Dispatch<SetStateAction<Record<string, unknown>>>;
  secretFields?: Record<string, { has_value: boolean }>;
};

function isSecretField(field: AdminChannelConfigFieldRow) {
  const name = field.name.toLowerCase();
  return (
    Boolean(field.secret) ||
    name.includes("token") ||
    name.includes("secret") ||
    name.includes("password") ||
    name.includes("key")
  );
}

export function AdminChannelConfigFields({
  configFields,
  channelConfigJson,
  setChannelConfigJson,
  channelFormValues,
  setChannelFormValues,
  secretFields = {},
}: AdminChannelConfigFieldsProps) {
  const locale = useLocale();
  if (configFields.length === 0) {
    return (
      <textarea aria-label={text(locale, "Configuration JSON", "Konfiguration als JSON")}
        className="admin-panel__form-input"
        rows={10}
        value={channelConfigJson}
        onChange={(event) => setChannelConfigJson(event.target.value)}
        style={{ fontFamily: "monospace", fontSize: "var(--ds-text-sm)" }}
      />
    );
  }

  return (
    <div className="admin-panel__stack">
      {configFields.map((field) => (
        <ChannelConfigField
          key={field.name}
          field={field}
          value={channelFormValues[field.name]}
          setChannelFormValues={setChannelFormValues}
          secretFields={secretFields}
        />
      ))}
    </div>
  );
}

type FieldProps = {
  field: AdminChannelConfigFieldRow;
  value: unknown;
  setChannelFormValues: Dispatch<SetStateAction<Record<string, unknown>>>;
  secretFields: Record<string, { has_value: boolean }>;
};

function ChannelConfigField({ field, value, setChannelFormValues, secretFields }: FieldProps) {
  const locale = useLocale();
  const id = useId();
  const fieldLabel = channelFieldLabel(field.name, locale);
  const required = field.required ? (
    <span className="admin-form-field__required"> *</span>
  ) : null;

  return (
    <div className="admin-form-field">
      {field.type === "boolean" ? (
        <BooleanField id={id} field={field} value={value} setChannelFormValues={setChannelFormValues} fieldLabel={fieldLabel} required={required} />
      ) : (
        <>
          <label htmlFor={id} className="admin-form-field__label">
            {fieldLabel}
            {required}
          </label>
          <FieldInput id={id} field={field} value={value} setChannelFormValues={setChannelFormValues} secretFields={secretFields} />
        </>
      )}
      {field.type !== "boolean" && field.description ? (
        <div
          id={id + "-help"} className="admin-panel__cell--muted"
          style={{ fontSize: "var(--ds-text-xs)" }}
        >
          {channelHelp(locale, field.description)}
        </div>
      ) : null}
    </div>
  );
}

function BooleanField({
  id,
  field,
  value,
  setChannelFormValues,
  fieldLabel,
  required,
}: Omit<FieldProps, "secretFields"> & { id: string; fieldLabel: string; required: ReactNode }) {
  const locale = useLocale();
  return (
    <label className="admin-form-toggle-row">
      <div className="admin-form-toggle-copy">
        <span>
          {fieldLabel}
          {required}
        </span>
        {field.description ? (
          <div id={id + "-help"} className="admin-form-help">{channelHelp(locale, field.description)}</div>
        ) : null}
      </div>
      <button type="button" aria-label={fieldLabel} aria-describedby={field.description ? id + "-help" : undefined}
        className={`toggle-switch ${Boolean(value) ? "toggle-switch--on" : ""}`}
        onClick={() =>
          setChannelFormValues((prev) => ({
            ...prev,
            [field.name]: !Boolean(value),
          }))
        }
        role="switch"
        aria-checked={Boolean(value)}
      />
    </label>
  );
}

// Each kind returns its element directly (no wrapper component), so an input is reused when a field changes kind.
function FieldInput({ id, field, value, setChannelFormValues, secretFields }: FieldProps & { id: string }) {
  const [listDraft, setListDraft] = useState<string | null>(null);
  const input = { id, "aria-describedby": field.description ? id + "-help" : undefined, "aria-required": field.required };
  const locale = useLocale();
  const update = (next: unknown) => setChannelFormValues((prev) => ({ ...prev, [field.name]: next }));
  const shown = value === undefined || value === null ? "" : String(value);
  if (field.type === "number") {
    return (
      <input {...input}
        type="number"
        className="admin-panel__form-input"
        value={shown}
        onChange={(event) => update(event.target.value === "" ? "" : Number(event.target.value))}
      />
    );
  }
  if (field.type === "select" && field.options) {
    return (
      <select {...input} className="admin-panel__form-input" value={shown} onChange={(event) => update(event.target.value)}>
        {field.options.map((option) => (
          <option key={option} value={option}>
            {channelOptionLabel(field.name, option, locale)}
          </option>
        ))}
      </select>
    );
  }
  if (field.type === "list") {
    return (
      <input {...input}
        type="text"
        className="admin-panel__form-input"
        placeholder={text(locale, "comma-separated values", "Werte, durch Kommas getrennt")}
        value={listDraft ?? (Array.isArray(value) ? value.join(", ") : shown)}
        onBlur={() => setListDraft(null)}
        onChange={(event) => {
          const raw = event.target.value;
          setListDraft(raw);
          update(raw.split(",").map((entry) => entry.trim()).filter(Boolean));
        }}
      />
    );
  }
  const secret = isSecretField(field);
  return (
    <input {...input}
      type={secret ? "password" : "text"}
      autoComplete={secret ? "new-password" : undefined}
      className="admin-panel__form-input"
      placeholder={secret && secretFields[field.name]?.has_value
        ? text(locale, "Stored. Leave empty to keep it.", "Gespeichert. Leer lassen, um den Wert beizubehalten.") : undefined}
      value={shown}
      onChange={(event) => update(event.target.value)}
    />
  );
}
