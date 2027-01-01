import { text as t, useLocale } from "../../../i18n/index";
import { useAdminNavigation } from "../../../features/navigation/adminNavigation";

type ConnectorOverviewSectionProps = {
  ctx: Record<string, unknown>;
};

// Connector settings, reached from Connections: a way back, the page's name and its one action.
// No count line: the table says what is there. "Set up connector" adds a built-in connector's setup; new systems are
// added with Add connection on Connections. Since the "Set up connector" is a quiet link inside the
// page, beside its name, not a page-header button competing with Add connection.
export function ConnectorOverviewSection({
  ctx,
}: ConnectorOverviewSectionProps) {
  const {
    availableConnectors,
    setConnectorCatalogSearch,
    setShowAddConnector,
  } = ctx as Record<string, any>;
  const locale = useLocale();
  const { openAdminTab } = useAdminNavigation();

  return (
    <div className="connector-settings__head">
      <button type="button" className="admin-panel__action-btn" onClick={() => openAdminTab("adminConnections")}
        data-testid="connector-settings-back">
        {t(locale, "← Connections", "← Verbindungen")}
      </button>
      <h2 className="connector-settings__title">{t(locale, "Connector settings", "Connector-Einstellungen")}</h2>
      <button
        type="button"
        className="ds-link-button connector-settings__setup"
        onClick={() => {
          setConnectorCatalogSearch("");
          setShowAddConnector(true);
        }}
        disabled={availableConnectors.length === 0}
        title={availableConnectors.length === 0
          ? t(locale, "Every built-in connector is set up.", "Alle integrierten Connectors sind eingerichtet.")
          : t(locale, "Set up a built-in connector from the catalog", "Einen integrierten Connector aus dem Katalog einrichten")}
        data-testid="connector-add"
      >
        {t(locale, "Set up a built-in connector", "Integrierten Connector einrichten")}
      </button>
    </div>
  );
}
