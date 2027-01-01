import type { ReactNode } from "react";

import { ActionMenu } from "../features/workflowSurfaces/ActionMenu";
import { text, useLocale } from "../i18n/index";
import { PencilIcon } from "./ChatShellIcons";
import { CopyIcon, RetryIcon, ReuseIcon } from "./messageBubbleIcons";
import type { MessageMenuItem } from "./messageMoreMenu";

type MessageButtonSize = {
  compact?: boolean;
  iconOnly?: boolean;
};

type MessageActionButtonProps = MessageButtonSize & {
  className?: string;
  title: string;
  disabled?: boolean;
  onClick: () => void;
  icon: ReactNode;
  label: string;
};

function MessageActionButton({
  className,
  title,
  disabled,
  onClick,
  icon,
  label,
  compact = false,
  iconOnly = false,
}: MessageActionButtonProps) {
  return (
    <button
      type="button"
      className={`message-action-button${compact ? " message-action-button--compact" : ""}${iconOnly ? " message-action-button--icon-only" : ""}${className ? ` ${className}` : ""}`}
      title={title}
      aria-label={title}
      disabled={disabled}
      onClick={onClick}
    >
      {icon}
      <span>{label}</span>
    </button>
  );
}

type UserMessageActionsProps = MessageButtonSize & {
  actionsDisabled: boolean;
  startEditMessage: () => void;
  reused: boolean;
  reuseMessage: () => void;
};

function UserMessageActions({
  compact,
  iconOnly,
  actionsDisabled,
  startEditMessage,
  reused,
  reuseMessage,
}: UserMessageActionsProps) {
  const locale = useLocale();
  return (
    <>
      <MessageActionButton
        title={text(locale, "Edit this message and rerun from here", "Nachricht bearbeiten und ab hier neu ausführen")}
        disabled={actionsDisabled}
        onClick={startEditMessage}
        icon={<PencilIcon />}
        label={text(locale, "Edit", "Bearbeiten")}
        compact={compact}
        iconOnly={iconOnly}
      />
      <MessageActionButton
        title={text(locale, "Reuse this message as draft", "Nachricht als Entwurf wiederverwenden")}
        onClick={reuseMessage}
        icon={<ReuseIcon />}
        label={reused ? text(locale, "Draft ready", "Entwurf bereit") : text(locale, "Draft", "Entwurf")}
        compact={compact}
        iconOnly={iconOnly}
      />
    </>
  );
}

type AssistantMessageActionsProps = MessageButtonSize & {
  actionsDisabled: boolean;
  retryPrompt?: string | null;
  retrying: boolean;
  triggerRetryFromHere: () => Promise<void>;
  /** An assistant message shows Copy and Retry; everything else sits in its "⋯" menu (messageMoreMenu). */
  menuItems?: MessageMenuItem[];
};

function AssistantMessageActions({
  compact,
  iconOnly,
  actionsDisabled,
  retryPrompt,
  retrying,
  triggerRetryFromHere,
  menuItems = [],
}: AssistantMessageActionsProps) {
  const locale = useLocale();
  return (
    <>
      {retryPrompt ? (
        <MessageActionButton
          title={text(locale, "Rerun the thread from this assistant turn", "Unterhaltung ab dieser Antwort neu ausführen")}
          disabled={actionsDisabled || retrying}
          onClick={() => void triggerRetryFromHere()}
          icon={<RetryIcon />}
          label={retrying ? text(locale, "Retrying...", "Wird wiederholt…") : text(locale, "Retry", "Wiederholen")}
          compact={compact}
          iconOnly={iconOnly}
        />
      ) : null}
      {menuItems.length ? (
        <ActionMenu row={{ objectName: text(locale, "this answer", "diese Antwort") }} items={menuItems} />
      ) : null}
    </>
  );
}

type MessageBubbleActionsProps = UserMessageActionsProps &
  AssistantMessageActionsProps & {
    isUser: boolean;
    isThinking: boolean;
    displayContent: string;
    copied: boolean;
    copyMessage: () => Promise<void>;
  };

export function MessageBubbleActions({
  isUser,
  isThinking,
  displayContent,
  copied,
  copyMessage,
  compact = false,
  iconOnly = false,
  actionsDisabled,
  startEditMessage,
  reused,
  reuseMessage,
  retryPrompt,
  retrying,
  triggerRetryFromHere,
  menuItems,
}: MessageBubbleActionsProps) {
  const locale = useLocale();
  if (isThinking || !displayContent) {
    return null;
  }

  return (
    <div
      className={`message-row__actions${compact ? " message-row__actions--compact" : ""}`}
    >
      <MessageActionButton
        title={text(locale, "Copy message", "Nachricht kopieren")}
        onClick={() => void copyMessage()}
        icon={<CopyIcon />}
        label={copied ? text(locale, "Copied", "Kopiert") : text(locale, "Copy", "Kopieren")}
        compact={compact}
        iconOnly={iconOnly}
      />
      {isUser ? (
        <UserMessageActions
          compact={compact}
          iconOnly={iconOnly}
          actionsDisabled={actionsDisabled}
          startEditMessage={startEditMessage}
          reused={reused}
          reuseMessage={reuseMessage}
        />
      ) : (
        <AssistantMessageActions
          compact={compact}
          iconOnly={iconOnly}
          actionsDisabled={actionsDisabled}
          retryPrompt={retryPrompt}
          retrying={retrying}
          triggerRetryFromHere={triggerRetryFromHere}
          menuItems={menuItems}
        />
      )}
    </div>
  );
}
