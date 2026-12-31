import { useCallback, useEffect, useRef, useState } from "react";

import { clearMyWork, loadMyWork, saveMyWork } from "./myWorkApi";
import { defaultScope, readStoredScope, scopeStorageKey, type MyWorkState, type WorkItemsScope } from "./myWorkModel";

export type MyWork = {
  state: MyWorkState;
  scope: WorkItemsScope;
  /** The person chose the scope, now or earlier in this browser. */
  scopeChosen: boolean;
  setScope: (scope: WorkItemsScope) => void;
  /** The person asked to pick another source account. */
  changing: boolean;
  setChanging: (value: boolean) => void;
  busy: boolean;
  choose: (accountId: string) => Promise<void>;
  clear: () => Promise<void>;
  retry: () => void;
};

// The person's last My work | All items choice per Workspace, in this browser only; a blocked storage keeps nothing.
function storedScope(workspaceId: string): WorkItemsScope | null {
  try {
    return readStoredScope(window.localStorage.getItem(scopeStorageKey(workspaceId)));
  } catch {
    return null;
  }
}

function storeScope(workspaceId: string, scope: WorkItemsScope) {
  try {
    window.localStorage.setItem(scopeStorageKey(workspaceId), scope);
  } catch {
    // Not kept: the page opens on My work next time.
  }
}

function useIdentityChange(
  workspaceId: string | null | undefined,
  setState: (state: MyWorkState) => void,
  setChanging: (value: boolean) => void,
  setScope: (scope: WorkItemsScope) => void,
) {
  const [busy, setBusy] = useState(false);
  const latest = useRef<symbol | null>(null);
  useEffect(() => {
    setBusy(false);
    return () => { latest.current = null; };
  }, [workspaceId]);

  const change = useCallback(async (accountId?: string) => {
    if (!workspaceId || accountId === "") return;
    const request = Symbol();
    latest.current = request;
    setBusy(true);
    const next = accountId ? await saveMyWork(workspaceId, accountId) : await clearMyWork(workspaceId);
    if (latest.current !== request) return;
    setBusy(false);
    setState(next);
    if (!accountId || next.kind === "set") setChanging(false);
    if (accountId && next.kind === "set") setScope("mine");
  }, [workspaceId, setState, setChanging, setScope]);

  const clear = useCallback(() => change(), [change]);
  return { busy, choose: change, clear };
}

export function useMyWork(workspaceId: string | null | undefined): MyWork {
  const [state, setState] = useState<MyWorkState>({ kind: "loading" });
  const [scope, setScopeState] = useState<WorkItemsScope>("all");
  const [scopeChosen, setScopeChosen] = useState(false);
  const [changing, setChanging] = useState(false);
  const { busy, choose, clear } = useIdentityChange(workspaceId, setState, setChanging, setScopeState);
  const [token, setToken] = useState(0);

  useEffect(() => {
    let current = true;
    setChanging(false);
    setScopeChosen(Boolean(workspaceId && storedScope(workspaceId)));
    if (!workspaceId) {
      setState({ kind: "unavailable" });
      setScopeState("all");
      return;
    }
    setState({ kind: "loading" });
    // Opens on the person's scope at once (no list of every item that turns into My work a moment later).
    setScopeState(defaultScope({ kind: "loading" }, storedScope(workspaceId)));
    void loadMyWork(workspaceId).then((next) => {
      if (!current) return;
      setState(next);
      setScopeState(defaultScope(next, storedScope(workspaceId)));
    });
    return () => {
      current = false;
    };
  }, [workspaceId, token]);

  // The person's own choice (the switch, "Show all items") is remembered for this Workspace.
  const setScope = useCallback((next: WorkItemsScope) => {
    setScopeState(next);
    setScopeChosen(true);
    if (workspaceId) storeScope(workspaceId, next);
  }, [workspaceId]);

  const retry = useCallback(() => setToken((value) => value + 1), []);

  return { state, scope, scopeChosen, setScope, changing, setChanging, busy, choose, clear, retry };
}
