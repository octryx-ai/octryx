import { problemError, type Notice } from "./problemText";
import { useCallback, useEffect, useRef, useState } from "react";

import { isRefusal, loadAdminProblems, loadWorkspaceProblems } from "./problemsApi";
import type { Problem, ProblemList } from "./problemsModel";

type Query = { scopeKind: "admin" | "workspace"; workspaceId: string; kind: string; severity: string };

export type LoadedProblems =
  | { kind: "ok"; list: ProblemList; filters: { kind: string; severity: string };
    // The rows under one filter alone, for the other filter's counts; null when they could not be loaded.
    ofKind: Problem[] | null; ofSeverity: Problem[] | null }
  | { kind: "error"; notice: Notice };

async function loadList({ scopeKind, workspaceId, kind, severity }: Query): Promise<ProblemList> {
  if (scopeKind === "admin") return loadAdminProblems({ workspaceId, kind, severity });
  // The members' endpoint takes no severity; the rows are kept to the chosen one here.
  const list = await loadWorkspaceProblems(workspaceId, kind);
  return severity ? { ...list, problems: list.problems.filter((problem) => problem.severity === severity) } : list;
}

async function loadView(query: Query): Promise<LoadedProblems> {
  const { kind, severity } = query;
  const rowsOf = (filters: Partial<Query>) => loadList({ ...query, ...filters }).then((list) => list.problems).catch(() => null);
  try {
    const both = Boolean(kind && severity);
    const [list, ofKind, ofSeverity] = await Promise.all([
      loadList(query), both ? rowsOf({ severity: "" }) : null, both ? rowsOf({ kind: "" }) : null,
    ]);
    return { kind: "ok", list, filters: { kind, severity }, ofKind: both ? ofKind : list.problems, ofSeverity: both ? ofSeverity : list.problems };
  } catch (error) {
    return { kind: "error", notice: isRefusal(error) ? problemError(error.message, error.status, error.code)
      : { en: "The problems could not be loaded.", de: "Die Probleme konnten nicht geladen werden." } };
  }
}

/** The problems for the scope and filters; only the answer to the latest request is shown. */
export function useProblems(scopeKind: Query["scopeKind"], workspaceId: string, kind: string, severity: string) {
  const [loaded, setLoaded] = useState<LoadedProblems | null>(null);
  const latest = useRef(0);
  const query = useRef<Query>({ scopeKind, workspaceId, kind, severity });
  query.current = { scopeKind, workspaceId, kind, severity };

  const load = useCallback(async () => {
    const request = ++latest.current;
    const next = await loadView(query.current);
    if (request === latest.current) setLoaded(next);
  }, []);
  useEffect(() => {
    void load();
    return () => { latest.current += 1; };
  }, [load, scopeKind, workspaceId, kind, severity]);

  return { loaded, load };
}
