import type { AdminTab } from "../features/governance/adminPanelTypes.governance";
import { ADMIN_AREA_CONFIGS, isAdminTabRefVisible, listAdminAreaTabRefs } from "../features/navigation/adminPanelAreas";
import { navTabLabel } from "../features/navigation/navigationText";
import type { AreaPage } from "./areaNavigationModel";
import type { PageTarget } from "./shortcutTargets";

type Openers = { isAdmin: boolean; onSelectAdminTab: (tab: AdminTab) => void };

/** The sidebar pages of Workflows below "Workflows" in the compact menu; the area's own entry opens its default page. */
export function workflowsCompactPages({ isAdmin, onSelectAdminTab }: Openers): Array<AreaPage & { target: PageTarget }> {
  return listAdminAreaTabRefs("workflows", isAdmin)
    .filter((ref) => isAdminTabRefVisible(ref, isAdmin) && ref.id !== ADMIN_AREA_CONFIGS.workflows.defaultTab)
    .map(({ id, label = id }) => ({
      id: `workflows:${id}`, label, de: navTabLabel("de", id, label), testId: `compact-workflows-${id}`,
      target: { area: "workflows" as const, params: { tab: id } },
      open: () => onSelectAdminTab(id),
    }));
}
