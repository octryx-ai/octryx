import type { AdminTab } from "../../features/governance/adminPanelTypes.governance";
import type { WorkspaceArea } from "../../features/workspace/workspaceAreas";
import type { AreaPage } from "../areaNavigationModel";
import type { PageTarget } from "../shortcutTargets";
import { AGENTS_AREA_ENTRIES } from "./agentsAreaMenu";

type Openers = {
  isAdmin: boolean;
  onSelectArea: (area: WorkspaceArea, params?: Record<string, string>) => void;
  onSelectAdminTab: (tab: AdminTab) => void;
};

/** The Agents pages below "Agents" in the compact menu; the builder pages are listed for a platform admin only. */
export function agentsCompactPages({ isAdmin, onSelectArea, onSelectAdminTab }: Openers): Array<AreaPage & { target: PageTarget }> {
  return AGENTS_AREA_ENTRIES.flatMap<AreaPage & { target: PageTarget }>((entry) => {
    if (entry.host === "agents") {
      const params = { agents_view: entry.key };
      return [{ id: `agents:${entry.key}`, label: entry.label, de: entry.de, testId: `compact-agents-${entry.key}`,
        target: { area: "agents" as const, params }, open: () => onSelectArea("agents", params) }];
    }
    if (!isAdmin) return [];
    // "Agents" below "Agents" would name two different pages the same.
    const names = entry.tab === "agents" ? { label: "Manage agents", de: "Agenten verwalten" } : { label: entry.label, de: entry.de };
    return [{ id: `agents:${entry.tab}`, ...names, testId: `compact-agents-${entry.tab}`,
      target: { area: "agents" as const, params: { tab: entry.tab } }, open: () => onSelectAdminTab(entry.tab) }];
  });
}
