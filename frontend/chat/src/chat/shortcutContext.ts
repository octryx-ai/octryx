import { createContext } from "react";
import type { PageMatch, WorkspaceAdminRight } from "../features/extensions/pageFinder";

export type Access = { isAdmin: boolean; canReadWork: boolean; canManageWork: boolean };
export type ShortcutHostValue = Access & {
  workspaceId: string | null;
  // The right in exactly this `workspaceId`. A reader that leaves it out offers no Workspace admin page.
  workspaceAdmin?: WorkspaceAdminRight;
  open: (item: PageMatch) => void;
};
export const Host = createContext<ShortcutHostValue | null>(null);
