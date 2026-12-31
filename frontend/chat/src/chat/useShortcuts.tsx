import { useContext, useMemo } from "react";
import { installedKeys } from "../features/connectors/connectorPresence";
import { useInstalledConnectors } from "../features/connectors/installedConnectors";
import { usePageFinder } from "../features/extensions/pageFinder";
import type { WorkspaceArea } from "../features/workspace/workspaceAreas";
import { useLocale } from "../i18n/index";
import { AREA_LABELS } from "./areaLabels";
import { Host } from "./shortcutContext";
import { areaTarget, withoutShownPages, type PageTarget } from "./shortcutTargets";
import type { WorkspaceDestination } from "./workspaceDestinations";

/** What the menu lists itself; a page one of these entries opens is not offered again. */
type ShownEntries = { areas: readonly WorkspaceDestination[]; activeArea?: WorkspaceArea; pages?: readonly PageTarget[] };

export function useShortcuts(query: string, { areas, activeArea, pages = [] }: ShownEntries) {
  const host = useContext(Host);
  const locale = useLocale();
  const canManageWork = host?.canManageWork ?? false;
  // Asked for once somebody searches; until the answer is there, no page that needs a connector is listed.
  const { status, native } = useInstalledConnectors(Boolean(host && query));
  const connectors = useMemo(() => installedKeys({ status, native }), [status, native]);
  const found = usePageFinder({
    workspaceAdmin: host?.workspaceAdmin, connectors,
    isAdmin: host?.isAdmin ?? false, canReadWork: host?.canReadWork ?? false,
    canManageWork, workspaceId: host?.workspaceId ?? null,
    locale, query: host ? query : "",
  });
  const matches = withoutShownPages(found, [...areas.map((item) => areaTarget(item, activeArea, canManageWork)), ...pages]);
  return {
    count: host ? matches.length : 0,
    /** `choose` closes the menu and moves the focus to its trigger, then opens the page, as for an area. */
    items: (choose: (open: () => void) => void, compact = false) => host && matches.map((item) => (
      <button key={item.id} type="button" className={compact ? "compact-area-menu__item compact-area-menu__sub" : "area-switcher__item"}
        data-area-item="" data-page-id={item.id}
        onClick={() => choose(() => host.open(item))}>
        <span>{item.label}</span> <small>{AREA_LABELS[item.area][locale]}</small>
      </button>
    )),
  };
}
