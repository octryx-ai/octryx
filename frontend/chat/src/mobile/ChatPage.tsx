// One chat that runs on a Mac: the earlier messages, the current turn as it streams (text and tool lines), the
// approvals as cards, Stop while it runs, and the composer at the bottom. The turn is followed by polling the
// device jobs (every second while it runs): a phone's WebSocket does not survive the background.

import { useEffect } from "react";
import { jobState, turnBlocks, turnView } from "../chat/devices/api";
import { MarkdownRenderer } from "../features/markdown/MarkdownRenderer";
import { text, useLocale } from "../i18n/index";
import { codeChanges, claudeArtifacts, macFiles, serverArtifacts } from "./mobileFilesArtifacts";
import { compactions, contextUsage } from "./mobileUsageModel";
import { routeSuggestion } from "./mobileTurnOptions";
import { serverAnswerPending } from "./mobileDeviceChats";
import { Artifacts } from "./Artifacts";
import { ChatDock } from "./ChatDock";
import { MacFiles } from "./MacFiles";
import { WriteApprovalCard } from "./WriteApprovalCard";
import { WritePlanApprovalCard } from "./WritePlanApprovalCard";
import { WorkflowProposalCard } from "./WorkflowProposalCard";
import { copy, theme } from "./mobileChatBrowser";
import { ChatPageHeader } from "./ChatPageHeader";
import { HandIntoPool } from "./HandIntoPool";
import { JobApprovals } from "./JobApprovals";
import { JobCodeChanges } from "./JobCodeChanges";
import { jobStateText } from "./knownChatText";
import { KnownText } from "./KnownText";
import { useChatPageState } from "./useChatPageState";
import { useChatPolling } from "./useChatPolling";
import { chatPageSubmit } from "./chatPageSubmit";

type Props = {
  sessionId: string;
  title: string;
  projectId: string;
  // The Workspace's name; left out when the phone does not know it.
  workspace?: string;
  onBack: () => void;
  // A chat on the Server (no Mac): its model and thinking, answers polled from the messages.
  onServer?: boolean;
  // A taken-over Claude Code session; its messages go to the take-over endpoint, not the chat's send.
  localSessionId?: string;
  // Phase B: a fork of that session continues in its own thread (the take-over goes there, not to the original).
  forkThreadId?: string;
  // A workflow run this chat started (start card, "Open the run").
  onOpenRun?: (runId: string, title: string) => void;
};
type ChatPageState = ReturnType<typeof useChatPageState>;
type TurnFacts = ReturnType<typeof chatTurnFacts>;

function ChatMessages({ messages }: Pick<ChatPageState, "messages">) {
  const locale = useLocale();
  const rows = messages.map((message) =>
    message.role === "user" ? (
      <div key={message.id} className="m-user">
        {message.content}
      </div>
    ) : (
      <div key={message.id}>
        <div className="m-ai m-ai-md">
          <MarkdownRenderer content={message.content} theme={theme()} images="same-origin" />
        </div>
        <button
          type="button"
          className="m-copy"
          onClick={() => copy(message.content)}
        >
          {text(locale, "Copy", "Kopieren")}
        </button>
      </div>
    ),
  );
  return <>{rows}</>;
}

function ChatCards({ page, sessionId, projectId, onOpenRun }: {
  page: ChatPageState;
  sessionId: string;
  projectId: string;
  onOpenRun?: (runId: string, title: string) => void;
}) {
  const { plans, plansDecidedHere, refresh, proposal, showProposal, writes } = page;
  return (
    <>
      {plans.map((plan) => (
        <WritePlanApprovalCard
          key={plan.id}
          plan={plan}
          onDecided={(id) => {
            plansDecidedHere.current.add(id);
            void refresh();
          }}
        />
      ))}
      {proposal && (
        <WorkflowProposalCard
          card={proposal}
          sessionId={sessionId}
          projectId={projectId}
          onAnswered={(raw) => {
            showProposal(raw);
            void refresh();
          }}
          onOpenRun={onOpenRun}
        />
      )}
      {writes.map((write) => (
        <WriteApprovalCard key={write.id} write={write} onDecided={() => void refresh()} />
      ))}
    </>
  );
}

// What the page shows of the jobs and messages: the current job and its turn, code changes, files and pages.
function chatTurnFacts(
  jobs: ChatPageState["jobs"],
  rawMessages: ChatPageState["rawMessages"],
  messages: ChatPageState["messages"],
  onServer: boolean,
) {
  const job = jobs.length ? jobs[jobs.length - 1] : null;
  const changes = codeChanges(jobs.flatMap((item) => item.events));
  const files = macFiles(jobs);
  const claudePages = claudeArtifacts(jobs);
  const serverPages = serverArtifacts(rawMessages);
  const context = onServer ? null : contextUsage(jobs);
  const route = onServer ? null : routeSuggestion(jobs);
  const compacted = onServer ? { count: 0, freed: 0 } : compactions(jobs);
  const view = job ? turnView(job) : null;
  const state = job && view ? jobState(job, view.finished) : null;
  const live = !!state?.live;
  const waitingOnServer = onServer && serverAnswerPending(messages);
  return { job, changes, files, claudePages, serverPages, context, route, compacted, view, state, live, waitingOnServer };
}

function renderLiveTurn(view: NonNullable<ReturnType<typeof turnView>>) {
  return turnBlocks(view.items).map((block) =>
    block.kind === "text" ? (
      <div key={block.key} className="m-ai">
        {block.text}
      </div>
    ) : (
      <div key={block.key} className="m-tools">
        {block.tools.map((tool) => tool.tool).join(" · ")}
      </div>
    ),
  );
}

/** Below the conversation: how the turn stands, what went wrong, and what it made. */
function ChatOutcome({ facts, error, onServer, sessionId }: {
  facts: TurnFacts;
  error: string;
  onServer: boolean;
  sessionId: string;
}) {
  const locale = useLocale();
  const { job, state, changes, claudePages, serverPages, files, waitingOnServer } = facts;
  return (
    <>
      {job && state && (
        <p className={`m-state m-state-${state.tone}`}>{jobStateText(locale, state.label, job)}</p>
      )}
      {error && (
        <p className="m-error" role="alert">
          <KnownText value={error} />
        </p>
      )}
      {changes.length > 0 && <JobCodeChanges changes={changes} />}
      <Artifacts claude={claudePages} server={serverPages} />
      <MacFiles files={files} />
      {waitingOnServer && (
        <p className="m-state m-state-running">{text(locale, "Working on the Server…", "Arbeitet auf dem Server…")}</p>
      )}
      {onServer && !waitingOnServer && <HandIntoPool sessionId={sessionId} />}
    </>
  );
}

export function ChatPage({
  sessionId, title, projectId, workspace, onBack, onServer = false, localSessionId, forkThreadId, onOpenRun,
}: Props) {
  const page = useChatPageState(sessionId, onServer);
  const { messages, rawMessages, jobs, draft, serverOptions, error, setError } = page;
  const { bottom, turnOptions, spendModelPick, refresh } = page;

  const facts = chatTurnFacts(jobs, rawMessages, messages, onServer);
  const { job, context, route, compacted, view, live, waitingOnServer } = facts;

  const loadError = useChatPolling(refresh, live, waitingOnServer);

  useEffect(() => {
    // A block body: newer browsers return a promise from scrollIntoView, and an effect may only return a cleanup.
    bottom.current?.scrollIntoView({ block: "end" });
  }, [messages.length, view?.items.length, bottom]);

  const submit = chatPageSubmit({
    draft, job, onServer, setError, localSessionId, forkThreadId, refresh, sessionId,
    projectId, serverOptions, turnOptions, onModelSent: spendModelPick,
  });

  const pending = job?.approvals.filter((approval) => approval.status === "pending") ?? [];

  return (
    <div className="m-screen">
      <ChatPageHeader title={title} workspace={workspace} forkThreadId={forkThreadId} job={job} context={context}
        compacted={compacted} route={route} messages={messages} onBack={onBack} />
      <main className="m-body m-chat">
        <ChatMessages messages={messages} />
        {view && live && renderLiveTurn(view)}
        <ChatCards page={page} sessionId={sessionId} projectId={projectId} onOpenRun={onOpenRun} />
        {job && <JobApprovals job={job} pending={pending} refresh={refresh} />}
        <ChatOutcome facts={facts} error={error || loadError}onServer={onServer} sessionId={sessionId} />
        <div ref={bottom} />
      </main>
      <ChatDock page={page} job={job} live={live} onServer={onServer} projectId={projectId} submit={submit} />
    </div>
  );
}
