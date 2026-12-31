// The Coding page's navigation rail: Coding destinations and the collapse toggle.

import { text, useLocale } from "../../i18n/index";
import { AreaTitle } from "../workspace/AreaTitle";
import { WorkAreaNav } from "../work/WorkAreaNav";
import type { CodingNavKey } from "./codingNav";


export function CodingAreaSidebar({ sidebarCollapsed, toggleSidebarCollapsed, activeNav, setActiveNav, openEngineering }: {
  sidebarCollapsed: boolean;
  toggleSidebarCollapsed: () => void;
  openEngineering?: () => void;
  activeNav: CodingNavKey;
  setActiveNav: (key: CodingNavKey) => void;
}) {
  const locale = useLocale();
  return (
    <aside className="work-area__sidebar">
      <div className="work-area__brand">
        <div>
          <div className="work-area__eyebrow">{text(locale, "Area", "Bereich")}</div>
          <AreaTitle area="Coding" className="work-area__title" />
        </div>
        <button
          type="button"
          className="work-area__collapse"
          onClick={toggleSidebarCollapsed}
          aria-label={sidebarCollapsed ? text(locale, "Expand Coding navigation", "Coding-Navigation öffnen") : text(locale, "Collapse Coding navigation", "Coding-Navigation einklappen")}
          title={sidebarCollapsed ? text(locale, "Expand navigation", "Navigation öffnen") : text(locale, "Collapse navigation", "Navigation einklappen")}
        >
          <svg viewBox="0 0 20 20" aria-hidden="true">
            <path d={sidebarCollapsed ? "M7 5l5 5-5 5" : "M13 5l-5 5 5 5"} />
          </svg>
        </button>
      </div>
      <WorkAreaNav host="coding" openEngineering={openEngineering} activeKey={activeNav} onSelectLocal={(key) => setActiveNav(key as CodingNavKey)} />
    </aside>
  );
}
