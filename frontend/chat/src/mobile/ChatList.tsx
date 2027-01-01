// The person's chats as rows (Home shows the newest, Chats all of them): Server chats and chats on a Mac, the
// octryx-claude sessions in a terminal, the Claude Code sessions running on the Macs and the ones that can be taken over.
// Every row says its status in words next to a shape of its own.

import type { ReactNode } from "react";
import { text, useLocale, type Locale } from "../i18n/index";
import { sessionStatus, threadStatus, type ChatStatus } from "./chatStatus";
import { ChatStatusMark, ChatStatusText } from "./ChatStatusMark";
import { runLine, runLineText } from "./engineSeatModel";
import { localRunLine, relativeTime, threadPlaceText } from "./mobileChatText";
import { billingLabel, isFork, type DeviceThread, type LocalSession } from "./mobileDeviceChats";
import { type LiveSession } from "./mobileLiveSessions";
import { homeRows, type TerminalSession } from "./mobileTerminalSessions";

function ChatRow({ status, title, state, facts, note, when, onOpen }: {
  status: ChatStatus;
  title: ReactNode;
  // The status in the row's own words, where it is not the chat status itself.
  state?: string;
  facts: (string | null | undefined)[];
  note?: string;
  when?: string;
  onOpen: () => void;
}) {
  const more = facts.filter(Boolean).join(" · ");
  return (
    <li>
      <button type="button" className="m-row m-row-chat" onClick={onOpen}>
        <ChatStatusMark status={status} />
        <span className="m-row-text">
          <b>{title}</b>
          <span>
            {state ? <span className="m-chat-status" data-testid="m-chat-status">{state}</span> : <ChatStatusText status={status} />}
            {more && ` · ${more}`}
          </span>
          {note && <span>{note}</span>}
        </span>
        {when && <span className="m-when">{when}</span>}
      </button>
    </li>
  );
}

export function ChatRows({
  threads,
  sessions,
  limit,
  onOpenThread,
  onOpenSession,
}: {
  threads: DeviceThread[];
  sessions: TerminalSession[];
  limit?: number;
  onOpenThread: (thread: DeviceThread) => void;
  onOpenSession: (session: TerminalSession) => void;
}) {
  const locale = useLocale();
  const rows = homeRows(sessions, threads).slice(0, limit ?? Infinity);
  if (!rows.length) return null;
  return (
    <ul className="m-rows m-group">
      {rows.map((row) => {
        if (row.kind === "session") {
          const { session } = row;
          return (
            <ChatRow
              key={`s-${session.id}`}
              status={sessionStatus(session.activity)}
              title={session.title}
              facts={[session.workspace, session.device || "Terminal", runLineText(localRunLine(locale, runLine(session)))]}
              when={relativeTime(locale, session.activityAt || session.lastSeenAt)}
              onOpen={() => onOpenSession(session)}
            />
          );
        }
        const { thread } = row;
        return (
          <ChatRow
            key={`t-${thread.id}`}
            status={threadStatus(thread)}
            title={
              <>
                {thread.title || text(locale, "Untitled chat", "Chat ohne Titel")}
                {isFork(thread.title || "") && <span className="m-tag">Fork</span>}
              </>
            }
            facts={[thread.projectName, threadPlaceText(locale, thread.executionTarget)]}
            when={relativeTime(locale, thread.lastActivityAt || thread.startedAt)}
            onOpen={() => onOpenThread(thread)}
          />
        );
      })}
    </ul>
  );
}

function liveState(locale: Locale, session: LiveSession): { status: ChatStatus; state?: string } {
  if (!session.fresh) return { status: "offline" };
  if (session.status === "busy") return { status: "running" };
  if (session.status === "idle") return { status: "ready", state: text(locale, "Idle", "Wartet") };
  return session.status ? { status: "ready", state: session.status } : { status: "unknown" };
}

export function LiveRows({ sessions, onOpen }: { sessions: LiveSession[]; onOpen: (session: LiveSession) => void }) {
  const locale = useLocale();
  if (!sessions.length) return null;
  return (
    <ul className="m-rows m-group">
      {sessions.map((session) => (
        <ChatRow
          key={`v-${session.deviceId}-${session.peer}`}
          {...liveState(locale, session)}
          title={session.name}
          facts={[runLineText(localRunLine(locale, runLine(session)), session.folderName, session.deviceName)]}
          note={session.last ? `${session.last.direction === "in" ? "" : text(locale, "You: ", "Du: ")}${session.last.text}` : ""}
          onOpen={() => onOpen(session)}
        />
      ))}
    </ul>
  );
}

export function LocalRows({ sessions, onOpen }: { sessions: LocalSession[]; onOpen: (session: LocalSession) => void }) {
  const locale = useLocale();
  if (!sessions.length) return null;
  return (
    <ul className="m-rows m-group">
      {sessions.map((session) => (
        <ChatRow
          key={`l-${session.id}`}
          status={session.online ? "ready" : "offline"}
          state={session.online ? text(locale, "Mac online", "Mac online") : text(locale, "Mac offline", "Mac offline")}
          title={session.title}
          facts={[session.folderName, session.deviceName, billingLabel(`local:${session.profile}`)]}
          when={relativeTime(locale, session.updatedAt)}
          onOpen={() => onOpen(session)}
        />
      ))}
    </ul>
  );
}
