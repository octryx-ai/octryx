import { text, useLocale } from "../../../i18n/index";
import { readableCitation } from "../../../features/workspaceKnowledge/citationText";
import { CAPTURED_ORIGINAL_LABEL, factSourceLink } from "../../../features/workspaceKnowledge/factSourceLink";
import { sourceText, type ExploreFact } from "./exploreModel";
import "./relationship-source.css";

export function RelationshipSource({ fact }: { fact: ExploreFact }) {
  const locale = useLocale();
  const caption = sourceText(fact, readableCitation);
  const link = factSourceLink(fact, window.location.origin);
  if (!caption && !link) return <span className="knowledge-explore__muted">{text(locale, "No source", "Keine Quelle")}</span>;
  const full = fact.citation || fact.source_title;
  const place = fact.section && !caption.includes(fact.section) ? ` · § ${fact.section}` : "";
  return link
    ? <a className="relationship-source__link" href={link.href} target="_blank" rel="noopener noreferrer" title={full}
      onClick={(event) => event.stopPropagation()}>{caption || text(locale, "Open source", "Quelle öffnen")}{place}{link.captured ? ` · ${text(locale, CAPTURED_ORIGINAL_LABEL, "Erfasstes Original")}` : ""}</a>
    : <span title={full}>{caption}{place}</span>;
}
