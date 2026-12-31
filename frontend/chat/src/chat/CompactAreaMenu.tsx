import { useShortcuts } from "./useShortcuts";
import { useState } from "react";
import { ADMIN_ENTRIES } from "../features/navigation/adminEntries";
import type { AdminTab } from "../features/governance/adminPanelTypes.governance";
import type { WorkspaceArea } from "../features/workspace/workspaceAreas";
import { LanguageSelect } from "../i18n/LanguageSelect";
import { text, useLocale } from "../i18n/index";
import { agentsCompactPages } from "./agents/agentsCompactPages";
import { areaDirectory, searchDestinations } from "./areaDirectory";
import { AREA_SHORTCUT_KEYS, onAreaMenuKeyDown } from "./areaMenuKeyboard";
import { currentDestination, pageLabel, pageMatches, type AreaPage } from "./areaNavigationModel";
import { CompanionLogoTrigger } from "./companion/CompanionHost";
import type { PageTarget } from "./shortcutTargets";
import { useCompactMenuDisclosure } from "./useCompactMenuDisclosure";
import { workEntryText } from "./work/workNavText";
import { entryViewParam, WORK_AREA_ENTRIES } from "./work/workAreaMenu";
import { visibleToReader } from "./work/workAccess";
import { workflowsCompactPages } from "./workflowsCompactPages";
import { GlobalWorkspaceSwitch } from "./workspace/GlobalWorkspaceSwitch";
import type { WorkspaceDestination } from "./workspaceDestinations";
import type { ProjectOption } from "../chatOptionTypes";
import "./compact-area-menu.css";

type CompactAreaMenuProps = {
  activeArea: WorkspaceArea;
  canManageWork?: boolean;
  projects?: ProjectOption[];
  fallbackWorkspaceId?: string | null;
  isAdmin: boolean;
  canReadWork: boolean;
  /** A Work page opens with its address field (`work_view` / `coding_view`), the area page reads it on open. */
  onSelectArea: (area: WorkspaceArea, params?: Record<string, string>) => void;
  onSelectAdminTab: (tab: AdminTab) => void;
};

type MenuPage = AreaPage & { target: PageTarget };
/** An area with its pages; `shown` is false when only pages of it match the search. */
type MenuGroup = { item: WorkspaceDestination; shown: boolean; pages: MenuPage[] };

// An area's own sub-navigation is hidden on a phone, so its pages are listed below it here.
function areaPages(area: WorkspaceArea, props: CompactAreaMenuProps): MenuPage[] {
  const { canManageWork = false, onSelectArea, onSelectAdminTab } = props;
  if (area === "agents") return agentsCompactPages(props);
  if (area === "workflows") return workflowsCompactPages(props);
  if (area === "admin") {
    return ADMIN_ENTRIES.map((entry) => ({
      id: `admin:${entry.key}`, label: entry.label, testId: `compact-admin-${entry.key}`,
      target: { area, params: { tab: entry.tab } },
      open: () => onSelectAdminTab(entry.tab),
    }));
  }
  const pages: MenuPage[] = WORK_AREA_ENTRIES
    .filter((entry) => entry.host === area && (canManageWork || visibleToReader(entry.host, entry.key)))
    .map((entry) => {
      const view = entryViewParam(entry);
      const params = { [view.name]: view.value };
      return {
        id: `${entry.host}:${entry.key}`, label: entry.label, de: workEntryText("de", entry), testId: `compact-work-${entry.key}`,
        target: { area: entry.host, params },
        open: () => onSelectArea(entry.host, params),
      };
    });
  if (area === "coding" && props.isAdmin) {
    const params = { coding_view: "knowledge" };
    pages.push({ id: "coding:knowledge", label: "Engineering knowledge", de: "Technisches Wissen",
      testId: "compact-work-knowledge", target: { area, params }, open: () => onSelectArea(area, params) });
  }
  return pages;
}

function menuGroups(destinations: WorkspaceDestination[], query: string, props: CompactAreaMenuProps): MenuGroup[] {
  const found = new Set(searchDestinations(destinations, query).map((item) => item.area));
  return destinations.map((item) => {
    const shown = found.has(item.area);
    const pages = areaPages(item.area, props);
    return { item, shown, pages: shown ? pages : pages.filter((page) => pageMatches(page, query)) };
  }).filter((group) => group.shown || group.pages.length);
}

function CompactMenuGroup({ group: { item, shown, pages }, isCurrent, onOpenArea, choose }: {
  group: MenuGroup; isCurrent: boolean; onOpenArea: (item: WorkspaceDestination) => void; choose: (open: () => void) => void;
}) {
  const locale = useLocale();
  return (
    <>
      {shown ? (
        <button className="compact-area-menu__item" type="button" data-area-item="" data-testid={`compact-area-${item.area}`}
          aria-current={isCurrent ? "page" : undefined}
          onClick={() => choose(() => onOpenArea(item))}>{item.label}</button>
      ) : null}
      {pages.map((page) => (
        <button key={page.id} type="button" className="compact-area-menu__item compact-area-menu__sub" data-area-item=""
          data-testid={page.testId} onClick={() => choose(page.open)}>{pageLabel(locale, page)}</button>
      ))}
    </>
  );
}

export function CompactAreaMenu(props: CompactAreaMenuProps) {
  const { activeArea, isAdmin, canReadWork, onSelectArea, onSelectAdminTab, projects = [], fallbackWorkspaceId = null } = props;
  const locale = useLocale();
  const [query, setQuery] = useState("");
  const destinations = areaDirectory(isAdmin, canReadWork, locale);
  const current = currentDestination(destinations, activeArea);
  const currentLabel = current?.label ?? text(locale, "Workspace", "Arbeitsbereich");
  const groups = menuGroups(destinations, query, props);
  const shortcuts = useShortcuts(query, {
    areas: groups.filter((group) => group.shown).map((group) => group.item),
    activeArea,
    pages: groups.flatMap((group) => group.pages.map((page) => page.target)),
  });
  const { menu, summary, search, choose, onToggle, onKeyDown } = useCompactMenuDisclosure(() => setQuery(""));
  const openArea = (item: WorkspaceDestination) => {
    if (item.adminTab) onSelectAdminTab(item.adminTab);
    else onSelectArea(item.area);
  };
  const searchLabel = text(locale, "Search areas and pages", "Bereiche und Seiten suchen");

  return (
    <div className="compact-area-menu">
      <details ref={menu} onToggle={onToggle} onKeyDown={onKeyDown}>
        <summary ref={summary} aria-keyshortcuts={AREA_SHORTCUT_KEYS}
          aria-label={text(locale, `Navigation menu: ${currentLabel}`, `Navigationsmenü: ${currentLabel}`)}>
          {text(locale, "Menu", "Menü")} <span aria-hidden="true">·</span> {currentLabel}
        </summary>
        <nav aria-label={text(locale, "Workspace navigation", "Navigation im Arbeitsbereich")} onKeyDown={onAreaMenuKeyDown}>
          <input ref={search} type="search" className="compact-area-menu__search" aria-label={searchLabel}
            placeholder={searchLabel} autoComplete="off" value={query} onChange={(event) => setQuery(event.target.value)} />
          {groups.map((group) => (
            <CompactMenuGroup key={group.item.area} group={group} isCurrent={group.item === current} onOpenArea={openArea} choose={choose} />
          ))}
          {shortcuts.items(choose, true)}
          <div role="status" className="compact-area-menu__status">
            {groups.length || shortcuts.count ? "" : text(locale, "No matching areas or pages", "Keine passenden Bereiche oder Seiten")}
          </div>
          <LanguageSelect className="compact-area-menu__language" />
        </nav>
      </details>
      {/* On narrow screens the rail is hidden; the one Workspace switch and Octryx sit at the end of this bar. */}
      <GlobalWorkspaceSwitch variant="compact" projects={projects} fallbackWorkspaceId={fallbackWorkspaceId}
        allowGlobal={isAdmin} />
      <CompanionLogoTrigger className="octryx-trigger--compact" testId="octryx-button-compact" />
    </div>
  );
}
