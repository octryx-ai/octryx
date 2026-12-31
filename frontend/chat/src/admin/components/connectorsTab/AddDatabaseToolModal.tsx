import { text as t, useLocale, type Locale } from "../../../i18n/index";
import { SidePanel } from "../../../layout/SidePanel";

type AddDatabaseToolModalProps = {
  ctx: Record<string, unknown>;
};

type DatabaseToolForm = {
  connector_id: string;
  tool_name: string;
  display_name: string;
  allowed_roles: string;
  max_rows: string;
  timeout_seconds: string;
  description: string;
  sql_template: string;
  parameters_schema: string;
  row_level_security_rules: string;
};

type DatabaseConnectorOption = {
  id: string;
  name: string;
  db_type: string;
};

type TextField = Exclude<keyof DatabaseToolForm, "connector_id">;

// The text fields after the connector choice, in order: `rows` makes a monospace text area, `full` spans the grid.
type ToolField = { field: TextField; label: string; placeholder?: string; full?: boolean; rows?: number };

const toolFields = (locale: Locale): ToolField[] => [
  { field: "tool_name", label: t(locale, "Tool name", "Werkzeugname"), placeholder: "database_tool_customer_orders" },
  { field: "display_name", label: t(locale, "Display name", "Anzeigename"), placeholder: t(locale, "Customer orders", "Kundenbestellungen") },
  { field: "allowed_roles", label: t(locale, "Allowed roles", "Erlaubte Rollen"), placeholder: "admin, analyst" },
  { field: "max_rows", label: t(locale, "Max rows", "Maximale Zeilenzahl"), placeholder: "100" },
  { field: "timeout_seconds", label: t(locale, "Timeout seconds", "Zeitlimit in Sekunden"), placeholder: "30" },
  {
    field: "description", label: t(locale, "Description", "Beschreibung"), full: true,
    placeholder: t(locale, "Returns approved customer order rows", "Liefert freigegebene Zeilen zu Kundenbestellungen"),
  },
  {
    field: "sql_template", label: t(locale, "SQL template", "SQL-Vorlage"), full: true, rows: 5,
    placeholder: "select id, tenant_id, status from orders where status = :status",
  },
  { field: "parameters_schema", label: t(locale, "Parameter schema JSON", "Parameterschema (JSON)"), full: true, rows: 6 },
  {
    field: "row_level_security_rules", label: t(locale, "RLS rules (one per line)", "RLS-Regeln (eine pro Zeile)"), full: true, rows: 3,
    placeholder: "tenant_id = $user.id\nteam_name in $groups\ntenantid = $group.rls.tenantid",
  },
];

type FormProps = {
  form: DatabaseToolForm;
  setForm: (update: (prev: DatabaseToolForm) => DatabaseToolForm) => void;
};

function ToolTextField({ form, setForm, field, label, placeholder, full, rows }: FormProps & ToolField) {
  const onChange = (e: { target: { value: string } }) =>
    setForm((prev: DatabaseToolForm) => ({ ...prev, [field]: e.target.value }));
  return (
    <label className={full ? "admin-form-field admin-form-grid__full" : "admin-form-field"}>
      <span className="admin-form-field__label">{label}</span>
      {rows ? (
        <textarea
          className="admin-panel__form-input connector-form__textarea"
          rows={rows}
          value={form[field]}
          onChange={onChange}
          placeholder={placeholder}
        />
      ) : (
        <input className="admin-panel__form-input" value={form[field]} onChange={onChange} placeholder={placeholder} />
      )}
    </label>
  );
}

function DatabaseToolFields({ form, setForm, connectors }: FormProps & { connectors: DatabaseConnectorOption[] }) {
  const locale = useLocale();
  return (
    <div className="admin-form-grid">
      <label className="admin-form-field">
        <span className="admin-form-field__label">{locale === "de" ? "Verbindung" : "Connector"}</span>
        <select
          className="admin-panel__form-input"
          value={form.connector_id}
          onChange={(e) =>
            setForm((prev: DatabaseToolForm) => ({
              ...prev,
              connector_id: e.target.value,
            }))
          }
        >
          <option value="">{t(locale, "Select connector", "Connector auswählen")}</option>
          {connectors.map(
            (connector: DatabaseConnectorOption) => (
              <option key={connector.id} value={connector.id}>
                {connector.name} ({connector.db_type})
              </option>
            ),
          )}
        </select>
      </label>
      {toolFields(locale).map((entry) => (
        <ToolTextField key={entry.field} form={form} setForm={setForm} {...entry} />
      ))}
    </div>
  );
}

export function AddDatabaseToolModal({ ctx }: AddDatabaseToolModalProps) {
  const {
    databaseConnectors,
    databaseToolError,
    databaseToolForm,
    databaseToolSaving,
    handleCreateDatabaseTool,
    setDatabaseToolForm,
    setShowAddDatabaseTool,
    showAddDatabaseTool,
  } = ctx as Record<string, any>;
  const locale = useLocale();
  const addLabel = t(locale, "Add query tool", "Abfragewerkzeug hinzufügen");

  return (
    <>
      {/* Opened from a database's drawer: the layer keeps the side panel above that drawer. */}
      {showAddDatabaseTool && (
        <div className="automation-panel-layer">
        <SidePanel
          title={addLabel}
          onClose={() => setShowAddDatabaseTool(false)}
          testId="database-tool-add-panel"
          footer={(
            <>
              <button
                type="button"
                className="admin-panel__action-btn"
                onClick={() => setShowAddDatabaseTool(false)}
              >
                {t(locale, "Cancel", "Abbrechen")}
              </button>
              <button
                type="button"
                className="admin-panel__action-btn admin-panel__action-btn--primary"
                disabled={databaseToolSaving || !databaseToolForm.connector_id}
                onClick={() => void handleCreateDatabaseTool()}
              >
                {databaseToolSaving ? t(locale, "Creating…", "Wird erstellt…") : addLabel}
              </button>
            </>
          )}
        >
              <div className="admin-modal__stack">
                <DatabaseToolFields form={databaseToolForm} setForm={setDatabaseToolForm} connectors={databaseConnectors} />
                {databaseToolError ? (
                  <div className="admin-panel__error">{databaseToolError}</div>
                ) : null}
              </div>
        </SidePanel>
        </div>
      )}
    </>
  );
}
