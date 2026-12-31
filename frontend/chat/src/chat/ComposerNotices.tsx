import type { ReactNode } from "react";
import { StatusLabel } from "../layout/StatusLabel";
import { useLocale } from "../i18n/index";
import { noticeCopy, planNoticeText, roleNoticeHint, roleNoticeText } from "./composer/composerNoticeCopy";
import type { RoleChatNotice } from "./roles/myRoleModel";

type ComposerNoticeProps = {
  tone?: "editing" | "resume" | "auto-agent" | "task" | "role-empty" | "plan";
  label: string;
  text: ReactNode;
  action?: ReactNode;
};

function ComposerNotice({ tone, label, text, action }: ComposerNoticeProps) {
  return (
    <div
      className={`composer-notice${tone ? ` composer-notice--${tone}` : ""}`}
    >
      <div className="composer-notice__body">
        <span className="composer-notice__label">{label}</span>
        <span className="composer-notice__text">{text}</span>
      </div>
      {action ? <div className="composer-notice__action">{action}</div> : null}
    </div>
  );
}

/** With role-based tools on and no role the chat still answers, without tools. */
function RoleNotice({ notice }: { notice: RoleChatNotice }) {
  const locale = useLocale();
  const copy = noticeCopy(locale);
  if (notice.kind === "empty") {
    return (
      <div className="composer-notice composer-notice--role-empty" role="status" data-testid="role-empty-notice">
        <div className="composer-notice__body">
          <span className="composer-notice__label">{copy.noTools(notice.workspace)}</span>
          <span className="composer-notice__text">{roleNoticeText(notice, locale)}</span>
          <span className="composer-notice__hint">{roleNoticeHint(notice, locale)} {copy.keepChatting}</span>
        </div>
      </div>
    );
  }
  return (
    <div className="composer-role-line" data-testid="role-trusted-notice">
      <StatusLabel label={copy.trustedBadge} tone="attention" />
      <span className="composer-role-line__text">
        {roleNoticeText(notice, locale)}
      </span>
    </div>
  );
}

function AgentNotice({ text, href }: { text: string; href: string }) {
  const copy = noticeCopy(useLocale());
  return (
    <ComposerNotice
      tone="auto-agent"
      label={copy.agentNotSelected}
      text={text}
      action={<a href={href}>{copy.openAgents}</a>}
    />
  );
}

function EditingNotice({ onCancel }: { onCancel: () => void }) {
  const copy = noticeCopy(useLocale());
  return (
    <ComposerNotice
      tone="editing"
      label={copy.editing}
      text={copy.editingText}
      action={
        <button
          type="button"
          className="composer-notice__close"
          onClick={onCancel}
        >
          {copy.cancel}
        </button>
      }
    />
  );
}

type TaskDraft = { taskName: string; taskUrl: string };

function TaskDraftNotice({ result, onDismiss }: { result: TaskDraft; onDismiss: () => void }) {
  const copy = noticeCopy(useLocale());
  return (
    <ComposerNotice
      tone="task"
      label={copy.draftCreated}
      text={
        <>
          <strong>{result.taskName}</strong> {copy.draftReady}
        </>
      }
      action={
        <>
          <a href={result.taskUrl} target="_blank" rel="noreferrer">
            {copy.open}
          </a>
          <button
            type="button"
            className="composer-notice__close"
            onClick={onDismiss}
          >
            {copy.dismiss}
          </button>
        </>
      }
    />
  );
}

export function ComposerNotices({
  editingMessage,
  onCancelEditMessage,
  resumeComposerCopy,
  generateTaskResult,
  setGenerateTaskResult,
  agentNotice,
  roleNotice,
  planNotice,
}: {
  editingMessage: { id: string; content: string } | null;
  onCancelEditMessage: () => void;
  resumeComposerCopy: string | null;
  generateTaskResult: TaskDraft | null;
  setGenerateTaskResult: (result: TaskDraft | null) => void;
  agentNotice?: { text: string; href: string } | null;
  roleNotice?: RoleChatNotice | null;
  planNotice?: string | null;
}) {
  const locale = useLocale();
  const copy = noticeCopy(locale);
  const hasNotice =
    Boolean(roleNotice) ||
    Boolean(planNotice) ||
    Boolean(agentNotice) ||
    Boolean(editingMessage) ||
    Boolean(resumeComposerCopy) ||
    Boolean(generateTaskResult);

  if (!hasNotice) {
    return null;
  }

  return (
    <div className="composer-notices">
      {roleNotice ? <RoleNotice notice={roleNotice} /> : null}
      {planNotice ? <ComposerNotice tone="plan" label={copy.writePlan} text={planNoticeText(planNotice, locale)} /> : null}
      {agentNotice ? <AgentNotice text={agentNotice.text} href={agentNotice.href} /> : null}
      {editingMessage ? <EditingNotice onCancel={onCancelEditMessage} /> : null}
      {resumeComposerCopy ? (
        <ComposerNotice
          tone="resume"
          label={copy.resume}
          text={resumeComposerCopy}
        />
      ) : null}
      {generateTaskResult ? (
        <TaskDraftNotice
          result={generateTaskResult}
          onDismiss={() => setGenerateTaskResult(null)}
        />
      ) : null}
    </div>
  );
}
