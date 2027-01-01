// The phone app's sign-in and session renewal, data loading and polling, and opening a notified item.
import { useCallback, useEffect, useMemo, useRef } from "react";
import { claimPhone, isSignedOut, onSignedOut, startSession } from "./mobileSession";
import { parseHash } from "./mobileDeviceChats";
import { resolveWorkspace, storeWorkspaceChoice } from "./mobileWorkspace";
import { clearMobileAppData, loadMobileAppData } from "./mobileAppLoad";
import { approvalOfItem } from "./phoneApprovals";
import { useRefreshEvent } from "./pullToRefresh";
import { useMobileOpeners } from "./useMobileOpeners";
import { browserStore, type MobileAppState } from "./mobileAppState";

const REFRESH_MS = 4 * 60 * 1000;
const POLL_MS = 30000;

/** Switches to one of the person's Workspaces (or all); what was loaded for the previous one does not stay. */
function useChooseWorkspace({
  workspace, projects, setChoice, setCases, setRunRows, setOpenTasks, setMyTasks, setUsage, setStartingRun,
}: MobileAppState) {
  return useCallback((id: string) => {
    if (resolveWorkspace(id, projects) !== id) return; // not, or no longer, one of the person's Workspaces
    storeWorkspaceChoice(browserStore(), id);
    setChoice(id);
    if (id === workspace) return;
    setCases([]);
    setRunRows(null);
    setOpenTasks(null);
    setMyTasks(null);
    setUsage(null);
    setStartingRun(false);
  }, [workspace, projects, setChoice, setCases, setRunRows, setOpenTasks, setMyTasks, setUsage, setStartingRun]);
}

export function useMobileSignIn(
  state: MobileAppState,
  pairing: boolean,
  confirming: boolean,
) {
  const { setSession, setPhase, phase } = state;
  const chooseWorkspace = useChooseWorkspace(state);

  const signIn = useCallback(async (claim?: string) => {
    if (claim) await claimPhone(claim);
    const started = await startSession();
    window.history.replaceState(null, "", "/m/");
    setSession(started);
    setPhase("ready");
  }, [setSession, setPhase]);

  useEffect(() => {
    if (pairing || confirming) return;
    const claim = parseHash(window.location.hash).claim;
    signIn(claim).catch(() => {
      // A stale claim from the Home Screen address: the phone may still hold a valid credential.
      (claim ? signIn() : Promise.reject(new Error("signed out"))).catch(() => setPhase("signedOut"));
    });
    return onSignedOut(() => setPhase("signedOut"));
  }, [pairing, confirming, signIn, setPhase]);

  useEffect(() => {
    if (phase !== "ready") return;
    const renew = () => startSession().then(setSession, (reason) => {
      // Only a refusal signs out; without a connection the next renewal tries again.
      if (isSignedOut(reason)) setPhase("signedOut");
    });
    const timer = window.setInterval(renew, REFRESH_MS);
    const visible = () => document.visibilityState === "visible" && renew();
    document.addEventListener("visibilitychange", visible);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", visible);
    };
  }, [phase, setSession, setPhase]);
  return { chooseWorkspace, signIn };
}

export function useMobileLoad(state: MobileAppState) {
  const {
    choice, setLoading, setThreads, setProjects, setSessions, setLocalSessions, setLiveSessions, setCases, setRunRows,
    setOpenTasks, setMyTasks, setDevices, setItems, setApprovals, setUsage, setError, phase, detail, tab,
    setSession, setTab, resetPages,
  } = state;
  const setters = useMemo(
    () => ({
      setLoading, setThreads, setProjects, setSessions, setLocalSessions, setLiveSessions, setCases, setRunRows,
      setOpenTasks, setMyTasks, setDevices, setItems, setApprovals, setUsage, setError,
    }),
    [setLoading, setThreads, setProjects, setSessions, setLocalSessions, setLiveSessions, setCases, setRunRows,
      setOpenTasks, setMyTasks, setDevices, setItems, setApprovals, setUsage, setError],
  );
  const asked = useRef(0);
  const load = useCallback(() => {
    const ticket = ++asked.current;
    return loadMobileAppData(choice, setters, () => ticket === asked.current);
  }, [choice, setters]);
  // Answers still on their way for the previous choice are dropped, also while a detail page is open (no new load).
  useEffect(() => () => { asked.current += 1; }, [choice]);

  // The next person to pair this phone must not see the previous one's pages or lists.
  useEffect(() => {
    if (phase !== "signedOut") return;
    asked.current += 1; // answers still on their way belong to the signed-out person
    clearMobileAppData(setters);
    setLoading(true);
    setSession(null);
    setTab("home");
    resetPages();
  }, [phase, setters, setLoading, setSession, setTab, resetPages]);

  const onTabPage = phase === "ready" && detail === null;
  useRefreshEvent(() => onTabPage && tab !== "work" && load());

  useEffect(() => {
    if (!onTabPage) return;
    void load();
    const timer = window.setInterval(() => !document.hidden && void load(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [onTabPage, load]);
  return load;
}

export function useMobileItemLinks(state: MobileAppState, load: () => Promise<void>) {
  const { threads, liveSessions, localSessions, openPage, resetPages, setTab, setPendingItem, setError } = state;
  const { pendingItem, items, approvals, loading } = state;
  const openers = useMobileOpeners({ threads, liveSessions, localSessions, openPage });
  const { openItem } = openers;

  useEffect(() => {
    const opened = () => {
      const item = parseHash(window.location.hash).item;
      if (!item) return;
      window.history.replaceState(null, "", "/m/");
      resetPages();
      setTab("home");
      setPendingItem(item);
      void load();
    };
    window.addEventListener("hashchange", opened);
    return () => window.removeEventListener("hashchange", opened);
  }, [load, resetPages, setTab, setPendingItem]);

  useEffect(() => {
    if (!pendingItem || items === null || loading) return;
    setPendingItem("");
    const approval = approvalOfItem(pendingItem, approvals);
    const item = items.find((candidate) => candidate.key === pendingItem);
    if (approval) openPage({ kind: "approval", approval });
    else if (item) openItem(item);
    else setError("This item is no longer waiting for you: it was settled, or your access changed.");
  }, [pendingItem, items, approvals, loading, openItem, openPage, setPendingItem, setError]);
  return openers;
}
