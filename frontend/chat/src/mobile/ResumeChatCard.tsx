// Home's way back into the conversation the person was last in: its title, status, Workspace and where it runs.

import type { ReactNode } from "react";
import { text, useLocale } from "../i18n/index";
import { threadStatus } from "./chatStatus";
import { ChatStatusMark, ChatStatusText } from "./ChatStatusMark";
import { Icon } from "./icons";
import { relativeTime, threadPlaceText } from "./mobileChatText";
import type { DeviceThread } from "./mobileDeviceChats";

export function ResumeChatCard({ thread, workspace, action, onOpen }: {
  thread: DeviceThread;
  workspace: string;
  action?: ReactNode;
  onOpen: (thread: DeviceThread) => void;
}) {
  const locale = useLocale();
  const status = threadStatus(thread);
  const facts = [
    workspace || thread.projectName,
    threadPlaceText(locale, thread.executionTarget),
    relativeTime(locale, thread.lastActivityAt || thread.startedAt),
  ].filter(Boolean);
  return (
    <section aria-labelledby="m-resume">
      <div className="m-section-row">
        <h2 id="m-resume" className="m-section">{text(locale, "Continue", "Weitermachen")}</h2>
        {action}
      </div>
      <button type="button" className="m-resume" data-testid="m-resume-chat" onClick={() => onOpen(thread)}>
        <ChatStatusMark status={status} />
        <span className="m-resume-text">
          <b>{thread.title || text(locale, "Untitled chat", "Chat ohne Titel")}</b>
          <ChatStatusText status={status} />
          <span>{facts.join(" · ")}</span>
        </span>
        <Icon name="chevronRight" size={20} className="m-row-chevron" />
      </button>
    </section>
  );
}
