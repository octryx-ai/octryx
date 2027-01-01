import type { WorkspaceArea } from "../workspace/workspaceAreas";

export const NAVIGATION_SLOT = "workspace.navigation";

export type PageLocale = "en" | "de";

export type PageShortcut = {
  id: string;
  area: WorkspaceArea;
  params: Readonly<Record<string, string>>;
  label: Readonly<Record<PageLocale, string>>;
  keywords: Readonly<Record<PageLocale, readonly string[]>>;
};

// Data only: a shortcut names a page of the app. Who may open it is decided by the host, never stated here.
export type NavigationContribution = {
  id: string;
  version: 1;
  slot: typeof NAVIGATION_SLOT;
  pages: readonly PageShortcut[];
};

/** Admin or owner of the Workspace in `workspaceId` ("active"), of some Workspace ("any"), or of none as far as known. */
export type WorkspaceAdminRight = "none" | "any" | "active";

export type PageAccess = {
  isAdmin: boolean;
  canReadWork: boolean;
  canManageWork: boolean;
  workspaceId: string | null;
  // Left out means unknown, which counts as "none".
  workspaceAdmin?: WorkspaceAdminRight;
  // Keys of the installed connectors. Left out means unknown: a page that needs a connector is not offered.
  connectors?: readonly string[];
};

export type PageFinderInput = PageAccess & { locale: PageLocale; query: string };

export type PageMatch = { id: string; label: string; area: WorkspaceArea; params: Record<string, string> };

export type PageFinder = {
  find(input: PageFinderInput): readonly PageMatch[];
  // Labels of quarantined entries, for the build checks.
  rejected: readonly string[];
};
