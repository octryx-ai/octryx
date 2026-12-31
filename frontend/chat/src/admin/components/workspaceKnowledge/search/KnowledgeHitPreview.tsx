import { useEffect, useState } from "react";

import { SidePanel } from "../../../../layout/SidePanel";
import { workspaceKnowledgeApi } from "../../../../features/workspaceKnowledge/workspaceKnowledgeApi";
import { type EvidenceHit, type EvidenceWindow } from "../../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { hitDate, originKindOf } from "../../../../features/workspaceKnowledge/search/searchFacets";
import { useLocale } from "../../../../i18n/index";
import { evidenceLink, evidenceLinkText } from "./evidenceLink";
import { SearchTime } from "./SearchTime";
import { dateLabel, matchText, metaText, originText, placeText } from "./searchText";
import { SnippetMarkdown } from "./SnippetMarkdown";

type WindowState = { key: string; context: EvidenceWindow | null };

// The preview of a chosen hit: a side panel over the dimmed results, opened on demand, so the results
// keep the page's full width. The passage is highlighted between its neighbours, read with the reader's own access
// (…/evidence/{key}/window); when the window cannot be read the passage is shown alone.
export function KnowledgeHitPreview({ workspaceId, hit, onClose, terms, loadWindow = workspaceKnowledgeApi.evidenceWindow }: {
  workspaceId: string;
  hit: EvidenceHit;
  // The question's words, marked in the found passage.
  terms?: string[];
  onClose: () => void;
  loadWindow?: (workspaceId: string, evidenceKey: string) => Promise<EvidenceWindow | null>;
}) {
  const locale = useLocale();
  const [state, setState] = useState<WindowState | null>(null);
  useEffect(() => {
    let current = true;
    setState(null);
    Promise.resolve()
      .then(() => loadWindow(workspaceId, hit.evidence_key))
      .then((context) => { if (current) setState({ key: hit.evidence_key, context }); })
      .catch(() => { if (current) setState({ key: hit.evidence_key, context: null }); });
    return () => { current = false; };
  }, [workspaceId, hit.evidence_key, loadWindow]);
  const context = state?.key === hit.evidence_key ? state.context : null;
  const link = evidenceLink(workspaceId, hit);
  const date = hitDate(hit);
  const subtitle = [originText(locale, originKindOf(hit)), hit.container ?? "", placeText(locale, hit)].filter(Boolean).join(" · ");
  const details = [metaText(locale, hit), matchText(locale, hit, terms ?? [])].filter(Boolean).join(" · ");
  return (
    <SidePanel title={hit.source_title} subtitle={subtitle || undefined} onClose={onClose} testId="search-preview"
      footer={link ? <a className="admin-panel__action-btn admin-panel__action-btn--primary" href={link.href} target="_blank" rel="noopener noreferrer">
        {evidenceLinkText(locale, hit, link)}</a> : undefined}>
      <div className="knowledge-search__preview-body">
        {date ? <span className="knowledge-search__meta">{dateLabel(locale, date.label)} <SearchTime value={date.value} /></span> : null}
        {details ? <span className="knowledge-search__meta">{details}</span> : null}
        {context?.before.map((passage, index) => <SnippetMarkdown key={`b${index}`} text={passage} className="knowledge-search__context" />)}
        {/* The found passage, marked between its neighbours. */}
        <div className="knowledge-search__highlight" data-testid="preview-passage">
          <SnippetMarkdown text={context?.passage || hit.text} terms={terms} />
        </div>
        {context?.after.map((passage, index) => <SnippetMarkdown key={`a${index}`} text={passage} className="knowledge-search__context" />)}
      </div>
    </SidePanel>
  );
}
