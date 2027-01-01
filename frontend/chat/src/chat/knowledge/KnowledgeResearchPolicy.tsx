import { text, useLocale } from "../../i18n/index";
import type { WebSearchOverview } from "../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { ResearchProviderSetup } from "./ResearchProviderSetup";
import { providerDisplayName, providerSummary } from "./researchSourceRows";

// "confidential" → "Confidential" (a data class in words).
const classWords = (value: string) => value.charAt(0).toUpperCase() + value.slice(1).replace(/_/g, " ");

// The workspace's search mode and provider. The mode stays visible; the provider's name, check and diagnostics sit
// in a collapsed section whose summary carries the provider status. What the modes mean, the platform blocklist and
// the provider check are explained in the page help (help/knowledge/knowledgeResearch.md), not on the page.
// Changing the mode and checking the provider need the workspace author role; the server enforces it.
export function KnowledgeResearchPolicy({ overview, mayAuthor, busy, problem = null, onMode, onCanary }: {
  overview: WebSearchOverview;
  // Why the last provider check failed; shown beside the mode with a way to repeat it.
  problem?: string | null;
  mayAuthor: boolean;
  busy: boolean;
  onMode: (mode: WebSearchOverview["mode"]) => void;
  onCanary: () => void;
}) {
  const locale = useLocale();
  const provider = overview.provider;
  const summary = providerSummary(provider, locale);
  const recorded = provider.name && provider.state !== "ok" && provider.quarantine_reason
    ? `${text(locale, "Search provider", "Suchanbieter")} ${summary.stateLabel.toLowerCase()}: ${provider.quarantine_reason}` : null;
  const trouble = problem ?? recorded;
  return (
    <div className="knowledge-research__policy">
      {mayAuthor ? (
        <div className="knowledge-contribution__inline" role="radiogroup" aria-label={text(locale, "Search mode", "Suchmodus")}>
          <label><input type="radio" name="knowledge-research-mode" checked={overview.mode === "open"} disabled={busy}
            onChange={() => onMode("open")} /> {text(locale, "Open (blocked websites excluded)", "Offen (ausser gesperrte Websites)")}</label>
          <label><input type="radio" name="knowledge-research-mode" checked={overview.mode === "trusted_only"} disabled={busy}
            onChange={() => onMode("trusted_only")} /> {text(locale, "Approved websites only", "Nur freigegebene Websites")}</label>
        </div>
      ) : null}
      {!mayAuthor ? <p className="admin-panel__note" data-testid="research-mode">
        {text(locale, "Search mode", "Suchmodus")}: {overview.mode === "trusted_only" ? text(locale, "Approved websites only", "Nur freigegebene Websites") : text(locale, "Open (blocked websites excluded)", "Offen (ausser gesperrte Websites)")}</p> : null}
      {trouble ? <div className="knowledge-research__check" role="alert" data-testid="research-provider-problem">
        <span>{trouble}</span>
        {mayAuthor ? <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={onCanary}>{text(locale, "Check again", "Erneut prüfen")}</button> : null}
      </div> : null}
      {!provider.name ? <ResearchProviderSetup overview={overview} mayAuthor={mayAuthor} />
        : <details className={`knowledge-research__provider${summary.attention ? " knowledge-research__provider--attention" : ""}`}>
        <summary>{summary.text}</summary>
        <div className="knowledge-research__provider-body">
          <div className="knowledge-contribution__inline">
            <span>{text(locale, "Search provider", "Suchanbieter")}: <strong>{providerDisplayName(provider.name)}</strong></span>
            <span className={`admin-panel__badge ${summary.badge}`}>{summary.stateLabel}</span>
            {provider.quarantine_reason ? <span className="admin-panel__cell--muted">{provider.quarantine_reason}</span> : null}
            {mayAuthor ? <button type="button" className="admin-panel__action-btn" disabled={busy}
              onClick={onCanary}>{text(locale, "Check provider", "Anbieter prüfen")}</button> : null}
          </div>
          {provider.data_policy_class ? <p className="admin-panel__note">{text(locale, "Queries may contain workspace data up to", "Anfragen dürfen Workspace-Daten bis zu dieser Klasse enthalten")} {classWords(provider.data_policy_class)}.</p> : null}
          <p className="admin-panel__note">{text(locale, "Platform blocklist", "Sperrliste der Plattform")}: {overview.blocklist_version}</p>
        </div>
      </details>}
    </div>
  );
}
