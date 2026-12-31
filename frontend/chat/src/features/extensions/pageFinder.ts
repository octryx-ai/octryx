import { createContext, useContext, useMemo } from "react";
import type { PageFinder, PageFinderInput, PageMatch } from "./pageFinderContract";

export type { PageFinderInput, PageMatch, WorkspaceAdminRight } from "./pageFinderContract";

export const PageFinderContext = createContext<PageFinder | null>(null);

const NO_MATCHES: readonly PageMatch[] = Object.freeze([]);

/** The pages this person can open that match the query; none for an empty query or outside `UiModules`. */
export function usePageFinder(input: PageFinderInput): readonly PageMatch[] {
  const finder = useContext(PageFinderContext);
  const { isAdmin, canReadWork, canManageWork, workspaceId, workspaceAdmin, connectors, locale, query } = input;
  return useMemo(
    () => finder?.find({ isAdmin, canReadWork, canManageWork, workspaceId, workspaceAdmin, connectors, locale, query }) ?? NO_MATCHES,
    [finder, isAdmin, canReadWork, canManageWork, workspaceId, workspaceAdmin, connectors, locale, query],
  );
}
