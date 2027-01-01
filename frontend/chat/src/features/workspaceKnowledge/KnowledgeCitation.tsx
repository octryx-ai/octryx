import { citationPlace, readableCitation, sectionPath } from "./citationText";
import { CAPTURED_ORIGINAL_LABEL } from "./factSourceLink";
import { originalContentUrl } from "./workspaceKnowledgeRequest";

// A hit read through a binding belongs to another workspace that authorizes its own originals.
export type CitationOriginal = { workspaceId: string; sourceId: string; revisionId: string };

type Props = {
  title: string;
  url: string | null;
  // The url opens the captured file, not the website it came from.
  captured?: boolean;
  citation: string;
  section?: string | null;
  original?: CitationOriginal | null;
  titleShown?: boolean;
};

export function KnowledgeCitation({ title, url, captured, citation: full, section: fullSection, original, titleShown }: Props) {
  const citation = readableCitation(titleShown ? citationPlace(full, title) : full);
  const section = fullSection && titleShown ? sectionPath(fullSection, title) : fullSection;
  return (
    <div style={{ fontSize: "var(--ds-text-xs)", color: "var(--muted)", marginTop: "0.25rem", overflowWrap: "anywhere" }}>
      {url ? (
        <a href={url} target="_blank" rel="noopener noreferrer" title={full}>
          {citation}{captured ? ` · ${CAPTURED_ORIGINAL_LABEL}` : ""}
        </a>
      ) : original ? (
        <>
          <span title={full}>{citation}</span>{" · "}
          <a href={originalContentUrl(original.workspaceId, original.sourceId, original.revisionId)}
            target="_blank" rel="noopener noreferrer">Open original</a>
        </>
      ) : (
        <span title={full}>{citation}</span>
      )}
      {section && !citation.includes(section) ? <span> · § {section}</span> : null}
    </div>
  );
}
