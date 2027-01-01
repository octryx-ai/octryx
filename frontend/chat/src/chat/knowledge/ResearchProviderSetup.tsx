import { useId, useState } from "react";
import type { WebSearchOverview } from "../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { text, useLocale } from "../../i18n/index";

// The one notice while no search provider is set up. The provider and its key are server settings
// (backend/app/services/web_search/providers.py), so the button shows the steps instead of a form that cannot save.
export function ResearchProviderSetup({ overview, mayAuthor }: { overview: WebSearchOverview; mayAuthor: boolean }) {
  const locale = useLocale();
  const stepsId = useId();
  const [open, setOpen] = useState(false);
  const reason = overview.provider.quarantine_reason;
  return (
    <>
      <div className="knowledge-research__check" data-testid="research-provider-missing">
        <span role="status">{text(locale, "No search provider is configured, so web search and research cannot search.",
          "Kein Suchanbieter eingerichtet. Websuche und Recherche sind nicht verfügbar.")}{reason ? ` ${reason}` : ""}</span>
        {mayAuthor ? <button type="button" className="admin-panel__action-btn" aria-expanded={open} aria-controls={open ? stepsId : undefined}
          onClick={() => setOpen(!open)}>{text(locale, "Set up search provider", "Suchanbieter einrichten")}</button> : null}
      </div>
      {open && mayAuthor ? <div id={stepsId} className="knowledge-research__provider" data-testid="research-provider-steps">
        <p className="admin-panel__note">{text(locale, "The provider is set on the server by an instance administrator:",
          "Den Suchanbieter richtet die Instanzadministration auf dem Server ein:")}</p>
        <ol className="knowledge-research__steps">
          <li>{text(locale, "Set the key of one provider:", "Schlüssel eines Anbieters setzen:")}{" "}
            <code>TAVILY_API_KEY</code> {text(locale, "or", "oder")} <code>EXA_API_KEY</code></li>
          <li>{text(locale, "With both keys, choose the provider:", "Bei zwei Schlüsseln den Anbieter wählen:")}{" "}
            <code>OCTRYX_WEB_SEARCH_PROVIDER</code></li>
          <li>{text(locale, "Restart the backend and reload this page.", "Backend neu starten und diese Seite neu laden.")}</li>
        </ol>
      </div> : null}
      <p className="admin-panel__note">{text(locale, "Platform blocklist", "Sperrliste der Plattform")}: {overview.blocklist_version}</p>
    </>
  );
}
