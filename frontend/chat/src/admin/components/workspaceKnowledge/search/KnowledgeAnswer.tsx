import { useEffect, useState } from "react";

import { originKindOf } from "../../../../features/workspaceKnowledge/search/searchFacets";
import type { EvidenceHit } from "../../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { text, useLocale, type Locale } from "../../../../i18n/index";
import {
  answerMarkers, answerStateText, citedSources, requestKnowledgeAnswer, UNAVAILABLE_ANSWER, type AnswerMarker,
  type KnowledgeAnswer as Answer,
} from "./answerApi";
import { evidenceLink, evidenceLinkText } from "./evidenceLink";
import { KnowledgeSearchProgress } from "./KnowledgeSearchProgress";
import { originText, placeText } from "./searchText";

type Loaded = { request: string; answer: Answer };
type Hits = ReadonlyMap<string, EvidenceHit>;

function sourceLabel(locale: Locale, marker: AnswerMarker, hitOf: Hits | undefined): string {
  const title = hitOf?.get(marker.key)?.source_title ?? text(locale, "cited passage", "zitierte Textstelle");
  const source = text(locale, "Source", "Quelle");
  return marker.number === null ? `${source}: ${title} ${text(locale, "(hidden by the filters)", "(durch die Filter ausgeblendet)")}`
    : `${source} ${marker.number}: ${title}`;
}

// The short cited answer above the hits. Asked once the hits are there, with their evidence keys; each
// sentence ends with numbered markers [n] that are the hit numbers on the page, and a marker opens that hit's
// preview. A marker is a button named after its source ("Source 3: Release notes"), so keyboard and screen readers
// reach it. The cited sources follow by title, each one click from its passage and its original. Without an answer the
// page says why in one sentence and the hits stay the result.
export function KnowledgeAnswer({ workspaceId, query, evidenceKeys, numberOf, hitOf, onOpen, onAskInChat, loadAnswer = requestKnowledgeAnswer }: {
  workspaceId: string;
  query: string;
  evidenceKeys: string[];
  numberOf: ReadonlyMap<string, number>;
  hitOf?: Hits;
  onOpen: (evidenceKey: string) => void;
  onAskInChat: () => void;
  loadAnswer?: (workspaceId: string, query: string, evidenceKeys: string[]) => Promise<Answer>;
}) {
  const locale = useLocale();
  const requestKey = JSON.stringify([workspaceId, query, evidenceKeys]);
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  useEffect(() => {
    let current = true;
    const [id, question, keys] = JSON.parse(requestKey) as [string, string, string[]];
    if (!question.trim() || !keys.length) return undefined;
    Promise.resolve()
      .then(() => loadAnswer(id, question, keys))
      .then((answer) => { if (current) setLoaded({ request: requestKey, answer }); })
      .catch(() => { if (current) setLoaded({ request: requestKey, answer: UNAVAILABLE_ANSWER }); });
    return () => { current = false; };
  }, [requestKey, loadAnswer]);
  if (!query.trim() || !evidenceKeys.length) return null;
  const answer = loaded?.request === requestKey ? loaded.answer : null;
  return (
    <section className="knowledge-search__answer" aria-label={text(locale, "Short answer", "Kurzantwort")} data-testid="search-answer">
      {answer === null ? <KnowledgeSearchProgress stage="answer" /> : answer.state === "ok" ? <>
        <p className="knowledge-search__answer-text">
          {answer.sentences.map((sentence, index) => (
            <span key={index}>
              {index ? " " : ""}{sentence.text}
              {answerMarkers(sentence.cites, numberOf).map((marker) => (
                <button key={marker.key} type="button" className="knowledge-search__cite" data-testid="answer-cite"
                  onClick={() => onOpen(marker.key)} aria-label={sourceLabel(locale, marker, hitOf)}>
                  [{marker.number ?? "·"}]
                </button>
              ))}
            </span>
          ))}
        </p>
        <CitedSources workspaceId={workspaceId} cited={citedSources(answer.sentences, numberOf)} hitOf={hitOf} onOpen={onOpen} />
      </> : (
        <p className="knowledge-search__hint" data-testid="answer-state">{answerStateText(answer.state, locale)}</p>
      )}
      <div className="knowledge-search__answer-foot">
        <button type="button" className="admin-panel__action-btn" onClick={onAskInChat} data-testid="ask-in-chat">
          {text(locale, "Ask in chat", "Im Chat fragen")}
        </button>
      </div>
    </section>
  );
}

function CitedSources({ workspaceId, cited, hitOf, onOpen }: {
  workspaceId: string; cited: AnswerMarker[]; hitOf?: Hits; onOpen: (evidenceKey: string) => void;
}) {
  const locale = useLocale();
  const rows = cited.flatMap((marker) => {
    const hit = hitOf?.get(marker.key);
    return hit ? [{ marker, hit, link: evidenceLink(workspaceId, hit) }] : [];
  });
  if (!rows.length) return null;
  return (
    <div className="knowledge-search__cited">
      <h3 className="knowledge-search__group-head">{text(locale, "Cited sources", "Zitierte Quellen")}</h3>
      <ul className="knowledge-search__cited-list">
        {rows.map(({ marker, hit, link }) => (
          <li key={marker.key} className="knowledge-search__cited-row">
            <button type="button" className="knowledge-search__evidence" data-testid="answer-source"
              aria-label={sourceLabel(locale, marker, hitOf)} onClick={() => onOpen(marker.key)}>
              <span className="knowledge-search__hit-number" aria-hidden="true">{marker.number ?? "·"}</span>
              <span className="knowledge-search__evidence-title">{hit.source_title}</span>
              <span className="knowledge-search__meta">
                {[originText(locale, originKindOf(hit)), placeText(locale, hit)].filter(Boolean).join(" · ")}</span>
            </button>
            {link ? <a className="knowledge-search__evidence-link" href={link.href} target="_blank" rel="noopener noreferrer"
              aria-label={`${evidenceLinkText(locale, hit, link)}: ${hit.source_title}`}>{evidenceLinkText(locale, hit, link)}</a> : null}
          </li>
        ))}
      </ul>
    </div>
  );
}
