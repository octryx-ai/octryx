import type { GraphStatus } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { text, useLocale } from "../../../i18n/index";
import { graphStatusText } from "./changesText";

export function KnowledgeChangesGraphStatus({ status, product, toVersion, disabled, requested, onExtract, onRefresh }: {
  status: GraphStatus | null; product: string; toVersion: string; disabled: boolean; requested: string | null;
  onExtract: () => void; onRefresh: () => void;
}) {
  const locale = useLocale();
  const extractable = status?.extractable !== false;
  const target = `${product || text(locale, "product", "Produkt")} ${toVersion}`.trim();
  return (
    <div className="user-edit-panel__section">
      <div className="user-edit-panel__section-label">{text(locale, "Knowledge graph", "Wissensgraph")}</div>
      <div className="admin-panel__hint">
        {status ? graphStatusText(locale, status.episodes, status.pending_revisions)
          : text(locale, "Graph status unavailable.", "Status des Graphen nicht verfügbar.")}{" "}
        {extractable
          ? text(locale, "Extraction runs governed model calls for every section of the product version, in the background.",
            "Die Extraktion führt im Hintergrund kontrollierte Modellaufrufe für jeden Abschnitt der Produktversion aus.")
          : text(locale, "This installation cannot extract new versions.", "Diese Installation kann keine neuen Versionen extrahieren.")}
      </div>
      {requested ? (
        <div className="admin-panel__hint" role="status">
          {text(locale, `Extraction of ${requested} was requested.`, `Die Extraktion von ${requested} wurde angefordert.`)}
        </div>
      ) : null}
      <div className="phase20-sources__actions">
        <button type="button" className="admin-panel__action-btn" onClick={onExtract} disabled={disabled || !extractable}>
          {text(locale, `Extract ${target} into the graph`, `${target} in den Graphen extrahieren`)}
        </button>
        <button type="button" className="admin-panel__action-btn" onClick={onRefresh}>{text(locale, "Refresh", "Aktualisieren")}</button>
      </div>
    </div>
  );
}
