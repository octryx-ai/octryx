import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { text, useLocale } from "../../../i18n/index";

export function KnowledgeFirstSource() {
  const { openAdminTab } = useAdminNavigation();
  const locale = useLocale();
  return (
    <p className="knowledge-sources__notice" data-testid="knowledge-first-source">
      {text(locale, "Sources read through a connection, set up in", "Quellen lesen über eine Verbindung, eingerichtet unter")}{" "}
      <a href="/chat?area=admin&tab=adminConnections"
        onClick={(event) => { event.preventDefault(); openAdminTab("adminConnections"); }}>{text(locale, "Admin › Connections", "Admin › Verbindungen")}</a>.
    </p>
  );
}
