import { text as t, useLocale } from "../../../i18n/index";
import { storedSecretPlaceholder } from "./credentialTexts";
import { databaseFieldText } from "./databaseFieldText";

type ManagedDatabaseConnectorFieldsProps = {
  connector: any;
  draft: Record<string, any>;
  setDatabaseConnectorDraftField: (
    connectorId: string,
    field: string,
    value: string,
  ) => void;
};

export function ManagedDatabaseConnectorFields({
  connector,
  draft,
  setDatabaseConnectorDraftField,
}: ManagedDatabaseConnectorFieldsProps) {
  const locale = useLocale();
  const words = databaseFieldText(locale);
  const set = (field: string) => (value: string) => setDatabaseConnectorDraftField(connector.id, field, value);
  const fileOrDriver = draft.db_type === "sqlite" ? "file_path" : "driver";
  return (
    <div className="connector-card__fields">
      <DraftField {...words.description} value={draft.description} onChange={set("description")} />
      <div className="connector-field">
        <label className="connector-field__label">{t(locale, "Type", "Typ")}</label>
        <select
          className="connector-field__input"
          value={draft.db_type}
          onChange={(e) => set("db_type")(e.target.value)}
        >
          <option value="postgresql">PostgreSQL</option>
          <option value="mysql">MySQL</option>
          <option value="mssql">MSSQL</option>
          <option value="sqlite">SQLite</option>
        </select>
      </div>
      <DraftField {...words.host} value={draft.host} onChange={set("host")} />
      <DraftField {...words.port} value={draft.port} onChange={set("port")} />
      <DraftField {...words.database} value={draft.database} onChange={set("database")} />
      <DraftField {...words.username} value={draft.username} onChange={set("username")} />
      <DraftField
        label={words.password.label}
        type="password"
        value={draft.password}
        onChange={set("password")}
        placeholder={connector.secret_status.password ? storedSecretPlaceholder(locale) : words.password.placeholder}
      />
      <DraftField
        label={words.dsn.label}
        value={draft.dsn}
        onChange={set("dsn")}
        placeholder={connector.secret_status.dsn
          ? t(locale, "Stored — leave blank to keep", "Gespeichert – zum Beibehalten leer lassen")
          : words.dsn.placeholder}
      />
      <DraftField {...words[fileOrDriver]} value={draft[fileOrDriver]} onChange={set(fileOrDriver)} />
    </div>
  );
}

function DraftField({
  label,
  type,
  value,
  onChange,
  placeholder,
}: {
  label: string;
  type?: "password";
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
}) {
  return (
    <div className="connector-field">
      <label className="connector-field__label">{label}</label>
      <input
        type={type}
        className="connector-field__input"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
      />
    </div>
  );
}
