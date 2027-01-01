import { useEffect, useMemo, useRef, useState } from "react";
import { workspaceKnowledgeApi } from "../../../features/workspaceKnowledge/workspaceKnowledgeApi";
import type { ChangesResult } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { RELATIONSHIP_PAGE } from "../relationshipPresenter";
import type { ExploreFact } from "./exploreModel";
import { messageOf, type RelationshipScope } from "./useRelationshipScope";

export type ShownRelationships = { product: string; version: string; query: string; changesOnly: boolean; limit: number };

// The relationships of the chosen scope and term. A late answer to an earlier request is dropped.
export function useRelationshipFacts({ workspaceId, scope, query, paused, onFacts, onBusy }: {
  workspaceId: string;
  scope: RelationshipScope;
  query: string;
  // Nothing has been extracted, so there is nothing to ask for.
  paused: boolean;
  onFacts: (facts: ExploreFact[]) => void;
  onBusy: (busy: boolean) => void;
}) {
  const { product, version, changesOnly } = scope;
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ChangesResult | null>(null);
  const [shown, setShown] = useState<ShownRelationships | null>(null);
  const [busy, setBusy] = useState(false);
  const generation = useRef(0);
  useEffect(() => () => { generation.current += 1; }, [workspaceId]);
  const load = async (next: ShownRelationships) => {
    const request = ++generation.current;
    setBusy(true); setError(null);
    try {
      const value = await workspaceKnowledgeApi.changes(workspaceId, {
        product: next.product, to_version: next.version, changes_only: next.changesOnly, limit: next.limit,
        ...(next.query ? { query: next.query } : {}),
      });
      if (generation.current === request) { setResult(value); setShown(next); }
    } catch (failure) {
      if (generation.current === request) setError(messageOf(failure));
    } finally { if (generation.current === request) setBusy(false); }
  };
  const wanted: ShownRelationships = { product, version, query, changesOnly, limit: RELATIONSHIP_PAGE };
  useEffect(() => {
    if (!product || !version || paused) return;
    void load(wanted);
    // `load` reads only the values listed here.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workspaceId, product, version, changesOnly, query, paused]);
  useEffect(() => { onBusy(busy); }, [busy, onBusy]);
  // An answer to other choices is never shown under the current ones.
  const current = shown && shown.product === product && shown.version === version && shown.query === query
    && shown.changesOnly === changesOnly ? result : null;
  const facts = useMemo<ExploreFact[]>(() => (current?.state === "ok" ? current.facts : []), [current]);
  useEffect(() => { onFacts(facts); }, [facts, onFacts]);
  return { current, shown, facts, busy, error, load, retry: () => void load(wanted) };
}

export type RelationshipAnswer = ReturnType<typeof useRelationshipFacts>;
