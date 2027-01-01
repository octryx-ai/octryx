// The head of a mobile chat: back, title, its Workspace, the job's run line and context use, and copy of the whole chat.

import type { DeviceJob } from "../chat/devices/api";
import { text, useLocale } from "../i18n/index";
import { compactions, contextUsage } from "./mobileUsageModel";
import { folderName } from "./mobileDeviceChats";
import { routeLabel, routeSuggestion } from "./mobileTurnOptions";
import { runLine } from "./engineSeatModel";
import { contextText, localRunLine } from "./mobileChatText";
import { RunLineSubline } from "./RunLine";
import { Icon } from "./icons";
import { copy } from "./mobileChatBrowser";
import type { Message } from "./chatPageMessages";

type Props = {
  title: string;
  workspace?: string;
  forkThreadId?: string;
  job: DeviceJob | null;
  context: ReturnType<typeof contextUsage> | null;
  compacted: ReturnType<typeof compactions>;
  route: ReturnType<typeof routeSuggestion> | null;
  messages: Message[];
  onBack: () => void;
};

const conversation = (messages: Message[]) =>
  messages.map((message) => `${message.role === "user" ? "You" : "Claude"}: ${message.content}`).join("\n\n");

function contextTone(percent: number | null): string {
  if ((percent ?? 0) >= 90) return " m-context-full";
  return (percent ?? 0) >= 70 ? " m-context-high" : "";
}

function ChatFacts({ title, workspace, forkThreadId, job, context, compacted, route }: Omit<Props, "messages" | "onBack">) {
  const locale = useLocale();
  return (
    <div className="m-top-text">
      <strong>
        {title || "Chat"}
        {forkThreadId && <span className="m-tag">Fork</span>}
      </strong>
      {workspace && <span className="m-chat-workspace" data-testid="m-chat-workspace">{text(locale, "Workspace", "Arbeitsbereich")}: {workspace}</span>}
      {job && (
        // Engine, route and model of the job (reported model, else the one the chat asked for), then the Mac.
        <RunLineSubline
          line={localRunLine(locale, runLine({ engine: job.engine, profile: job.profile, model: job.model || job.requestedModel }))}
          more={[job.deviceName, folderName(job.folder)]}
        />
      )}
      {context && <span className={`m-context${contextTone(context.percent)}`}>{contextText(locale, context, compacted)}</span>}
      {route && <span className="m-context">{routeLabel(route)}</span>}
    </div>
  );
}

export function ChatPageHeader({ messages, onBack, ...facts }: Props) {
  const locale = useLocale();
  return (
    <header className="m-top">
      <button type="button" className="m-icon-button" aria-label={text(locale, "Back", "Zurück")} onClick={onBack}>
        <Icon name="back" />
      </button>
      <ChatFacts {...facts} />
      {messages.length > 0 && (
        <button
          type="button"
          className="m-icon-button"
          aria-label={text(locale, "Copy the whole chat", "Ganzen Chat kopieren")}
          onClick={() => copy(conversation(messages))}
        >
          <Icon name="copy" size={20} />
        </button>
      )}
    </header>
  );
}
