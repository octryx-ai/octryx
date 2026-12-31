// The bottom of a phone chat: the message field with Send (or Stop while the turn runs), and above it the next
// message's options, folded into one line.

import { jobTargetPlace } from "../features/devices/executionTarget";
import { text, useLocale } from "../i18n/index";
import { Icon } from "./icons";
import { stopJob } from "./mobileApi";
import { ServerOptionsBar } from "./ServerOptionsBar";
import { TurnOptionsBar } from "./TurnOptionsBar";
import type { useChatPageState } from "./useChatPageState";

type ChatPageState = ReturnType<typeof useChatPageState>;
type Props = {
  page: ChatPageState;
  job: ChatPageState["jobs"][number] | null;
  live: boolean;
  onServer: boolean;
  projectId: string;
  submit: () => Promise<void>;
};

function ChatCompose({ page, job, live, onServer, submit }: Omit<Props, "projectId">) {
  const locale = useLocale();
  const { draft, setDraft, busy, refresh } = page;
  return (
    <footer className="m-compose">
      <textarea
        id="m-reply"
        aria-label={text(locale, "Reply", "Antwort")}
        placeholder={
          job || onServer
            ? text(locale, "Reply…", "Antworten…")
            : text(locale, "This chat has no Mac job", "Dieser Chat hat keinen Mac-Auftrag")
        }
        rows={1}
        value={draft}
        disabled={!job && !onServer}
        onChange={(event) => setDraft(event.target.value)}
      />
      {live && job ? (
        <button
          type="button"
          className="m-stop"
          aria-label={text(locale, "Stop", "Stoppen")}
          onClick={() => void stopJob(job.id).then(refresh)}
        >
          <i />
        </button>
      ) : (
        <button
          type="button"
          className="m-send"
          aria-label={text(locale, "Send", "Senden")}
          disabled={!draft.trim() || busy || (!job && !onServer)}
          onClick={() => void submit()}
        >
          <Icon name="send" size={20} />
        </button>
      )}
    </footer>
  );
}

export function ChatDock({ projectId, ...compose }: Props) {
  const { page, job, onServer } = compose;
  const { serverOptions, setServerOptions, turnOptions, setTurnOptions } = page;
  return (
    <div className="m-dock">
      {onServer && (
        <ServerOptionsBar
          projectId={projectId}
          options={serverOptions}
          onChange={(patch) => setServerOptions((current) => ({ ...current, ...patch }))}
        />
      )}
      {job && !job.profile.startsWith("local:") && (
        <TurnOptionsBar
          options={turnOptions}
          onChange={setTurnOptions}
          projectId={projectId}
          profile={job.profile === "seat" ? "seat" : "governed"}
          deviceId={jobTargetPlace(job).deviceId}
        />
      )}
      <ChatCompose {...compose} />
    </div>
  );
}
