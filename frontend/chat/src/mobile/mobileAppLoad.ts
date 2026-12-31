// Loads everything the phone's tab pages show (chats, sessions, runs, tasks, Macs, attention, approvals, usage).
import type { Dispatch, SetStateAction } from "react";
import { needsYou, readAttention } from "../chat/companion/api";
import { type AttentionItem } from "../features/companion/companionTypes";
import { readDevice, type MyDevice } from "../features/devices/devicesModel";
import type { ProjectOption } from "../chatOptionTypes";
import type { ThreadGroup } from "../chatThreadTypes";
import { loadAttentionQueue, loadBootstrap, loadCaseRuns, loadDecidableApprovals, loadDevices, loadLive, loadLocalSessions, loadOpenSessions, loadTasks, loadUsage } from "./mobileApi";
import { type MobileError } from "./mobileSession";
import { clearMacSessionDrafts } from "./macSessionDraft";
import { chatThreads, readLocalSessions, type DeviceThread, type LocalSession } from "./mobileDeviceChats";
import { readCases, readTaskCounts, type Case } from "./mobileTasksModel";
import { readLiveSessions, type LiveSession } from "./mobileLiveSessions";
import { readOpenSessions, type TerminalSession } from "./mobileTerminalSessions";
import { readUsage, type Usage } from "./mobileUsageModel";
import { resolveWorkspace, usageWorkspace } from "./mobileWorkspace";
import { readRunRows, type RunListRow } from "./mobileRuns";
import { clearNewChatDraft } from "./newChatDraft";
import { clearPageViews } from "./pageViewMemory";
import { readDecidable, withoutApprovals, type PhoneApproval } from "./phoneApprovals";
import { clearReplyDrafts } from "./replyDraft";

type Setter<T> = Dispatch<SetStateAction<T>>;

export type MobileAppDataSetters = {
  setLoading: Setter<boolean>;
  setThreads: Setter<DeviceThread[]>;
  setProjects: Setter<ProjectOption[]>;
  setSessions: Setter<TerminalSession[]>;
  setLocalSessions: Setter<LocalSession[]>;
  setLiveSessions: Setter<LiveSession[]>;
  setCases: Setter<Case[]>;
  setRunRows: Setter<RunListRow[] | null>;
  setOpenTasks: Setter<number | null>;
  setMyTasks: Setter<number | null>;
  setDevices: Setter<MyDevice[] | null>;
  setItems: Setter<AttentionItem[] | null>;
  setApprovals: Setter<PhoneApproval[]>;
  setUsage: Setter<Usage | null>;
  setError: Setter<string>;
};

/** Back to the state before the first load: the person lost access or signed out, so nothing of theirs stays. */
export function clearMobileAppData(setters: MobileAppDataSetters) {
  setters.setThreads([]);
  setters.setProjects([]);
  setters.setSessions([]);
  setters.setLocalSessions([]);
  setters.setLiveSessions([]);
  setters.setCases([]);
  setters.setRunRows(null);
  setters.setOpenTasks(null);
  setters.setMyTasks(null);
  setters.setDevices(null);
  setters.setItems(null);
  setters.setApprovals([]);
  setters.setUsage(null);
  setters.setError("");
  clearNewChatDraft();
  clearReplyDrafts();
  clearMacSessionDrafts();
  clearPageViews();
  showBadge(0);
}

function showBadge(waiting: number) {
  const badge = navigator as Navigator & {
    setAppBadge?: (count: number) => Promise<void>;
    clearAppBadge?: () => Promise<void>;
  };
  void (waiting ? badge.setAppBadge?.(waiting) : badge.clearAppBadge?.())?.catch(() => undefined);
}

/** The lists of the chosen Workspace; a list the role may not see is null. */
async function loadWorkspaceLists(scope: string) {
  const [open, local, live, mine, all, runs, macs] = await Promise.all([
    loadOpenSessions().catch(() => null),
    loadLocalSessions().catch(() => null),
    loadLive().catch(() => null),
    // Tasks: the open Work items assigned to the person, and how many are open in all.
    // Only people with the Work operator role see Work items; everyone else gets none.
    loadTasks({ mine: true, limit: 20, project: scope }).catch(() => null),
    loadTasks({ limit: 1, project: scope }).catch(() => null),
    loadCaseRuns(scope).catch(() => null),
    loadDevices().catch(() => null),
  ]);
  return { open, local, live, mine, all, runs, macs };
}

function showWorkspaceLists(
  { open, local, live, mine, all, runs, macs }: Awaited<ReturnType<typeof loadWorkspaceLists>>,
  setters: MobileAppDataSetters,
) {
  setters.setSessions(readOpenSessions(open));
  setters.setLocalSessions(readLocalSessions(local));
  setters.setLiveSessions(readLiveSessions(live));
  setters.setCases(readCases(mine, runs));
  setters.setRunRows(runs ? readRunRows(runs) : null);
  setters.setOpenTasks(all ? readTaskCounts(all).total : null);
  setters.setMyTasks(mine ? readTaskCounts(mine).total : null);
  const rawDevices = (macs as { items?: unknown[] } | null)?.items;
  setters.setDevices(
    Array.isArray(rawDevices) ? rawDevices.map(readDevice).filter((item): item is MyDevice => item !== null) : null,
  );
}

function showDecisions(attention: unknown, decidable: unknown, setters: MobileAppDataSetters) {
  const queue = readAttention(attention)?.items ?? [];
  const pending = readDecidable(decidable);
  setters.setItems(queue);
  setters.setApprovals(pending);
  // The badge counts each thing to decide once: an approval and its attention entry are one.
  showBadge(withoutApprovals(needsYou(queue), pending).length + pending.length);
}

/** The usage arrives on its own: the lists do not wait for it. */
function refreshUsage(budget: string | undefined, { setUsage }: MobileAppDataSetters, isCurrent: () => boolean) {
  if (budget)
    loadUsage(budget).then(
      (raw) => isCurrent() && setUsage(readUsage(raw)),
      () => isCurrent() && setUsage(null),
    );
  else setUsage(null);
}

function showLoadFailure(reason: unknown, setters: MobileAppDataSetters) {
  const { status } = reason as MobileError;
  if (status === 403) {
    clearMobileAppData(setters);
    setters.setError("Your access changed: this account may not use the platform now. Ask an administrator.");
  } else if (status !== 401) setters.setError("The platform could not be reached. Is the VPN on?");
}

/** `isCurrent` turns false once a newer load started: a late answer must not bring back what a role change removed. */
export async function loadMobileAppData(
  choice: string,
  setters: MobileAppDataSetters,
  isCurrent: () => boolean = () => true,
) {
  setters.setLoading(true);
  try {
    const [state, attention, decidable] = await Promise.all([
      loadBootstrap(),
      loadAttentionQueue().catch(() => null),
      loadDecidableApprovals().catch(() => null),
    ]);
    if (!isCurrent()) return;
    const list = chatThreads(state.activeThreadGroups as ThreadGroup[] | undefined);
    const options = (state.projects as ProjectOption[] | undefined) ?? [];
    const scope = resolveWorkspace(choice, options);
    setters.setThreads(list);
    setters.setProjects(options);
    const lists = await loadWorkspaceLists(scope);
    if (!isCurrent()) return;
    showWorkspaceLists(lists, setters);
    showDecisions(attention, decidable, setters);
    refreshUsage(usageWorkspace(scope, options, list[0]?.projectId), setters, isCurrent);
    setters.setError("");
  } catch (reason) {
    if (isCurrent()) showLoadFailure(reason, setters);
  } finally {
    if (isCurrent()) setters.setLoading(false);
  }
}
