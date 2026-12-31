// The primary section's header, fed from the workspace state, and the bar that renames the open thread.
import type { ComponentProps, FormEvent } from "react";

import { text, useLocale } from "../i18n/index";
import { WorkspaceHeader } from "./WorkspaceHeader";

type HeaderProps = ComponentProps<typeof WorkspaceHeader>;

// Header values that are read from the chat state or bound to a workspace setter below.
type DerivedHeaderProp =
  | "currentUserId" | "messages" | "thinkingLabel" | "selectedSessionIsArchived" | "onContinue" | "stats"
  | "codeIntelligence" | "pullRequests" | "traceEventCount" | "onOpenTrace" | "onOpenSidebar" | "workspaceOpen"
  | "onToggleWorkspace";

type HeaderChatState = {
  currentUser?: { id?: string } | null;
  selectedMessages?: HeaderProps["messages"];
  selectedThinkingLevel?: string;
  selectedSessionIsArchived?: boolean;
  selectedThreadStats?: HeaderProps["stats"];
  selectedSessionPullRequests?: HeaderProps["pullRequests"];
  traceEventCount?: number;
};

type WorkspacePrimaryHeaderProps = Omit<HeaderProps, DerivedHeaderProp> & {
  chatState: HeaderChatState | null;
  selectedThinkingLevel: string;
  selectedThreadCodeIntelligence: HeaderProps["codeIntelligence"];
  workspacePanelOpen: boolean;
  setWorkspacePanelOpen: (update: (current: boolean) => boolean) => void;
  setTraceOpen: (open: boolean) => void;
  setSidebarOpen: (open: boolean) => void;
  handleContinue: () => unknown;
};

export function WorkspacePrimaryHeader(props: WorkspacePrimaryHeaderProps) {
  const { chatState, selectedSession } = props;
  return (
    <WorkspaceHeader
      currentUserId={chatState?.currentUser?.id}
      selectedSession={selectedSession}
      messages={chatState?.selectedMessages ?? []}
      selectedSessionProjectLabel={props.selectedSessionProjectLabel}
      selectedSessionRuntimePillLabel={props.selectedSessionRuntimePillLabel}
      runtimePillLabel={props.runtimePillLabel}
      activeWorkflowChipLabel={props.activeWorkflowChipLabel}
      threadStatusLabel={props.threadStatusLabel}
      statusLabel={props.statusLabel}
      modeLabel={props.modeLabel}
      thinkingLabel={
        selectedSession
          ? chatState?.selectedThinkingLevel || "light"
          : props.selectedThinkingLevel
      }
      agentName={props.agentName}
      sending={props.sending}
      selectedSessionIsRunning={props.selectedSessionIsRunning}
      selectedSessionIsArchived={chatState?.selectedSessionIsArchived}
      taskErrorSummary={props.taskErrorSummary}
      taskErrorOpen={props.taskErrorOpen}
      setTaskErrorOpen={props.setTaskErrorOpen}
      onContinue={() => void props.handleContinue()}
      chatTheme={props.chatTheme}
      setChatTheme={props.setChatTheme}
      statsOpen={props.statsOpen}
      setStatsOpen={props.setStatsOpen}
      stats={chatState?.selectedThreadStats ?? null}
      codeIntelligence={props.selectedThreadCodeIntelligence}
      pullRequests={chatState?.selectedSessionPullRequests ?? []}
      traceEventCount={chatState?.traceEventCount ?? 0}
      onOpenTrace={() => props.setTraceOpen(true)}
      onOpenSidebar={() => props.setSidebarOpen(true)}
      workspaceOpen={props.workspacePanelOpen}
      onToggleWorkspace={() => props.setWorkspacePanelOpen((current) => !current)}
    />
  );
}

export function WorkspaceRenameBar({ renameValue, setRenameValue, handleRename }: {
  renameValue: string;
  setRenameValue: (value: string) => void;
  handleRename: (event: FormEvent<HTMLFormElement>) => unknown;
}) {
  const locale = useLocale();
  return (
    <form
      className="rename-bar"
      onSubmit={(event) => void handleRename(event)}
    >
      <input
        value={renameValue}
        maxLength={120}
        onChange={(event) => setRenameValue(event.target.value)}
        placeholder={text(locale, "Rename thread", "Chat umbenennen")}
      />
      <button type="submit" className="solid-button">
        {text(locale, "Save", "Speichern")}
      </button>
    </form>
  );
}
