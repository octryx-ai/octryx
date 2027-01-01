// Chats: every chat of the chosen Workspace (Server and Mac chats, terminal sessions), searchable and filtered by
// status, a new chat one tap away, and below what runs on the person's Macs outside Octryx (live sessions, sessions
// that can be taken over).

import { useState, type ReactNode } from "react";
import { text, useLocale } from "../i18n/index";
import { ChatFilterBar } from "./ChatFilterBar";
import { ChatRows, LiveRows, LocalRows } from "./ChatList";
import { chatFilterCounts, inChatFilter, sessionStatus, threadStatus, type ChatFilter } from "./chatStatus";
import { Icon } from "./icons";
import type { DeviceThread, LocalSession } from "./mobileDeviceChats";
import type { LiveSession } from "./mobileLiveSessions";
import type { TerminalSession } from "./mobileTerminalSessions";
import { TabHeader } from "./PageHeader";
import { keepChatFilter, keepChatSearch, keptChatFilter, keptChatSearch } from "./pageViewMemory";

type Props = {
  switcher: ReactNode;
  threads: DeviceThread[];
  sessions: TerminalSession[];
  liveSessions: LiveSession[];
  localSessions: LocalSession[];
  loading: boolean;
  onOpenThread: (thread: DeviceThread) => void;
  onOpenSession: (session: TerminalSession) => void;
  onOpenLive: (session: LiveSession) => void;
  onOpenLocal: (session: LocalSession) => void;
  onNewChat: () => void;
};

const matches = (value: string | null | undefined, query: string) => String(value ?? "").toLowerCase().includes(query);

/** The chats the search and the status filter leave; both survive a visit to a chat. */
function useChatView(threads: DeviceThread[], sessions: TerminalSession[]) {
  const [query, setQuery] = useState(keptChatSearch);
  const [filter, setFilter] = useState(keptChatFilter);
  const search = (next: string) => {
    keepChatSearch(next);
    setQuery(next);
  };
  const choose = (next: ChatFilter) => {
    keepChatFilter(next);
    setFilter(next);
  };
  const q = query.trim().toLowerCase();
  const foundThreads = q ? threads.filter((thread) => matches(thread.title, q) || matches(thread.projectName, q)) : threads;
  const foundSessions = q ? sessions.filter((session) => matches(session.title, q) || matches(session.workspace, q)) : sessions;
  return {
    query, search, filter, choose,
    counts: chatFilterCounts([
      ...foundThreads.map(threadStatus),
      ...foundSessions.map((session) => sessionStatus(session.activity)),
    ]),
    threads: foundThreads.filter((thread) => inChatFilter(threadStatus(thread), filter)),
    sessions: foundSessions.filter((session) => inChatFilter(sessionStatus(session.activity), filter)),
  };
}
type ChatView = ReturnType<typeof useChatView>;

function ChatSearch({ view }: { view: ChatView }) {
  const label = text(useLocale(), "Search chats", "Chats durchsuchen");
  return (
    <label className="m-search">
      <Icon name="search" size={18} />
      <input
        type="search"
        aria-label={label}
        placeholder={label}
        value={view.query}
        onChange={(event) => view.search(event.target.value)}
      />
    </label>
  );
}

/** Why no chat shows, with the one way out of it. */
function NoChats({ view, total, loading, onNewChat }: { view: ChatView; total: number; loading: boolean; onNewChat: () => void }) {
  const locale = useLocale();
  const query = view.query.trim();
  if (loading && total === 0) return <p className="m-empty">{text(locale, "Loading…", "Wird geladen…")}</p>;
  const [reason, action, onAction] =
    total === 0
      ? [
          text(locale, "No chats in this Workspace yet. Start one on the Server or on one of your Macs.",
            "Noch keine Chats in diesem Arbeitsbereich. Starte einen auf dem Server oder auf einem deiner Macs."),
          text(locale, "Start a chat", "Chat starten"),
          onNewChat,
        ]
      : view.counts.all === 0
        ? [
            text(locale, `No chat matches “${query}”.`, `Kein Chat passt zu „${query}“.`),
            text(locale, "Clear search", "Suche löschen"),
            () => view.search(""),
          ]
        : [
            text(locale, "No chat has this status right now.", "Gerade hat kein Chat diesen Status."),
            text(locale, "Show all chats", "Alle Chats zeigen"),
            () => view.choose("all"),
          ];
  return (
    <div className="m-empty">
      <p>{reason}</p>
      <button type="button" className="m-secondary" onClick={onAction}>{action}</button>
    </div>
  );
}

function MacSections({ liveSessions, localSessions, onOpenLive, onOpenLocal }:
  Pick<Props, "liveSessions" | "localSessions" | "onOpenLive" | "onOpenLocal">) {
  const locale = useLocale();
  return (
    <>
      {liveSessions.length > 0 && (
        <section aria-labelledby="m-live">
          <h2 id="m-live" className="m-section">{text(locale, "Running on your Macs", "Läuft auf deinen Macs")}</h2>
          <LiveRows sessions={liveSessions} onOpen={onOpenLive} />
        </section>
      )}
      {localSessions.length > 0 && (
        <section aria-labelledby="m-local">
          <h2 id="m-local" className="m-section">{text(locale, "Claude Code on your Macs", "Claude Code auf deinen Macs")}</h2>
          <LocalRows sessions={localSessions} onOpen={onOpenLocal} />
        </section>
      )}
    </>
  );
}

export function ChatsPage(props: Props) {
  const { switcher, loading, onOpenThread, onOpenSession, onNewChat } = props;
  const locale = useLocale();
  const view = useChatView(props.threads, props.sessions);
  const total = props.threads.length + props.sessions.length;
  const shown = view.threads.length + view.sessions.length;
  return (
    <>
      <TabHeader
        title={text(locale, "Chats", "Chats")}
        switcher={switcher}
        actions={
          <button type="button" className="m-pill-button" onClick={onNewChat}>
            <Icon name="plus" size={18} />
            {text(locale, "New chat", "Neuer Chat")}
          </button>
        }
      />
      <main className="m-body">
        {total > 0 && (
          <div className="m-chat-tools">
            <ChatSearch view={view} />
            <ChatFilterBar counts={view.counts} active={view.filter} onChoose={view.choose} />
          </div>
        )}
        <section aria-label={text(locale, "Chats", "Chats")}>
          {shown === 0 && <NoChats view={view} total={total} loading={loading} onNewChat={onNewChat} />}
          <ChatRows threads={view.threads} sessions={view.sessions} onOpenThread={onOpenThread} onOpenSession={onOpenSession} />
        </section>
        <MacSections {...props} />
      </main>
    </>
  );
}
