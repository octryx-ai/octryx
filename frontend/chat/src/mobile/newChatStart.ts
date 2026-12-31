// What blocks a new chat on the phone, and starting it with its first message.
import { buildChatSendBody } from "../features/composer/chatSendPayload";
import type { MyDevice } from "../features/devices/devicesModel";
import { text, type Locale } from "../i18n/index";
import { send } from "./mobileApi";
import { type MobileError } from "./mobileSession";
import { modelChosenOn } from "./mobileTurnOptions";
import { dropNewChatDraft, keptNewChatDraft, newChatKey, type NewChatDraft } from "./newChatDraft";
import type { LoadState, NewChatSheetState, NewChatTargets } from "./useNewChatSheet";

// While the Workspaces are unknown the start waits: the Server would pick one the person did not choose. A person who
// has none ("ready" and still empty) gets their private one from the Server.
export function newChatWorkspaceMissing(projectId: string, workspaces: LoadState, locale: Locale = "en"): string {
  if (projectId || workspaces === "ready") return "";
  return workspaces === "failed"
    ? text(locale, "Your Workspaces could not be loaded.", "Deine Arbeitsbereiche konnten nicht geladen werden.")
    : text(locale, "Loading your Workspaces…", "Deine Arbeitsbereiche werden geladen…");
}

/** Why the chat cannot start; "" when it can. A Mac needs its Workspace's policy: not known yet is not allowed. */
export function newChatBlocked(
  onServer: boolean,
  projectId: string,
  devicesState: LoadState,
  { device, policy, policyState, options }: NewChatTargets,
  locale: Locale = "en",
): string {
  if (onServer) return "";
  if (!device)
    return devicesState === "loading"
      ? text(locale, "Loading your Macs…", "Deine Macs werden geladen…")
      : text(locale, "Connect a Mac first: octryx-claude device enable.", "Verbinde zuerst einen Mac: octryx-claude device enable.");
  if (!device.connected) return text(locale, `${device.name} is offline.`, `${device.name} ist offline.`);
  if (!projectId) return text(locale, "Choose a Workspace first.", "Wähle zuerst einen Arbeitsbereich.");
  if (policyState === "loading")
    return text(locale, "Checking whether this Workspace runs chats on Macs…", "Es wird geprüft, ob dieser Arbeitsbereich Chats auf Macs ausführt…");
  if (!policy)
    return text(locale, "This Workspace's settings for Macs could not be loaded.",
      "Die Mac-Einstellungen dieses Arbeitsbereichs konnten nicht geladen werden.");
  if (!policy.enabled) return text(locale, "This Workspace does not run chats on Macs.", "Dieser Arbeitsbereich führt keine Chats auf Macs aus.");
  return options.length ? "" : text(locale, "Neither API nor Seat is available for this Mac in this Workspace.",
    "Für diesen Mac ist in diesem Arbeitsbereich weder API noch Abo verfügbar.");
}

// Without a draft of its own the state uses the one the app keeps.
type StartState = Omit<NewChatSheetState, "draft"> & { draft?: NewChatDraft };

function newChatBody(state: StartState, onServer: boolean, device: MyDevice | null, key: string) {
  const { projectId, serverOptions, folder, billing, turnOptions } = state;
  return buildChatSendBody(
    state.prompt.trim(),
    {
      sessionId: "",
      projectId,
      runtimeTargetId: onServer ? serverOptions.runtimeTargetId : "",
      thinkingLevel: onServer ? serverOptions.thinkingLevel : "light",
      routingOverridesEnabled: false,
      agentId: "",
      workflowKey: "",
      executionTarget:
        onServer || !device
          ? undefined
          : {
              kind: "device",
              deviceId: device.id,
              folder,
              profile: billing,
              model: turnOptions.model,
              modelChosen: modelChosenOn(turnOptions, device.id),
              permissionMode: turnOptions.permissionMode,
              effort: turnOptions.effort,
            },
    },
    undefined,
    key,
  );
}

export async function startNewChat(
  state: StartState,
  target: { onServer: boolean; device: MyDevice | null; blocked: string },
  onStarted: (sessionId: string, projectId: string, title: string, onServer: boolean) => void,
) {
  const { onServer, device, blocked } = target;
  const { prompt, busy, setBusy, setError, projectId } = state;
  if ((!device && !onServer) || !prompt.trim() || busy || blocked) return;
  const draft = state.draft ?? keptNewChatDraft();
  // Claimed on the draft, not in React state: a second tap, or a sheet opened again, sees it at once.
  if (draft.sending) {
    setError("This message is still being sent.");
    return;
  }
  draft.sending = true;
  setBusy(true);
  setError("");
  try {
    const result = await send(newChatBody(state, onServer, device, newChatKey(draft, projectId, prompt)));
    const id = result.selectedSession?.id;
    if (id) {
      const written = draft.prompt.trim();
      // Another message written during the send stays, as a request of its own.
      if (written && written !== prompt.trim()) draft.keys.clear();
      else dropNewChatDraft(draft);
      onStarted(id, projectId, prompt.trim().slice(0, 60), onServer);
    } else setError("The chat did not start.");
  } catch (reason) {
    setError(
      (reason as MobileError).code?.replace(/_/g, " ") ??
        "The chat did not start.",
    );
  } finally {
    draft.sending = false;
    setBusy(false);
  }
}
