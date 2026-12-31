import type { ReactNode } from "react";
import { createHostSlot } from "../../foundry/registry";
import { PageFinderContext } from "./pageFinder";
import { createPageFinder } from "./pageFinderRegistry";
import { RunFindingsContext, type Payload } from "./runFindingsContext";
import { WorkspaceHomeContext, type HomePayload } from "./workspaceHomeContext";

const home = import.meta.glob<{ contribution?: unknown }>("../../modules/*/home.contribution.ts", { eager: true });
const homeRegistry = createHostSlot<HomePayload>({
  name: "workspace.home", requires: [], scope: "workspace",
  contributions: Object.keys(home).sort().map((path) => home[path].contribution),
});

// Build-time discovery of trusted modules only. External plugins must continue to use the isolated plugin bridge.
import.meta.glob("../../modules/*/findings.css", { eager: true });
// Whole modules, not a named import: a missing export then becomes a quarantined entry instead of a link error.
const modules = import.meta.glob<{ contribution?: unknown }>("../../modules/*/findings.contribution.ts", { eager: true });
const registry = createHostSlot<Payload>({
  name: "run.findings", requires: [], scope: "both",
  contributions: Object.keys(modules).sort().map((path) => modules[path].contribution),
});

const navigation = import.meta.glob<{ contribution?: unknown }>("../../modules/*/navigation.contribution.ts", { eager: true });
const pageFinder = createPageFinder(Object.keys(navigation).sort().map((path) => navigation[path].contribution));

export function UiModules({ children }: { children: ReactNode }) {
  return <WorkspaceHomeContext.Provider value={homeRegistry}>
    <RunFindingsContext.Provider value={registry}>
      <PageFinderContext.Provider value={pageFinder}>{children}</PageFinderContext.Provider>
    </RunFindingsContext.Provider>
  </WorkspaceHomeContext.Provider>;
}
