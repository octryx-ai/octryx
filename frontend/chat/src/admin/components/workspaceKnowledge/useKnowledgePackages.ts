import { useCallback, useEffect, useState } from "react";

import { workspaceKnowledgeApi } from "../../../features/workspaceKnowledge/workspaceKnowledgeApi";
import type { KnowledgePackage } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import type { Notice } from "./KnowledgeNotice";
import { sortPackages } from "./packageListModel";

export type PackageMessage = Notice & { label: string };

const problem = (label: string, err: unknown): PackageMessage => ({ label, error: true, text: err instanceof Error ? err.message : String(err) });

// The Workspace's knowledge packages, the selected one, the research inputs and the running action; `run` puts the
// package an action returns first, selects it and answers whether the action succeeded.
export function useKnowledgePackages(workspaceId: string) {
  const [packages, setPackages] = useState<KnowledgePackage[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [topic, setTopic] = useState("");
  const [product, setProduct] = useState("");
  const [versions, setVersions] = useState("");
  const [instruction, setInstruction] = useState("");
  const [extractGraph, setExtractGraph] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<PackageMessage | null>(null);

  const load = useCallback(async () => {
    try {
      const listing = await workspaceKnowledgeApi.packages(workspaceId);
      setPackages(listing.packages);
      setSelectedId((current) => current ?? sortPackages(listing.packages)[0]?.id ?? null);
      setLoaded(true);
      setMessage((current) => (current?.label === "load" ? null : current));
    } catch (err) {
      setMessage(problem("load", err));
    }
  }, [workspaceId]);

  useEffect(() => {
    void load();
  }, [load]);

  const run = async (label: string, action: () => Promise<KnowledgePackage>, note?: (pkg: KnowledgePackage) => string): Promise<boolean> => {
    setBusy(label);
    try {
      const updated = await action();
      setPackages((current) => [updated, ...current.filter((item) => item.id !== updated.id)]);
      setSelectedId(updated.id);
      const text = note?.(updated);
      setMessage(text ? { label, text, error: false } : null);
      return true;
    } catch (err) {
      setMessage(problem(label, err));
      return false;
    } finally {
      setBusy(null);
    }
  };

  return {
    packages, loaded, load, selectedId, setSelectedId, topic, setTopic, product, setProduct, versions, setVersions, instruction,
    setInstruction, extractGraph, setExtractGraph, busy, message, setMessage, run,
  };
}

export type KnowledgePackagesState = ReturnType<typeof useKnowledgePackages>;
