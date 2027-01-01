// A new chat on one of the person's Macs (Workspace, Mac, folder from the Mac's own allowlist) or on the Server, then
// the first message. Billing, model, effort, permissions and thinking are folded into one line that says what is chosen.
// Closing keeps the message (newChatDraft).

import type { ProjectOption } from "../chatOptionTypes";
import { text, useLocale } from "../i18n/index";
import { KnownText } from "./KnownText";
import { SERVER_TARGET } from "./mobileTurnOptions";
import { DeviceField, FolderField, MacTurnOptions, NewChatHeader, RetryButton, ServerFields } from "./NewChatSheetFields";
import { newChatBlocked, newChatWorkspaceMissing, startNewChat } from "./newChatStart";
import { useNewChatSheetState, useNewChatTargets, type LoadState } from "./useNewChatSheet";
import { useSheetFocus } from "./useSheetFocus";
import { useWhileShown } from "./useWhileShown";

type Props = {
  projects: ProjectOption[];
  // The Workspace the chat starts in (the phone's Workspace choice, else the default); the person may change it.
  initialProjectId: string;
  // Whether `projects` is known yet: an empty list while loading is not "no Workspace".
  workspacesState: LoadState;
  onClose: () => void;
  onStarted: (
    sessionId: string,
    projectId: string,
    title: string,
    onServer: boolean,
  ) => void;
};

export function NewChatSheet({ projects, initialProjectId, workspacesState, onClose, onStarted }: Props) {
  const locale = useLocale();
  const panel = useSheetFocus(onClose, "document");
  const openStarted = useWhileShown(onStarted);
  const state = useNewChatSheetState(initialProjectId, projects);
  const { projectId, setProjectId, deviceId, prompt, setPrompt, busy, error, devicesState } = state;
  const onServer = deviceId === SERVER_TARGET;
  const targets = useNewChatTargets(state);
  const { device, options } = targets;
  const blocked = newChatWorkspaceMissing(projectId, workspacesState, locale)
    || newChatBlocked(onServer, projectId, devicesState, targets, locale);
  // The Server's models belong to a Workspace; the message and the other options stay.
  const changeWorkspace = (id: string) => {
    setProjectId(id);
    state.setServerOptions((current) => ({ ...current, runtimeTargetId: "" }));
  };
  const start = () => startNewChat(state, { onServer, device, blocked }, openStarted);
  const place = onServer ? text(locale, "the Server", "dem Server") : device?.name ?? text(locale, "your Mac", "deinem Mac");

  return (
    <div ref={panel} className="m-sheet" role="dialog" aria-modal="true" aria-label={text(locale, "New chat", "Neuer Chat")} tabIndex={-1}>
      <NewChatHeader onClose={onClose} />
      <main className="m-body m-form">
        <label htmlFor="m-workspace">{text(locale, "Workspace", "Arbeitsbereich")}</label>
        <select id="m-workspace" value={projectId} onChange={(event) => changeWorkspace(event.target.value)}>
          {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
        </select>
        <DeviceField state={state} onRetry={targets.retryDevices} />
        {onServer ? <ServerFields state={state} /> : (
          <>
            <FolderField state={state} device={device} />
            <MacTurnOptions state={state} device={device} options={options} />
          </>
        )}
        <label htmlFor="m-prompt">{text(locale, "Message", "Nachricht")}</label>
        <textarea id="m-prompt" rows={4} value={prompt} onChange={(event) => setPrompt(event.target.value)} />
        {blocked && <p className="m-warn">{blocked}</p>}
        {device && targets.policyState === "failed" && <RetryButton onRetry={targets.retryPolicy} />}
        {error && <p className="m-error" role="alert"><KnownText value={error} /></p>}
      </main>
      <footer className="m-compose">
        <button
          type="button"
          className="m-primary m-full"
          disabled={!prompt.trim() || busy || !!blocked}
          onClick={() => void start()}
        >
          {text(locale, `Start on ${place}`, `Auf ${place} starten`)}
        </button>
      </footer>
    </div>
  );
}
