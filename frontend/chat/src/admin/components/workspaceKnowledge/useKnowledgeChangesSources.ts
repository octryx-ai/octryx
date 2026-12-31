// What the "What changed" panel loads by itself: the graph's extraction status and the workspace's products.
import { useCallback, useEffect, useState } from "react";
import type { ProductVersions } from "../../../features/workspaceKnowledge/productVersions";
import { workspaceKnowledgeApi } from "../../../features/workspaceKnowledge/workspaceKnowledgeApi";
import type { GraphStatus } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";

export function useGraphStatus(workspaceId: string) {
  const [status, setStatus] = useState<GraphStatus | null>(null);

  const loadStatus = useCallback(async () => {
    try {
      setStatus(await workspaceKnowledgeApi.graphStatus(workspaceId));
    } catch {
      setStatus(null);
    }
  }, [workspaceId]);

  useEffect(() => {
    void loadStatus();
  }, [loadStatus]);

  return { status, setStatus, loadStatus };
}

/** `products` is null until they are loaded, and when loading them failed. */
export function useWorkspaceProducts(workspaceId: string) {
  const [products, setProducts] = useState<ProductVersions | null>(null);
  const [productsFailed, setProductsFailed] = useState(false);

  useEffect(() => {
    let active = true;
    void workspaceKnowledgeApi.products(workspaceId).then(
      (value) => { if (active) { setProducts(value.products); setProductsFailed(false); } },
      () => { if (active) { setProducts(null); setProductsFailed(true); } },
    );
    return () => { active = false; };
  }, [workspaceId]);

  return { products, productsFailed };
}
