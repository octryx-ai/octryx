import type { ReactNode } from "react";
import { text as t, useLocale } from "../../../i18n/index";
import { SidePanel } from "../../../layout/SidePanel";
import { databaseFieldText } from "./databaseFieldText";

type AddDatabaseConnectorModalProps = {
  ctx: Record<string, unknown>;
};

type DatabaseConnectorForm = {
  name: string;
  db_type: string;
  host: string;
  port: string;
  database: string;
  username: string;
  password: string;
  dsn: string;
  file_path: string;
  driver: string;
  description: string;
};

type SetDatabaseConnectorForm = (update: (prev: DatabaseConnectorForm) => DatabaseConnectorForm) => void;

// The plain text fields after Type, in display order (Name, Type, File path/Driver and Description are rendered apart).
const TEXT_FIELDS_AFTER_TYPE = ["host", "port", "database", "username", "password", "dsn"] as const;

type FieldProps = { form: DatabaseConnectorForm; setForm: SetDatabaseConnectorForm };

function DatabaseTextField({ form, setForm, field, label, placeholder, type, className = "admin-form-field" }: FieldProps & {
  field: keyof DatabaseConnectorForm; label: string; placeholder: string; type?: string; className?: string;
}) {
  return (
    <label className={className}>
      <span className="admin-form-field__label">{label}</span>
      <input
        type={type}
        className="admin-panel__form-input"
        value={form[field]}
        onChange={(e) =>
          setForm(
            (prev: DatabaseConnectorForm) => ({
              ...prev,
              [field]: e.target.value,
            }),
          )
        }
        placeholder={placeholder}
      />
    </label>
  );
}

function DatabaseTypeField({ form, setForm }: FieldProps) {
  return (
    <label className="admin-form-field">
      <span className="admin-form-field__label">{t(useLocale(), "Type", "Typ")}</span>
      <select
        className="admin-panel__form-input"
        value={form.db_type}
        onChange={(e) =>
          setForm(
            (prev: DatabaseConnectorForm) => ({
              ...prev,
              db_type: e.target.value,
            }),
          )
        }
      >
        <option value="postgresql">PostgreSQL</option>
        <option value="mysql">MySQL</option>
        <option value="mssql">MSSQL</option>
        <option value="sqlite">SQLite</option>
      </select>
    </label>
  );
}

// SQLite takes a file path; every other type an optional driver, in the same place.
function DatabaseFileOrDriverField({ form, setForm }: FieldProps) {
  const sqlite = form.db_type === "sqlite";
  const words = databaseFieldText(useLocale())[sqlite ? "file_path" : "driver"];
  return (
    <label className="admin-form-field">
      <span className="admin-form-field__label">
        {words.label}
      </span>
      <input
        className="admin-panel__form-input"
        value={
          sqlite
            ? form.file_path
            : form.driver
        }
        onChange={(e) =>
          setForm(
            (prev: DatabaseConnectorForm) =>
              prev.db_type === "sqlite"
                ? { ...prev, file_path: e.target.value }
                : { ...prev, driver: e.target.value },
          )
        }
        placeholder={words.placeholder}
      />
    </label>
  );
}

function DatabaseConnectorFields({ form, setForm, error }: FieldProps & { error: ReactNode }) {
  const shared = { form, setForm };
  const words = databaseFieldText(useLocale());
  return (
    <div className="admin-modal__stack">
      <div className="admin-form-grid">
        <DatabaseTextField {...shared} field="name" label="Name" placeholder="customer-postgres" />
        <DatabaseTypeField {...shared} />
        {TEXT_FIELDS_AFTER_TYPE.map((field) => (
          <DatabaseTextField key={field} {...shared} field={field} {...words[field]} type={field === "password" ? "password" : undefined} />
        ))}
        <DatabaseFileOrDriverField {...shared} />
        <DatabaseTextField {...shared} field="description" {...words.description}
          className="admin-form-field admin-form-grid__full" />
      </div>
      {error ? (
        <div className="admin-panel__error">
          {error}
        </div>
      ) : null}
    </div>
  );
}

export function AddDatabaseConnectorModal({
  ctx,
}: AddDatabaseConnectorModalProps) {
  const {
    databaseConnectorError,
    databaseConnectorForm,
    databaseConnectorSaving,
    handleCreateDatabaseConnector,
    setDatabaseConnectorForm,
    setShowAddDatabaseConnector,
    showAddDatabaseConnector,
  } = ctx as Record<string, any>;
  const locale = useLocale();
  const addLabel = t(locale, "Add database", "Datenbank hinzufügen");

  return (
    <>
      {showAddDatabaseConnector && (
        <SidePanel
          title={addLabel}
          onClose={() => setShowAddDatabaseConnector(false)}
          testId="database-add-panel"
          footer={(
            <>
              <button
                type="button"
                className="admin-panel__action-btn"
                onClick={() => setShowAddDatabaseConnector(false)}
              >
                {t(locale, "Cancel", "Abbrechen")}
              </button>
              <button
                type="button"
                className="admin-panel__action-btn admin-panel__action-btn--primary"
                disabled={databaseConnectorSaving}
                onClick={() => void handleCreateDatabaseConnector()}
              >
                {databaseConnectorSaving ? t(locale, "Creating…", "Wird erstellt…") : addLabel}
              </button>
            </>
          )}
        >
          <DatabaseConnectorFields
            form={databaseConnectorForm}
            setForm={setDatabaseConnectorForm}
            error={databaseConnectorError}
          />
        </SidePanel>
      )}
    </>
  );
}
