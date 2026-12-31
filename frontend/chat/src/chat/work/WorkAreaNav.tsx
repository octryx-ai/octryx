import { engineeringLabel } from "../coding/engineeringNavigation";
import { text, useLocale } from "../../i18n/index";
import { CodingNavIcon, type CodingNavKey } from "../coding/CodingAreaNav";
import { WorkNavIcon } from "./WorkNavIcon";
import { WORK_AREA_ENTRIES, type WorkAreaHost } from "./workAreaMenu";
import { workEntryText, workGroupText } from "./workNavText";
import type { WorkNavKey } from "./workTypes";
import type { PluginSlotEntry } from "../../features/plugins/pluginUiModel";
import { visibleToReader } from "./workAccess";

export type WorkPluginGroup = { pluginName: string; installId: string; pages: PluginSlotEntry[] };

// A plugin's page (plugins contract §4): one glyph for all of them, the plugin's name is the group above.
function PluginPageIcon() {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true">
      <path d="M4 4h12v12H4z" />
      <path d="M4 8h12" />
    </svg>
  );
}

// Both areas share a registry. Only pages of the current area appear in its sidebar.
export function WorkAreaNav({ host, activeKey, onSelectLocal, openEngineering, plugins = [], activePlugin = null, onOpenPlugin,
  canManage = true }: {
  openEngineering?: () => void;
  host: WorkAreaHost;
  activeKey: string;
  onSelectLocal: (key: string) => void;
  plugins?: WorkPluginGroup[];
  activePlugin?: string | null;
  onOpenPlugin?: (key: string) => void;
  /** False for a Workspace member without the Work role: the pages that configure or start work are not shown. */
  canManage?: boolean;
}) {
  const locale = useLocale();
  let currentGroup = "";
  return (
    <nav className="work-area__nav" aria-label={host === "work" ? text(locale, "Work navigation", "Arbeitsnavigation") : text(locale, "Coding navigation", "Coding-Navigation")}>
      {WORK_AREA_ENTRIES.filter((entry) => entry.host === host && (canManage || visibleToReader(host, entry.key))).map((entry) => {
        const showGroup = entry.group !== currentGroup;
        currentGroup = entry.group;
        const active = !activePlugin && entry.key === activeKey;
        const label = workEntryText(locale, entry);
        return (
          <div key={`${entry.host}:${entry.key}`} className="work-area__nav-row">
            {showGroup ? <div className="work-area__nav-section">{workGroupText(locale, entry.group)}</div> : null}
            <button type="button" className={`work-area__nav-button ${active ? "is-active" : ""}`}
              aria-current={active ? "page" : undefined} title={label} data-entry={`${entry.host}:${entry.key}`}
              onClick={() => onSelectLocal(entry.key)}>
              {entry.host === "work" ? <WorkNavIcon navKey={entry.key as WorkNavKey} /> : <CodingNavIcon navKey={entry.key as CodingNavKey} />}
              <span>{label}</span>
            </button>
          </div>
        );
      })}
      {host === "coding" && openEngineering ? <div className="work-area__nav-row">
        <button type="button" className="work-area__nav-button" data-entry="coding:knowledge"
          title={engineeringLabel(locale)} onClick={openEngineering}>
          <CodingNavIcon navKey="knowledge" /><span>{engineeringLabel(locale)}</span>
        </button>
      </div> : null}
      {plugins.map((group) => (
        <div key={group.installId} className="work-area__nav-row" data-testid="work-nav-plugin">
          <div className="work-area__nav-section">{group.pluginName}</div>
          {group.pages.map((page) => {
            const active = page.key === activePlugin;
            return (
              <button key={page.key} type="button" className={`work-area__nav-button ${active ? "is-active" : ""}`}
                aria-current={active ? "page" : undefined} title={page.slot.title} data-entry={`plugin:${page.key}`}
                onClick={() => onOpenPlugin?.(page.key)}>
                <PluginPageIcon />
                <span>{page.slot.title}</span>
              </button>
            );
          })}
        </div>
      ))}
    </nav>
  );
}
