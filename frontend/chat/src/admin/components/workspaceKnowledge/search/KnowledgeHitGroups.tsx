import { useEffect, useId, useRef, useState } from "react";

import { type EvidenceHit } from "../../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { groupPresented, hitDate, originKindOf, type NumberedHit } from "../../../../features/workspaceKnowledge/search/searchFacets";
import { text, useLocale } from "../../../../i18n/index";
import { evidenceLink, evidenceLinkText } from "./evidenceLink";
import { SearchTime } from "./SearchTime";
import { dateLabel, matchText, metaText, originText, placeText } from "./searchText";
import { excerptFor } from "./snippet";
import { SnippetMarkdown } from "./SnippetMarkdown";

// The results grouped by the system they come from, each hit with its
// number on the page, title, space or project, a labelled date and the part of the passage with the question's
// words, marked. No score, revision or character offsets: the order is the ranking.
// Further versions of one page sit folded under it, further passages of the same page under its best
// one; a cited or chosen passage opens its fold. "Preview" opens the hit in a side panel.
export function KnowledgeHitGroups({ shown, workspaceId, selectedKey, onSelect, labelledBy, terms = [] }: {
  shown: NumberedHit[];
  workspaceId: string;
  selectedKey: string | null;
  onSelect: (hit: EvidenceHit) => void;
  labelledBy?: string;
  terms?: string[];
}) {
  const locale = useLocale();
  const groups = groupPresented(shown);
  const single = groups.length === 1;
  return (
    <div className="knowledge-search__groups" data-testid="search-groups">
      {groups.map((group) => {
        const label = originText(locale, group.kind);
        return (
          <section key={group.kind || "sources"} className="knowledge-search__group" aria-label={single ? undefined : label}>
            {single ? null : <h3 className="knowledge-search__group-head">{label} <span className="knowledge-search__count">{group.hits.length}</span></h3>}
            <ol className="knowledge-search__list" aria-labelledby={single ? labelledBy : undefined}>
              {group.hits.map((entry) => (
                <KnowledgeHitRow key={entry.hit.evidence_key} entry={entry} workspaceId={workspaceId} terms={terms}
                  selectedKey={selectedKey} onSelect={onSelect} />
              ))}
            </ol>
          </section>
        );
      })}
    </div>
  );
}

function HitDateText({ hit }: { hit: EvidenceHit }) {
  const locale = useLocale();
  const date = hitDate(hit);
  return date ? <>{dateLabel(locale, date.label)} <SearchTime value={date.value} /></> : null;
}

function KnowledgeHitRow({ entry, workspaceId, terms, selectedKey, onSelect }: {
  entry: NumberedHit; workspaceId: string; terms: string[]; selectedKey: string | null; onSelect: (hit: EvidenceHit) => void;
}) {
  const locale = useLocale();
  const { hit, number, older } = entry;
  const passages = entry.passages ?? [];
  const id = useId();
  const row = useRef<HTMLLIElement>(null);
  const collapsing = useRef(false);
  const [expanded, setExpanded] = useState(false);
  const [versionsOpen, setVersionsOpen] = useState(false);
  const [passagesOpen, setPassagesOpen] = useState(false);
  const passageChosen = passages.some((passage) => passage.evidence_key === selectedKey);
  const versionChosen = older.some((version) => version.evidence_key === selectedKey);
  // A citation marker or preview choosing a folded passage or version shows it where it sits.
  useEffect(() => { if (passageChosen) setPassagesOpen(true); }, [passageChosen]);
  useEffect(() => { if (versionChosen) setVersionsOpen(true); }, [versionChosen]);
  const excerpt = excerptFor(hit.text, terms);
  // The excerpt is bounded (snippet.ts); the full passage opens on demand.
  const expandable = excerpt !== hit.text.trim();
  const selected = selectedKey === hit.evidence_key || passageChosen || versionChosen;
  const code = hit.repository ? `${hit.repository.path} @ ${hit.repository.commit.slice(0, 12)}` : "";
  const meta = [hit.container ?? "", metaText(locale, hit), code, placeText(locale, hit)].filter(Boolean).join(" · ");
  const date = hitDate(hit);
  const why = matchText(locale, hit, terms);
  // Collapsing a long passage keeps its row in view instead of leaving the reader further down the list.
  useEffect(() => {
    if (!collapsing.current) return;
    collapsing.current = false;
    row.current?.scrollIntoView?.({ block: "nearest" });
  }, [expanded]);
  const toggle = () => { collapsing.current = expanded; setExpanded(!expanded); };
  return (
    <li ref={row} className={`knowledge-search__hit${selected ? " knowledge-search__hit--selected" : ""}`} value={number}
      data-kind={originKindOf(hit) || undefined}>
      <article aria-labelledby={`${id}-title`}>
        <h3 id={`${id}-title`} className="knowledge-search__hit-title">
          <span className="knowledge-search__hit-number" aria-hidden="true">{number}</span>{hit.source_title}
        </h3>
        {meta || date ? (
          <p className="knowledge-search__meta">
            {meta}{date ? <>{meta ? " · " : ""}<HitDateText hit={hit} /></> : null}
          </p>
        ) : null}
        <div id={`${id}-passage`}>
          <SnippetMarkdown text={expanded ? hit.text : excerpt} terms={terms} className="knowledge-search__passage" />
        </div>
        {why ? <p className="knowledge-search__meta knowledge-search__why" data-testid="search-why">{why}</p> : null}
        <HitFoot hit={hit} id={id} workspaceId={workspaceId} expandable={expandable} expanded={expanded} toggle={toggle}
          selectedKey={selectedKey} onSelect={onSelect} passages={passages} passagesOpen={passagesOpen} setPassagesOpen={setPassagesOpen}
          older={older} versionsOpen={versionsOpen} setVersionsOpen={setVersionsOpen} />
        {passages.length && passagesOpen ? (
          <MorePassages id={id} hit={hit} passages={passages} terms={terms} selectedKey={selectedKey} onSelect={onSelect} />
        ) : null}
        {older.length && versionsOpen ? <OlderVersions id={id} hit={hit} older={older} selectedKey={selectedKey} onSelect={onSelect} /> : null}
      </article>
    </li>
  );
}

// Show full passage, Preview, the link to the source, and the folds for more passages and older versions.
function HitFoot({ hit, id, workspaceId, expandable, expanded, toggle, selectedKey, onSelect, passages, passagesOpen, setPassagesOpen,
  older, versionsOpen, setVersionsOpen }: {
  hit: EvidenceHit;
  id: string;
  workspaceId: string;
  expandable: boolean;
  expanded: boolean;
  toggle: () => void;
  selectedKey: string | null;
  onSelect: (hit: EvidenceHit) => void;
  passages: EvidenceHit[];
  passagesOpen: boolean;
  setPassagesOpen: (open: boolean) => void;
  older: EvidenceHit[];
  versionsOpen: boolean;
  setVersionsOpen: (open: boolean) => void;
}) {
  const locale = useLocale();
  const link = evidenceLink(workspaceId, hit);
  const morePassages = text(locale, `+${passages.length} more ${passages.length === 1 ? "passage" : "passages"}`,
    `+${passages.length} weitere ${passages.length === 1 ? "Textstelle" : "Textstellen"}`);
  const moreVersions = text(locale, `+${older.length} older ${older.length === 1 ? "version" : "versions"}`,
    `+${older.length} ältere ${older.length === 1 ? "Version" : "Versionen"}`);
  return (
    <div className="knowledge-search__hit-foot">
      {expandable ? <button type="button" className="knowledge-search__toggle" aria-expanded={expanded}
        aria-controls={`${id}-passage`} onClick={toggle}>
        {expanded ? text(locale, "Show less", "Weniger anzeigen") : text(locale, "Show full passage", "Ganze Textstelle anzeigen")}</button> : null}
      <button type="button" className="knowledge-search__toggle" aria-pressed={selectedKey === hit.evidence_key}
        onClick={() => onSelect(hit)}>{text(locale, "Preview", "Vorschau")}</button>
      {link ? <a href={link.href} target="_blank" rel="noopener noreferrer">{evidenceLinkText(locale, hit, link)}</a> : null}
      {passages.length ? <button type="button" className="knowledge-search__toggle" aria-expanded={passagesOpen}
        aria-controls={`${id}-passages`} data-testid="search-more-passages"
        onClick={() => setPassagesOpen(!passagesOpen)}>
        {passagesOpen ? text(locale, "Hide more passages", "Weitere Textstellen ausblenden") : morePassages}
      </button> : null}
      {older.length ? <button type="button" className="knowledge-search__toggle" aria-expanded={versionsOpen}
        aria-controls={`${id}-versions`} data-testid="search-older-versions"
        onClick={() => setVersionsOpen(!versionsOpen)}>
        {versionsOpen ? text(locale, "Hide older versions", "Ältere Versionen ausblenden") : moreVersions}
      </button> : null}
    </div>
  );
}

function MorePassages({ id, hit, passages, terms, selectedKey, onSelect }: {
  id: string; hit: EvidenceHit; passages: EvidenceHit[]; terms: string[]; selectedKey: string | null; onSelect: (hit: EvidenceHit) => void;
}) {
  const locale = useLocale();
  return (
    <ul id={`${id}-passages`} className="knowledge-search__versions knowledge-search__passages"
      aria-label={text(locale, `More passages of ${hit.source_title}`, `Weitere Textstellen aus ${hit.source_title}`)}>
      {passages.map((passage) => (
        <li key={passage.evidence_key} data-testid="search-passage">
          <SnippetMarkdown text={excerptFor(passage.text, terms)} terms={terms} className="knowledge-search__passage" />
          <button type="button" className="knowledge-search__toggle" aria-pressed={selectedKey === passage.evidence_key}
            onClick={() => onSelect(passage)}>{text(locale, "Preview", "Vorschau")}</button>
        </li>
      ))}
    </ul>
  );
}

function OlderVersions({ id, hit, older, selectedKey, onSelect }: {
  id: string; hit: EvidenceHit; older: EvidenceHit[]; selectedKey: string | null; onSelect: (hit: EvidenceHit) => void;
}) {
  const locale = useLocale();
  return (
    <ul id={`${id}-versions`} className="knowledge-search__versions"
      aria-label={text(locale, `Older versions of ${hit.source_title}`, `Ältere Versionen von ${hit.source_title}`)}>
      {older.map((version) => (
        <li key={version.evidence_key}>
          <button type="button" className="knowledge-search__toggle" aria-pressed={selectedKey === version.evidence_key}
            onClick={() => onSelect(version)}>{version.source_title}</button>
          {hitDate(version) ? <span className="knowledge-search__meta"> · <HitDateText hit={version} /></span> : null}
        </li>
      ))}
    </ul>
  );
}
