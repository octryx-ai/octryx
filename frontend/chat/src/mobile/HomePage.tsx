// Home: what needs the person first, then the conversation to go on with, the state of their work at a glance (tiles
// that open the tabs), the tasks assigned to them and the other recent chats. Everything follows the Workspace choice.

import { useState, type ReactNode } from "react";
import type { AttentionItem } from "../features/companion/companionTypes";
import { text, useLocale } from "../i18n/index";
import { PersonalFocus } from "../features/personal/PersonalFocus";
import { api } from "./mobileSession";
import { ChatRows } from "./ChatList";
import { resumableThread } from "./chatStatus";
import { HomeNeeds } from "./HomeNeeds";
import { Icon } from "./icons";
import { KnownText } from "./KnownText";
import { usageLineText } from "./mobileChatText";
import type { Priority, PriorityView } from "../features/personal/focusModel";
import type { Case } from "./mobileTasksModel";
import type { DeviceThread } from "./mobileDeviceChats";
import type { TerminalSession } from "./mobileTerminalSessions";
import type { Usage } from "./mobileUsageModel";
import type { PhoneApproval } from "./phoneApprovals";
import { TabHeader } from "./PageHeader";
import { requestRefresh, useRefreshEvent } from "./pullToRefresh";
import { ResumeChatCard } from "./ResumeChatCard";
import { TaskRow } from "./TaskRow";

export type HomeTile = { key: string; label: string; value: number | string; hint: string; tone?: "attention"; onOpen: () => void };

type Props = {
  workspace?: string;
  switcher: ReactNode;
  needs: AttentionItem[];
  // Approvals this person may decide; the needs above do not repeat them.
  approvals: PhoneApproval[];
  tiles: HomeTile[];
  threads: DeviceThread[];
  sessions: TerminalSession[];
  cases: Case[];
  workspaces: Record<string, string>;
  usage: Usage | null;
  loading: boolean;
  error: string;
  onBrowsePriorities: (view: PriorityView) => void;
  onPriority?: (row: Priority) => void;
  onOpenItem: (item: AttentionItem) => void;
  onTakeOver: (item: AttentionItem) => Promise<void>;
  onOpenApproval: (approval: PhoneApproval) => void;
  onOpenCase: (item: Case) => void;
  onOpenThread: (thread: DeviceThread) => void;
  onOpenSession: (session: TerminalSession) => void;
  onAllChats: () => void;
  onNewChat: () => void;
};

const RECENT_CHATS = 4;
const YOUR_TASKS = 3;

export function HomePage(props: Props) {
  const [shown, reportVisible] = useState("");
  const [revision, refresh] = useState(0);
  useRefreshEvent(() => refresh((value) => value + 1));
  const { switcher, needs, approvals, tiles, threads, sessions, cases, workspaces, usage, loading, error } = props;
  const locale = useLocale();
  const usageLine = usage ? usageLineText(locale, usage) : "";
  const remaining = cases.filter((row) => !shown.split(",").includes("task:" + row.id));
  const resume = resumableThread(threads);
  const others = resume ? threads.filter((thread) => thread !== resume) : threads;
  const hasOthers = others.length + sessions.length > 0;
  const allChats = (
    <button type="button" className="m-text-button" onClick={props.onAllChats}>
      {text(locale, "All chats", "Alle Chats")}
    </button>
  );
  return (
    <>
      <TabHeader
        title={text(locale, "Home", "Start")}
        switcher={switcher}
        subtitle={usageLine ? <span className={usage?.warn ? "m-warn" : undefined}>{usageLine}</span> : undefined}
        actions={<HomeActions loading={loading} onNewChat={props.onNewChat} />}
      />
      <main className="m-body">
        {error && (
          <p className="m-banner m-banner-problem" role="alert">
            <KnownText value={error} />
          </p>
        )}
        {needs.length + approvals.length > 0 && (
          <HomeNeeds needs={needs} approvals={approvals} workspaces={workspaces} onOpenItem={props.onOpenItem}
            onTakeOver={props.onTakeOver} onOpenApproval={props.onOpenApproval} />
        )}
        {props.onPriority && props.workspace && workspaces[props.workspace] && (
          <PersonalFocus key={props.workspace} request={api} workspace={props.workspace}
            native={{ revision, reportVisible, browse: props.onBrowsePriorities, open: props.onPriority, decisions: [
              ...needs.map((item) => item.runId ? "run:" + item.runId
                : item.kind === "question" ? "question:" + item.id : item.key),
              ...approvals.map((item) => "approval:" + item.id),
            ], tasks: cases.slice(0, YOUR_TASKS).map((row) => "task:" + row.id) }} />
        )}
        {resume && (
          <ResumeChatCard thread={resume} workspace={workspaces[resume.projectId] ?? ""} onOpen={props.onOpenThread}
            action={hasOthers ? undefined : allChats} />
        )}
        {tiles.length > 0 && <TilesSection tiles={tiles} />}
        {remaining.length > 0 && <TasksSection cases={remaining} workspaces={workspaces} onOpenCase={props.onOpenCase} />}
        {(hasOthers || !resume) && <RecentSection {...props} threads={others} allChats={hasOthers ? allChats : null} />}
      </main>
    </>
  );
}

function RecentSection({ threads, sessions, loading, allChats, onOpenThread, onOpenSession, onNewChat }:
  Pick<Props, "threads" | "sessions" | "loading" | "onOpenThread" | "onOpenSession" | "onNewChat"> & { allChats: ReactNode }) {
  const locale = useLocale();
  const empty = threads.length + sessions.length === 0;
  return (
    <section aria-labelledby="m-recent">
      <div className="m-section-row">
        <h2 id="m-recent" className="m-section">{text(locale, "Recent chats", "Letzte Chats")}</h2>
        {allChats}
      </div>
      {loading && empty && <p className="m-empty">{text(locale, "Loading…", "Wird geladen…")}</p>}
      {!loading && empty && (
        <div className="m-empty">
          <p>{text(locale, "No chats here yet.", "Hier gibt es noch keine Chats.")}</p>
          <button type="button" className="m-secondary" onClick={onNewChat}>
            {text(locale, "Start a chat", "Chat starten")}
          </button>
        </div>
      )}
      <ChatRows threads={threads} sessions={sessions} limit={RECENT_CHATS} onOpenThread={onOpenThread} onOpenSession={onOpenSession} />
    </section>
  );
}

function HomeActions({ loading, onNewChat }: Pick<Props, "loading" | "onNewChat">) {
  const locale = useLocale();
  return (
    <>
      <button
        type="button"
        className={`m-icon-button${loading ? " m-spin" : ""}`}
        aria-label={text(locale, "Refresh", "Aktualisieren")}
        onClick={() => void requestRefresh()}
      >
        <Icon name="refresh" size={22} />
      </button>
      <button type="button" className="m-pill-button" onClick={onNewChat}>
        <Icon name="plus" size={18} />
        {text(locale, "New chat", "Neuer Chat")}
      </button>
    </>
  );
}

function TilesSection({ tiles }: Pick<Props, "tiles">) {
  const locale = useLocale();
  return (
    <section aria-label={text(locale, "Overview", "Überblick")}>
      <ul className="m-tiles">
        {tiles.map((tile) => (
          <li key={tile.key}>
            <button type="button" className="m-tile" onClick={tile.onOpen}>
              <span className="m-tile-label">{tile.label}</span>
              <span className={`m-tile-value${tile.tone ? ` m-tile-${tile.tone}` : ""}`}>{tile.value}</span>
              <span className="m-tile-hint">{tile.hint}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function TasksSection({ cases, workspaces, onOpenCase }: Pick<Props, "cases" | "workspaces" | "onOpenCase">) {
  const locale = useLocale();
  return (
    <section aria-labelledby="m-yours">
      <h2 id="m-yours" className="m-section">
        {text(locale, "Assigned to you", "Dir zugewiesen")} <span className="m-count">{cases.length}</span>
      </h2>
      <ul className="m-rows m-group">
        {cases.slice(0, YOUR_TASKS).map((item) => (
          <TaskRow key={item.id} item={item} workspace={workspaces[item.projectId] ?? ""} onOpen={onOpenCase} />
        ))}
      </ul>
    </section>
  );
}
