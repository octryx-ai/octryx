import { text, useLocale } from "../../../i18n/index";
import { healthPhrase, healthTone } from "../../utils/healthPhrase";
import { ManagedDatabaseConnectorFields } from "./ManagedDatabaseConnectorFields";

type ManagedDatabaseConnectorCardProps = {
  connector: any;
  ctx: Record<string, unknown>;
  // Rendered in the Databases drawer (no header; the grid card opens the drawer).
  inDrawer?: boolean;
};

function getDatabaseColor(dbType: string) {
  if (dbType === "postgresql") return "#2563eb";
  if (dbType === "mysql") return "#0f766e";
  if (dbType === "mssql") return "#7c3aed";
  return "#475569";
}

type PartProps = { connector: any; ctx: Record<string, unknown> };

export function ManagedDatabaseConnectorCard({
  connector,
  ctx,
  inDrawer = false,
}: ManagedDatabaseConnectorCardProps) {
  const { expandedDatabaseConnector } = ctx as Record<string, any>;
  const isOpen = expandedDatabaseConnector === connector.id;
  if (inDrawer) return <DatabaseConnectorBody connector={connector} ctx={ctx} />;

  return (
    <div
      className={`connector-card ${isOpen ? "connector-card--open" : ""} connector-card--configured`}
    >
      <DatabaseConnectorHeader connector={connector} ctx={ctx} isOpen={isOpen} />
      {isOpen && <DatabaseConnectorBody connector={connector} ctx={ctx} />}
    </div>
  );
}

function DatabaseConnectorBody({ connector, ctx }: PartProps) {
  const locale = useLocale();
  const {
    databaseConnectorError, databaseConnectorSaving, databaseConnectorTestBusy, databaseTools, getDatabaseConnectorDraft,
    handleDeleteDatabaseTool, handleSaveDatabaseConnector, handleTestDatabaseConnector, openCreateDatabaseTool,
    setDatabaseConnectorDraftField,
  } = ctx as Record<string, any>;
  const draft = getDatabaseConnectorDraft(connector);
  const connectorTools = databaseTools.filter(
    (tool: any) => tool.connector_id === connector.id,
  );
  return (
    <div className="connector-card__body">
      <p className="connector-card__description">
        {locale === "de" ? "Vordefinierte Abfragen mit Regeln auf Zeilenebene einrichten, etwa" : "Register predefined query tools with row-level rules such as"}{" "}
        <code>tenant_id = $user.id</code>{locale === "de" ? " oder" : " or"}{" "}
        <code>tenantid = $group.rls.tenantid</code>.
      </p>
      <ManagedDatabaseConnectorFields
        connector={connector}
        draft={draft}
        setDatabaseConnectorDraftField={setDatabaseConnectorDraftField}
      />
      <DatabaseToolList connectorTools={connectorTools} onDelete={handleDeleteDatabaseTool} />
      {databaseConnectorError ? (
        <div className="admin-panel__error">{databaseConnectorError}</div>
      ) : null}
      <div className="connector-card__actions">
        <button
          type="button"
          className="admin-panel__action-btn admin-panel__action-btn--primary"
          disabled={databaseConnectorSaving}
          onClick={() => void handleSaveDatabaseConnector(connector)}
        >
          {databaseConnectorSaving ? text(locale, "Saving…", "Wird gespeichert…") : text(locale, "Save", "Speichern")}
        </button>
        <button
          type="button"
          className="admin-panel__action-btn"
          disabled={databaseConnectorTestBusy === connector.id}
          onClick={() => void handleTestDatabaseConnector(connector.id)}
        >
          {databaseConnectorTestBusy === connector.id
            ? text(locale, "Testing…", "Wird getestet…")
            : text(locale, "Test Connection", "Verbindung testen")}
        </button>
        <button
          type="button"
          className="admin-panel__action-btn"
          onClick={() => openCreateDatabaseTool(connector.id)}
        >
          {locale === "de" ? "Abfragewerkzeug hinzufügen" : "Add Query Tool"}
        </button>
      </div>
    </div>
  );
}

function DatabaseToolList({ connectorTools, onDelete }: { connectorTools: any[]; onDelete: (id: string, name: string) => unknown }) {
  const locale = useLocale();
  const handleDeleteDatabaseTool = onDelete;
  return (
    <div className="connector-card__tools">
      <div className="connector-card__tools-label">{locale === "de" ? "Datenbankwerkzeuge" : "Database tools"}</div>
      {connectorTools.length === 0 ? (
        <div className="connector-card__health-empty">
          {locale === "de" ? "Noch keine Abfragewerkzeuge eingerichtet." : "No query tools registered yet."}
        </div>
      ) : (
        <div className="connector-card__tools-list">
          {connectorTools.map((tool: any) => (
            <div key={tool.id} className="connector-tool">
              <span className="connector-tool__name">
                {tool.tool_name}
              </span>
              <span className="connector-tool__desc">
                {tool.description || "No description"}{locale === "de" ? " · Zeilen" : " · rows"}{" "}
                {tool.max_rows}{locale === "de" ? " · Zeitlimit " : " · timeout "}{tool.timeout_seconds}s
              </span>
              <span className="connector-tool__desc">
                RLS:{" "}
                {tool.row_level_security_rules.length
                  ? tool.row_level_security_rules.join(" | ")
                  : "none"}
              </span>
              <button
                type="button"
                className="admin-panel__danger-btn"
                onClick={() =>
                  void handleDeleteDatabaseTool(tool.id, tool.tool_name)
                }
              >
                {locale === "de" ? "Löschen" : "Delete"}
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function DatabaseConnectorHeader({ connector, ctx, isOpen }: PartProps & { isOpen: boolean }) {
  const locale = useLocale();
  const { databaseConnectorTestResult, handleExpandDatabaseConnector } = ctx as Record<string, any>;
  const testResult = databaseConnectorTestResult[connector.id];
  const dbColor = getDatabaseColor(connector.db_type);
  return (
    <div
      className="connector-card__header"
      onClick={() => handleExpandDatabaseConnector(connector)}
    >
      <div className="connector-card__icon" style={{ background: dbColor }}>
        <span className="connector-card__icon-fallback">DB</span>
      </div>
      <div className="connector-card__info">
        <div className="connector-card__name-row">
          <div className="connector-card__name">{connector.name}</div>
          <span className="connector-card__meta-badge">
            {connector.db_type}
          </span>
          <span className="connector-card__meta-badge">
            {connector.tool_count}{locale === "de" ? " Werkzeug" : " tool"}{connector.tool_count === 1 ? "" : "s"}
          </span>
        </div>
        <div
          className={`connector-card__status ${connector.is_active && healthTone(connector.health) === "ok" ? "connector-card__status--ok" : ""}`}
        >
          {healthPhrase(connector.health, connector.is_active)}
        </div>
        <div className="connector-card__meta">
          {connector.description || text(locale, "Managed read-only database connector.", "Verwaltete Datenbankverbindung mit Lesezugriff.")}
        </div>
        <div className="connector-card__meta">
          Host:{" "}
          {String(connector.public_fields.host || connector.public_fields.file_path || "configured")}{" "}
          {locale === "de" ? "· Passwort " : "· password "}{connector.secret_status.password ? " stored" : " empty"}{" "}
          · dsn {connector.secret_status.dsn ? " stored" : " empty"}
        </div>
        {testResult ? (
          <div className="connector-card__meta">
            {testResult.ok ? text(locale, "Healthy", "Verfügbar") : text(locale, "Failed", "Fehlgeschlagen")} · {testResult.summary}
            {testResult.details ? ` · ${testResult.details}` : ""}
          </div>
        ) : null}
      </div>
      <div
        className="connector-card__header-right"
        onClick={(e) => e.stopPropagation()}
      >
        <svg
          className={`provider-card__chevron ${isOpen ? "provider-card__chevron--open" : ""}`}
          viewBox="0 0 20 20"
          aria-hidden="true"
        >
          <path d="M5 8l5 5 5-5" />
        </svg>
      </div>
    </div>
  );
}
