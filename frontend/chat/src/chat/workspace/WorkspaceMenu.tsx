import { useContext, useId, useState } from "react";
import { useLocale } from "../../i18n/index";
import { globalWorkspaceLabel, workspaceInitials } from "./globalWorkspaceModel";
import { conversationHref, conversationState, quickConversations, WorkspaceConversations } from "./recentConversations";
import type { useWorkspaceMenu } from "./useWorkspaceMenu";
import { WorkspaceGlyph } from "./WorkspaceGlyph";
import { workspaceWords } from "./workspaceWords";

export type WorkspaceOption = { id: string; name: string; isDefault?: boolean; is_default?: boolean };

type MenuControls = Pick<ReturnType<typeof useWorkspaceMenu>,
  "menuRef" | "searchRef" | "recentRef" | "onMenuKeyDown" | "onSearchKeyDown" | "onRecentKeyDown">;

const SEARCH_ABOVE_OPTIONS = 5;

function QuickConversations({ workspace, menu }: { workspace: WorkspaceOption; menu: MenuControls }) {
  const read = useContext(WorkspaceConversations);
  const locale = useLocale();
  const headingId = useId();
  if (!read) return null;
  const words = workspaceWords(locale);
  const rows = quickConversations(read(workspace.id));
  return (
    <div ref={menu.recentRef} role="group" aria-labelledby={headingId} className="global-workspace__recent"
      data-testid="global-workspace-recent" onKeyDown={menu.onRecentKeyDown}>
      <div id={headingId} className="global-workspace__heading">{words.recentIn(workspace.name)}</div>
      {rows.length ? rows.map((row) => {
        const state = conversationState(row, locale);
        return (
          <a key={row.id} className="global-workspace__recent-link" href={conversationHref(workspace.id, row.id)}>
            <span className="global-workspace__item-name">{row.title || words.untitled}</span>
            {state ? <span className="global-workspace__recent-state">{state}</span> : null}
          </a>
        );
      }) : <p className="global-workspace__status">{words.noConversations}</p>}
    </div>
  );
}

export function WorkspaceMenu({ id, projects, workspaceId, allowGlobal, menu, onChoose }: {
  id: string;
  projects: WorkspaceOption[];
  workspaceId: string;
  allowGlobal: boolean;
  menu: MenuControls;
  onChoose: (id: string) => void;
}) {
  // Lives only while the menu is open, so every opening starts with an empty search.
  const [query, setQuery] = useState("");
  const locale = useLocale();
  const words = workspaceWords(locale);
  const globalLabel = globalWorkspaceLabel(locale);
  const needle = query.trim().toLowerCase();
  const matches = projects.filter((project) => project.name.toLowerCase().includes(needle));
  const showGlobal = allowGlobal && globalLabel.toLowerCase().includes(needle);
  const searchable = projects.length + (allowGlobal ? 1 : 0) > SEARCH_ABOVE_OPTIONS;
  const current = projects.find((project) => project.id === workspaceId);
  const option = (value: string, name: string, initials: string, testId: string, extraClass = "") => {
    const selected = value ? value === workspaceId : !workspaceId;
    return (
      <button key={testId} type="button" role="menuitemradio" aria-checked={selected}
        className={`global-workspace__item${extraClass}${selected ? " is-current" : ""}`}
        data-testid={`global-workspace-item-${testId}`} onClick={() => onChoose(value)}>
        <span className="global-workspace__item-initials" aria-hidden="true">{initials}</span>
        <span className="global-workspace__item-name">{name}</span>
        {selected ? <WorkspaceGlyph className="global-workspace__check" path="m3.5 8.5 3 3 6-7" /> : null}
      </button>
    );
  };
  return (
    <div className="global-workspace__menu">
      {searchable ? (
        <input ref={menu.searchRef} type="search" className="global-workspace__search" aria-label={words.search}
          aria-controls={id} placeholder={words.search} autoComplete="off" value={query}
          onChange={(event) => setQuery(event.target.value)} onKeyDown={menu.onSearchKeyDown} />
      ) : <div className="global-workspace__heading">{words.workspace}</div>}
      <div ref={menu.menuRef} id={id} role="menu" aria-label={words.choose} className="global-workspace__list"
        onKeyDown={menu.onMenuKeyDown}>
        {matches.map((project) => option(project.id, project.name, workspaceInitials(project.name), project.id))}
        {showGlobal && matches.length ? <div role="separator" className="global-workspace__separator" /> : null}
        {showGlobal ? option("", globalLabel, "–", "global", " global-workspace__item--global") : null}
      </div>
      {searchable ? (
        <div role="status" className="global-workspace__status">
          {matches.length || showGlobal ? "" : words.noMatch}
        </div>
      ) : null}
      {current ? <QuickConversations workspace={current} menu={menu} /> : null}
    </div>
  );
}
