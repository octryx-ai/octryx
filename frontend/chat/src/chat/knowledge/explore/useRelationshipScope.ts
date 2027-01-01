import { useEffect, useState } from "react";
import type { ProductVersions } from "../../../features/workspaceKnowledge/productVersions";
import { workspaceKnowledgeApi } from "../../../features/workspaceKnowledge/workspaceKnowledgeApi";
import type { GraphStatus } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { readExploreScope, withExploreScope, type ExploreScope } from "./exploreModel";
import { startScope } from "./relationshipScope";

export const messageOf = (failure: unknown) => (failure instanceof Error ? failure.message : String(failure));

function linkedScope(): ExploreScope {
  return readExploreScope(typeof window === "undefined" ? "" : window.location?.search ?? "");
}

function writeScope(scope: ExploreScope) {
  if (typeof window === "undefined" || !window.location?.href || !window.history) return;
  const next = withExploreScope(window.location.href, scope);
  if (next !== window.location.href) window.history.replaceState(window.history.state, "", next);
}

// The product, version and "only changes" choice of the relationships list, started from the link and kept in it.
export function useRelationshipScope(workspaceId: string) {
  const [linked] = useState(linkedScope);
  const [products, setProducts] = useState<ProductVersions>({});
  const [productsLoaded, setProductsLoaded] = useState(false);
  const [product, setProduct] = useState("");
  const [version, setVersion] = useState("");
  const [scopeNote, setScopeNote] = useState("");
  const [changesOnly, setChangesOnly] = useState(linked.changesOnly);
  const [status, setStatus] = useState<GraphStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    void workspaceKnowledgeApi.products(workspaceId).then(
      (value) => {
        if (!active) return;
        const start = startScope(value.products, linked);
        setProducts(value.products); setProduct(start.product); setVersion(start.version); setScopeNote(start.note);
        setProductsLoaded(true);
      },
      (failure: unknown) => { if (active) setError(messageOf(failure)); },
    );
    void workspaceKnowledgeApi.graphStatus(workspaceId).then(
      (value) => { if (active) setStatus(value); }, () => {},
    );
    return () => { active = false; };
  }, [workspaceId, linked]);
  const choose = (name: string, value: string) => {
    setProduct(name); setVersion(value); setScopeNote("");
    writeScope({ product: name, version: value, changesOnly });
  };
  const chooseChangesOnly = (value: boolean) => {
    setChangesOnly(value);
    writeScope({ product, version, changesOnly: value });
  };
  return {
    linked, products, productsLoaded, product, version, scopeNote, changesOnly, status, error,
    choose, chooseChangesOnly,
  };
}

export type RelationshipScope = ReturnType<typeof useRelationshipScope>;
