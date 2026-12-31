import { text, useLocale } from "../i18n/index";

// The explicit switch between the active Workspace's chats and all chats (threadScope.ts).
export function ThreadScopeToggle({ allWorkspaces, hiddenChats, hiddenWorkspaces, workspaceName, searching = false, onChange }: {
  allWorkspaces: boolean;
  hiddenChats: number;
  hiddenWorkspaces: number;
  workspaceName: string;
  searching?: boolean;
  onChange: (allWorkspaces: boolean) => void;
}) {
  const locale = useLocale();
  if (!allWorkspaces && !hiddenWorkspaces) return null;
  const single = hiddenChats === 1;
  const more = searching
    ? text(locale, single ? "more match" : "more matches", single ? "weiterer Treffer" : "weitere Treffer")
    : text(locale, single ? "more chat" : "more chats", single ? "weiterer Chat" : "weitere Chats");
  const label = allWorkspaces
    ? text(locale, `Only ${workspaceName || "this workspace"}`, `Nur ${workspaceName || "dieser Arbeitsbereich"}`)
    : `${text(locale, "All workspaces", "Alle Arbeitsbereiche")} · ${hiddenChats} ${more}`;
  return (
    <button type="button" className="thread-scope__toggle" aria-pressed={allWorkspaces}
      data-testid="thread-scope-toggle" onClick={() => onChange(!allWorkspaces)}>
      {label}
    </button>
  );
}
