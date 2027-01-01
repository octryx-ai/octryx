// Every area switch of the app goes through here. The address is written first and the shown area is read from it,
// so a click, a reload and the browser's Back open the same page.
import type { Dispatch, SetStateAction } from "react";

import type { AdminTab } from "../features/governance/adminPanelTypes.governance";
import { resolveAdminEntryTab } from "../features/navigation/adminEntries";
import { resolveAdminAreaForTab } from "../features/navigation/adminPanelAreas";
import {
  areaSwitchHref,
  pushAreaAddress,
  readAreaTabFromSearch,
} from "../features/navigation/areaNavigation";
import { canonicalArea, canonicalAreaFromSearch, canonicalAreaHref } from "../features/navigation/areaResolution";
import { whenMayLeave } from "../features/navigation/leaveGuard";
import type { WorkspaceArea } from "../features/workspace/workspaceAreas";
import type { ChatReturn } from "./chatReturn";

/** `visit` counts the navigations, so opening the page that was opened last is still a new request. */
export type AreaNavigation = { area: WorkspaceArea; tab: AdminTab; visit: number };

export function readAreaNavigation(search: string, visit = 0): AreaNavigation {
  return {
    area: canonicalAreaFromSearch(search),
    // The admin area validates the tab against its own pages.
    tab: (readAreaTabFromSearch(search) || "projects") as AdminTab,
    visit,
  };
}

export function appAreaNavigation({
  activeArea,
  setNavigation,
  setProfileDropdownOpen,
  setSidebarOpen,
  chatReturn,
  keepChoice,
  loadNewChat,
}: {
  activeArea: WorkspaceArea;
  setNavigation: Dispatch<SetStateAction<AreaNavigation>>;
  setProfileDropdownOpen: (open: boolean) => void;
  setSidebarOpen: (open: boolean) => void;
  chatReturn: () => ChatReturn;
  keepChoice: () => void;
  loadNewChat: (search: string) => void;
}) {
  const openAddress = (href: string) => {
    pushAreaAddress(href);
    setNavigation((previous) => readAreaNavigation(new URL(href).search, previous.visit + 1));
  };
  const navigate = (requested: WorkspaceArea, params?: Record<string, string>) => whenMayLeave(() => {
    const area = canonicalArea(requested, params?.tab);
    const { href: from } = window.location;
    const chat = area === "chat" ? chatReturn() : null;
    // A page that names its own chat is opened as asked.
    const newChatSearch = params?.session_id ? null : chat?.newChatSearch;
    const href = newChatSearch
      ? new URL(newChatSearch, from).toString()
      : areaSwitchHref(from, area, params, chat?.sessionId);
    // Back changes the shown Workspace without an event, so an unsent chat may still belong to the one before.
    if (chat && !chat.sessionId && !params?.session_id) keepChoice();
    openAddress(canonicalAreaHref(href));
    if (newChatSearch) loadNewChat(newChatSearch);
  });
  /** Callers must confirm navigation before loading the chat and recording its address. */
  const openChatAddress = (search: string) => {
    keepChoice();
    openAddress(new URL(`/chat${search}`, window.location.href).toString());
  };
  const openAreaPage = (area: WorkspaceArea, params?: Record<string, string>) => {
    // The open area without a page to go to stays as it is, with the page fields of its address.
    if (area === activeArea && !Object.keys(params ?? {}).length) return;
    navigate(area, params);
  };
  const openSettingsTab = (
    tab: AdminTab,
    area?: Exclude<WorkspaceArea, "chat" | "work">,
  ) => {
    navigate(area ?? resolveAdminAreaForTab(tab), { tab: resolveAdminEntryTab(tab) });
    setProfileDropdownOpen(false);
    setSidebarOpen(false);
  };
  return { openAreaPage, openChatAddress, openSettingsTab };
}
