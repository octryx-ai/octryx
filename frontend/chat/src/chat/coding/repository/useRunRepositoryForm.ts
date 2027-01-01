import { useEffect, useState, type FormEvent } from "react";

import { hasConnector } from "../../../features/connectors/connectorPresence";
import { useInstalledConnectors } from "../../../features/connectors/installedConnectors";
import {
  DEFAULT_RIGHTS, addRunRepository, detectRunRepository, loadRunConnections, repositoryName, type Detection, type Rights,
  type RunConnection,
} from "./runRepositoryModel";

// The values of "Add a repository for runs", the check of what the repository holds, and the request that adds it.
export function useRunRepositoryForm(workspaceId: string, onAdded: () => void) {
  const [rows, setRows] = useState<RunConnection[] | null>(null);
  const [chosenId, setChosenId] = useState("");
  const [repository, setRepository] = useState("");
  const [branch, setBranch] = useState("main");
  const [test, setTest] = useState("");
  const [rights, setRights] = useState<Rights>(DEFAULT_RIGHTS);
  const [found, setFound] = useState<Detection | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    loadRunConnections(workspaceId)
      .then((loaded) => { if (current) { setRows(loaded); setChosenId(loaded[0]?.id ?? ""); } })
      .catch((failure: Error) => { if (current) { setRows([]); setError(failure.message); } });
    return () => { current = false; };
  }, [workspaceId]);

  // A stored connection outlives its connector: only those whose connector is installed can be used.
  const installed = useInstalledConnectors();
  const connections = rows === null || installed.status === "loading" ? null
    : rows.filter((row) => hasConnector(installed, row.connector));
  const connectionId = (connections?.find((row) => row.id === chosenId) ?? connections?.[0])?.id ?? "";

  const parsed = repositoryName(repository);
  const draft = "name" in parsed && connectionId ? { connection_id: connectionId, repository: parsed.name, base_branch: branch.trim() || "main" } : null;
  // A check answers for one connection, repository and branch: changing any of them drops it.
  const changing = (set: (value: string) => void) => (value: string) => { set(value); setFound(null); setError(null); };

  const check = async () => {
    if (!draft) return;
    setBusy(true); setError(null);
    try { setFound(await detectRunRepository(workspaceId, draft)); } catch (failure) { setError((failure as Error).message); }
    finally { setBusy(false); }
  };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!draft) return;
    setBusy(true); setError(null);
    try {
      await addRunRepository(workspaceId, { ...draft, test_command: test.trim(), rights, apps: found?.apps ?? [] });
      onAdded();
    } catch (failure) { setError((failure as Error).message); } finally { setBusy(false); }
  };

  return {
    installed, connections, connectionId, repository, branch, test, rights, found, busy, error, check, submit, setTest, setRights,
    changeConnection: changing(setChosenId), changeRepository: changing(setRepository), changeBranch: changing(setBranch),
    problem: "problem" in parsed ? parsed.problem : null,
    ready: draft !== null,
  };
}

export type RunRepositoryForm = ReturnType<typeof useRunRepositoryForm>;
