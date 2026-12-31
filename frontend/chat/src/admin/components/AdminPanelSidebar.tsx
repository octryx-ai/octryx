import { useEffect, useRef } from "react";
import { scrollToShow } from "../../layout/SegmentedTabs";
import { navGroupLabel } from "../../features/navigation/navigationText";
import { AdminExternalNavButtons, type AdminExternalNavEntry } from "../../features/navigation/AdminExternalNav";
import type { getAdminAreaTabGroups } from "../../features/navigation/adminPanelAreaTabGroups";
import { externalOnlyGroups } from "../../features/navigation/externalNavGroups";
import type { AdminTab } from "../../features/governance/adminPanelTypes.governance";
import { text, useLocale } from "../../i18n/index";

type TabGroup = ReturnType<typeof getAdminAreaTabGroups>[number];
type TabEntry = TabGroup["tabs"][number];
type NavProps = { tab: AdminTab; sidebarTab: AdminTab; setTab: (tab: AdminTab) => void };

// On a phone the Operations menu is one sideways-scrolling row; the open page's entry is scrolled into it.
function useOpenEntryInView(tab: AdminTab) {
  const aside = useRef<HTMLElement>(null);
  useEffect(() => {
    const row = aside.current;
    const entry = row?.querySelector?.(".admin-panel__tab--active");
    if (!row || !entry || row.scrollWidth <= row.clientWidth) return;
    const box = entry.getBoundingClientRect();
    const left = box.left - row.getBoundingClientRect().left + row.scrollLeft;
    row.scrollLeft = scrollToShow(row.scrollLeft, row.clientWidth, left, box.width);
  }, [tab]);
  return aside;
}

// The menu of an admin area: the groups of its other component first, then its own.
export function AdminPanelSidebar({ sectionLabel, title, fullTitle, collapsed, onToggle, groups, externalNav, ...nav }: NavProps & {
  sectionLabel: string;
  title: string;
  /** The title with the active Workspace, shown on hover when it says more than the title. */
  fullTitle: string;
  collapsed: boolean;
  onToggle: () => void;
  groups: TabGroup[];
  externalNav: AdminExternalNavEntry[];
}) {
  const locale = useLocale();
  const aside = useOpenEntryInView(nav.tab);
  return (
    <aside ref={aside} className="admin-panel__sidebar">
      <SidebarHead sectionLabel={sectionLabel} title={title} fullTitle={fullTitle} collapsed={collapsed} onToggle={onToggle} />
      {externalOnlyGroups(externalNav, groups.map((group) => group.label)).map((group) => (
        <section key={`external:${group.label}`} className="admin-panel__tab-group">
          <div className="admin-panel__tab-group-label">{navGroupLabel(locale, group.label)}</div>
          <AdminExternalNavButtons entries={group.entries} />
        </section>
      ))}
      {groups.map((group) => <SidebarGroup key={group.label} group={group} externalNav={externalNav} {...nav} />)}
    </aside>
  );
}

function SidebarHead({ sectionLabel, title, fullTitle, collapsed, onToggle }: {
  sectionLabel: string; title: string; fullTitle: string; collapsed: boolean; onToggle: () => void;
}) {
  const locale = useLocale();
  const toggleLabel = collapsed
    ? text(locale, "Expand navigation", "Navigation ausklappen")
    : text(locale, "Collapse navigation", "Navigation einklappen");
  return (
    <div className="admin-panel__sidebar-logo">
      <div className="admin-panel__sidebar-brand">
        <span className="admin-panel__sidebar-title">
          {sectionLabel}
        </span>
        <span className="admin-panel__sidebar-subtitle" title={fullTitle !== title ? fullTitle : undefined}>
          {title}
        </span>
      </div>
      <button
        type="button"
        className="admin-panel__sidebar-collapse"
        onClick={onToggle}
        aria-expanded={!collapsed}
        aria-label={toggleLabel}
        title={toggleLabel}
      >
        <svg viewBox="0 0 20 20" aria-hidden="true">
          <path d={collapsed ? "M7 5l5 5-5 5" : "M13 5l-5 5 5 5"} />
        </svg>
      </button>
    </div>
  );
}

function SidebarGroup({ group, tab, sidebarTab, setTab, externalNav }: NavProps & {
  group: TabGroup; externalNav: AdminExternalNavEntry[];
}) {
  const locale = useLocale();
  return (
    <section className="admin-panel__tab-group">
      {group.label ? <div className="admin-panel__tab-group-label">{navGroupLabel(locale, group.label)}</div> : null}
      {/* Entries of the same group from the area's other component come first, in the menu's order. */}
      <AdminExternalNavButtons entries={externalNav.filter((entry) => entry.group === group.label && entry.position !== "end")} />
      {group.tabs.map((entry) => (
        <SidebarEntry key={entry.id} entry={entry} tab={tab} sidebarTab={sidebarTab} setTab={setTab} />
      ))}
      <AdminExternalNavButtons entries={externalNav.filter((entry) => entry.group === group.label && entry.position === "end")} />
    </section>
  );
}

function SidebarEntry({ entry, tab, sidebarTab, setTab }: NavProps & { entry: TabEntry }) {
  const childActive = entry.children?.some(
    (child) => child.id === tab,
  );
  return (
    <div className="admin-panel__tab-tree">
      <button
        type="button"
        className={`admin-panel__tab ${
          sidebarTab === entry.id || childActive
            ? "admin-panel__tab--active"
            : ""
        }`}
        onClick={() => setTab(entry.id)}
        aria-current={tab === entry.id ? "page" : sidebarTab === entry.id ? "location" : undefined}
        aria-label={entry.label}
        title={entry.label}
      >
        {entry.icon}
        <span className="admin-panel__tab-label">
          {entry.label}
        </span>
      </button>
      {entry.children && (tab === entry.id || childActive) ? (
        <div className="admin-panel__subtabs">
          {entry.children.map((child) => (
            <button
              key={child.id}
              type="button"
              className={`admin-panel__subtab ${
                tab === child.id
                  ? "admin-panel__subtab--active"
                  : ""
              }`}
              onClick={() => setTab(child.id)}
              aria-current={tab === child.id ? "page" : undefined}
            >
              {child.label}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}
