import type { ThreadSummary } from "../../chatThreadTypes";
import {
  conversationHref, conversationState, groupConversations, lastActivityOf, WorkspaceHomeSection, workspaceWords,
} from "../../chat/moduleApi";
import type { HomePayload } from "../../features/extensions/workspaceHomeContext";
import type { ViewContext } from "../../foundry/contracts";
import { text, useLocale } from "../../i18n/index";

export function RecentConversations({ conversations, context }: HomePayload & { context: ViewContext }) {
  const locale = useLocale();
  const id = context.workspaceId;
  if (!id) return null;
  const words = workspaceWords(locale);
  const { attention, running, recent } = groupConversations(conversations);
  const rowsOf = (threads: ThreadSummary[]) => threads.map((row) => ({
    id: row.id, href: conversationHref(id, row.id), title: row.title || words.untitled,
    state: conversationState(row, locale), at: lastActivityOf(row),
  }));
  const active = attention.length + running.length > 0;
  const none = active
    ? text(locale, "No other recent conversations.", "Keine weiteren aktuellen Unterhaltungen.") : words.noConversations;
  return <>
    {attention.length > 0 && <WorkspaceHomeSection rows={rowsOf(attention)}
      title={text(locale, "Needs attention", "Wartet auf Eingabe")} />}
    {running.length > 0 && <WorkspaceHomeSection rows={rowsOf(running)}
      title={text(locale, "In progress", "In Bearbeitung")} />}
    <WorkspaceHomeSection rows={rowsOf(recent)} status={recent.length ? "" : none}
      title={text(locale, "Recent conversations", "Aktuelle Unterhaltungen")} />
  </>;
}
