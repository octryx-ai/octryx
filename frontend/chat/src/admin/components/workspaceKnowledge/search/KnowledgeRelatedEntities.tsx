import { useEffect, useId, useRef, useState } from "react";

import { CAPTURED_ORIGINAL_LABEL, factSourceLink } from "../../../../features/workspaceKnowledge/factSourceLink";
import {
  exploreEntityHref, relatedEntities, type EntityLookup, type RelatedEntity,
} from "../../../../features/workspaceKnowledge/knowledgeSearchPresenter";
import { workspaceKnowledgeApi } from "../../../../features/workspaceKnowledge/workspaceKnowledgeApi";
import type { ChangesResult } from "../../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { text, useLocale, type Locale } from "../../../../i18n/index";

const LOOKUP_LIMIT = 20;

function lookupStateText(locale: Locale, state: string): string {
  if (state === "not_extracted") {
    return text(locale, "No relationships have been extracted for this version yet.", "Für diese Version wurden noch keine Beziehungen extrahiert.");
  }
  if (state === "no_sources") {
    return text(locale, "There are no documents for this product up to this version.", "Für dieses Produkt gibt es bis zu dieser Version keine Dokumente.");
  }
  return text(locale, "Relationships cannot be shown right now. Try again later.", "Beziehungen können gerade nicht angezeigt werden. Später erneut versuchen.");
}

function EntityItem({ entity, workspaceId }: { entity: RelatedEntity; workspaceId: string }) {
  const locale = useLocale();
  const { fact, name } = entity;
  const source = fact.source_title?.trim() || fact.citation?.trim() || text(locale, "source", "Quelle");
  const link = factSourceLink(fact, window.location.origin);
  return (
    <li className="knowledge-search__entity">
      <a href={exploreEntityHref(window.location.href, workspaceId, name)} target="_blank" rel="noopener noreferrer"
        title={text(locale, `Open ${name} in Explore (new tab)`, `${name} in Erkunden öffnen (neuer Tab)`)}>{name}</a>
      <span className="knowledge-search__meta">
        {fact.fact || `${fact.subject} · ${fact.object}`} · {link
          ? <a href={link.href} target="_blank" rel="noopener noreferrer">
            {source}{link.captured ? ` · ${text(locale, CAPTURED_ORIGINAL_LABEL, "erfasstes Original")}` : ""}</a> : source}
      </span>
    </li>
  );
}

function LookupOutcome({ result, lookup, workspaceId }: { result: ChangesResult; lookup: EntityLookup; workspaceId: string }) {
  const locale = useLocale();
  if (result.state !== "ok") return <p className="knowledge-search__hint">{lookupStateText(locale, result.state)}</p>;
  const entities = relatedEntities(result.facts);
  if (!entities.length) {
    return <p className="knowledge-search__hint">
      {text(locale, `No entity with a source matches this question in ${lookup.product} up to ${lookup.version}.`,
        `Keine Entität mit Quelle passt zu dieser Frage in ${lookup.product} bis ${lookup.version}.`)}</p>;
  }
  return (
    <ul className="knowledge-search__entities">
      {entities.map((entity) => <EntityItem key={entity.name} entity={entity} workspaceId={workspaceId} />)}
    </ul>
  );
}

// Entities named by sourced relationships, apart from the text hits. The lookup is a second request, so it runs only
// when asked; its failure never touches the hits. The parent keys this by query and scope.
export function KnowledgeRelatedEntities({ workspaceId, query, lookup }: {
  workspaceId: string; query: string; lookup: EntityLookup | null;
}) {
  const locale = useLocale();
  const id = useId();
  const alive = useRef(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ChangesResult | null>(null);
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);
  const load = async (scope: EntityLookup) => {
    setBusy(true); setError(null);
    try {
      const value = await workspaceKnowledgeApi.changes(workspaceId, {
        product: scope.product, to_version: scope.version, changes_only: false, limit: LOOKUP_LIMIT, query,
      });
      if (alive.current) setResult(value);
    } catch (failure) {
      if (alive.current) setError(failure instanceof Error ? failure.message : String(failure));
    } finally {
      if (alive.current) setBusy(false);
    }
  };
  return (
    <section className="knowledge-search__related" aria-labelledby={`${id}-title`} data-testid="search-entities">
      <h3 id={`${id}-title`} className="knowledge-search__group-head">{text(locale, "Related entities", "Verwandte Entitäten")}</h3>
      {!lookup ? <p className="knowledge-search__hint">
        {text(locale, "Entity links need a product and a version. Set both under Change scope to look them up.",
          "Entitäten brauchen ein Produkt und eine Version. Beides unter „Suchbereich ändern“ setzen, um sie nachzuschlagen.")}</p> : null}
      <div aria-live="polite" aria-busy={busy}>
        {error ? <p className="knowledge-search__hint">
          {text(locale, "Entities could not be looked up", "Entitäten konnten nicht nachgeschlagen werden")}: {error}</p> : null}
        {result && lookup ? <LookupOutcome result={result} lookup={lookup} workspaceId={workspaceId} /> : null}
      </div>
      {lookup && !result ? (
        <button type="button" className="admin-panel__action-btn" aria-disabled={busy} onClick={() => (busy ? undefined : load(lookup))}>
          {busy ? text(locale, "Looking up…", "Wird nachgeschlagen…") : error ? text(locale, "Try again", "Erneut versuchen")
            : text(locale, `Look up entities in ${lookup.product} ${lookup.version}`, `Entitäten in ${lookup.product} ${lookup.version} nachschlagen`)}
        </button>
      ) : null}
    </section>
  );
}
