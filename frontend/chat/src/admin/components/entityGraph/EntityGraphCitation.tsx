import { text, useLocale } from "../../../i18n/index";
import { safeSourceUrl } from "../../../features/evidence/answerSourceLinks";
import { originalContentUrl } from "../../../features/workspaceKnowledge/workspaceKnowledgeRequest";
import type { GraphEvidence } from "./entityGraphTypes";
import "./entity-graph-evidence.css";

function CodeOrigin({ repository }: { repository: NonNullable<GraphEvidence["repository"]> }) {
  const locale = useLocale();
  const indexed = repository.last_indexed_commit;
  return <div className="kg-code-origin">
    <code title={repository.commit}>{repository.path} @ {repository.commit.slice(0, 12)}</code>
    {indexed && indexed !== repository.commit
      && <span title={indexed}> · {text(locale, "Code index at", "Code-Index bei")} {indexed.slice(0, 12)}</span>}
  </div>;
}

/** Where a statement was read: the citation, its place in the source, and the links that open it. */
export function EntityGraphCitation({ evidence, workspaceId }: { evidence: GraphEvidence; workspaceId: string }) {
  const locale = useLocale();
  const website = evidence.source_url ? safeSourceUrl(evidence.source_url, window.location.origin) : null;
  const capturedSource = workspaceId && evidence.source_id && evidence.revision_id
    ? originalContentUrl(workspaceId, evidence.source_id, evidence.revision_id) : null;
  const unnamed = text(locale, "Source evidence", "Beleg aus einer Quelle");
  const citation = evidence.citation || evidence.source_title || unnamed;
  const place = [
    evidence.section && !citation.includes(evidence.section) ? `§ ${evidence.section}` : "",
    evidence.page && !citation.includes(`p. ${evidence.page}`) ? `${text(locale, "p.", "S.")} ${evidence.page}` : "",
    evidence.line ? `${text(locale, "line", "Zeile")} ${evidence.line}` : "",
  ].filter(Boolean);
  return <div className="admin-panel__note kg-evidence">
    <span className="kg-evidence__source" title={evidence.source_title || unnamed}>{citation}</span>
    {place.length ? <span className="kg-evidence__place">{place.join(" · ")}</span> : null}
    {evidence.repository && <CodeOrigin repository={evidence.repository} />}
    <div className="kg-evidence__links">
      {capturedSource
        ? <a href={capturedSource} target="_blank" rel="noopener noreferrer">{text(locale, "Open captured source", "Erfasste Quelle öffnen")}</a>
        : <span>{text(locale, "Captured source link unavailable", "Kein Link zur erfassten Quelle verfügbar")}</span>}
      {website ? <a href={website} target="_blank" rel="noopener noreferrer">{text(locale, "Original website", "Originale Website")}</a> : null}
    </div>
  </div>;
}
