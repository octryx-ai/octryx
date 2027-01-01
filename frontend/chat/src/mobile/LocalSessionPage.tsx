// A Claude Code session outside octryx on one of the person's Macs: its folder, its last
// answer, and a composer that takes it over. The message runs on that Mac in that session's profile and folder,
// resuming exactly this session; the chat continues in the person's private Workspace.

import { localDraftKey, useMacSessionDraft } from "./macSessionDraft";
import { takeOver } from "./mobileApi";
import { type MobileError } from "./mobileSession";
import { billingLabel, type LocalSession } from "./mobileDeviceChats";
import { shortTime } from "./mobileUsageModel";
import { Icon } from "./icons";
import { sendFailure } from "./sendFailure";
import { useWhileShown } from "./useWhileShown";

const REFUSALS: Record<string, string> = {
  device_offline: "Your Mac is offline. Open it and check the VPN.",
  device_paused: "Octryx is paused on your Mac.",
  device_job_busy: "This session is still working on your last message.",
  local_session_not_found: "This session is no longer on your Mac.",
  takeover_not_allowed_on_device:
    "Take over is off for this profile on your Mac.",
  device_runs_platform_disabled:
    "Runs on Macs are switched off on the platform right now.",
};

function blockedReason(session: LocalSession): string {
  if (!session.takeoverAllowed) return "Sending is off: take over is not allowed for this profile.";
  return session.online ? "" : "Sending is off: your Mac is offline. Open it and check the VPN.";
}

/** The session's unsent message and its sending, which takes the session over and opens the chat it became. */
function useTakeOverMessage(session: LocalSession, onStarted: (threadId: string) => void) {
  const { draft, setDraft, busy, setBusy, error, setError, inFlight } = useMacSessionDraft(localDraftKey(session.id));
  const openStarted = useWhileShown(onStarted);
  const submit = async () => {
    const message = draft.trim();
    if (!message || inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError("");
    try {
      const started = await takeOver(session.id, message);
      setDraft("");
      openStarted(started.thread_id);
    } catch (reason) {
      const code = (reason as MobileError).code ?? "";
      setError(REFUSALS[code] ?? sendFailure(reason, "The message was not sent."));
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  };
  return { draft, setDraft, busy, error, submit };
}

function SessionHeader({ session, onBack }: { session: LocalSession; onBack: () => void }) {
  const where = [
    session.deviceName,
    session.folderName,
    billingLabel(`local:${session.profile}`),
  ]
    .filter(Boolean)
    .join(" · ");
  return (
    <header className="m-top">
      <button
        type="button"
        className="m-icon-button"
        aria-label="Back"
        onClick={onBack}
      >
        <Icon name="back" />
      </button>
      <div className="m-top-text">
        <strong>{session.title}</strong>
        <span className="m-muted">{where}</span>
      </div>
    </header>
  );
}

function SessionFacts({ session }: { session: LocalSession }) {
  return (
    <>
      <section className="m-panel">
        <span className="m-eyebrow">
          {session.online ? "Your Mac is online" : "Your Mac is offline"}
        </span>
        <p className="m-muted">
          {session.folder} · last change{" "}
          {shortTime(session.updatedAt) || "recently"}
        </p>
      </section>
      {session.lastText ? (
        <section className="m-panel">
          <span className="m-eyebrow">Last answer</span>
          <p className="m-ai">{session.lastText}</p>
        </section>
      ) : null}
      {session.takeoverAllowed ? (
        <p className="m-muted">
          Take over: your message continues this session on your Mac, in this
          folder and with this profile. Every change asks you here first, and
          your Mac shows a notification. The open terminal does not show these
          turns; avoid writing there at the same time.
        </p>
      ) : (
        <p className="m-muted">
          Take over is off for this profile. To allow it, run on your Mac:{" "}
          <code>octryx-claude profiles connect … --allow-takeover</code>
        </p>
      )}
    </>
  );
}

function SessionComposer({ blocked, message }: { blocked: string; message: ReturnType<typeof useTakeOverMessage> }) {
  const { draft, setDraft, busy, submit } = message;
  return (
    <footer className="m-compose">
      {blocked && (
        <p id="m-local-blocked" className="m-state m-compose-note">
          {blocked}
        </p>
      )}
      <textarea
        aria-label="Message"
        aria-describedby={blocked ? "m-local-blocked" : undefined}
        placeholder="Continue this session…"
        value={draft}
        rows={1}
        readOnly={busy}
        onChange={(event) => setDraft(event.target.value)}
      />
      <button
        type="button"
        className="m-send"
        aria-label="Send"
        disabled={
          !draft.trim() || busy || blocked !== ""
        }
        onClick={() => void submit()}
      >
        <Icon name="send" size={20} />
      </button>
    </footer>
  );
}

export function LocalSessionPage({
  session,
  onBack,
  onStarted,
}: {
  session: LocalSession;
  onBack: () => void;
  onStarted: (threadId: string) => void;
}) {
  const message = useTakeOverMessage(session, onStarted);
  return (
    <div className="m-screen">
      <SessionHeader session={session} onBack={onBack} />
      <main className="m-body">
        <SessionFacts session={session} />
        {message.error && (
          <p className="m-error" role="alert">
            {message.error}
          </p>
        )}
      </main>
      <SessionComposer blocked={blockedReason(session)} message={message} />
    </div>
  );
}
