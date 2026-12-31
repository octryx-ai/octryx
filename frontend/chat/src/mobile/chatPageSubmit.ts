// Sends the mobile chat's reply: to a taken-over session, to the Server, or as a turn on the job's Mac.

import { buildChatSendBody } from "../features/composer/chatSendPayload";
import { jobTargetPlace, type ExecutionTarget } from "../features/devices/executionTarget";
import type { DeviceJob } from "../chat/devices/api";
import { send, takeOver } from "./mobileApi";
import { type MobileError } from "./mobileSession";
import { claimReply, keptReplyDraft, releaseReply, replyDelivered, replyKey, type ReplyDraft } from "./replyDraft";
import { sendFailure } from "./sendFailure";
import type { ServerOptions } from "./ServerOptionsBar";
import { modelChosenOn, type TurnOptions } from "./mobileTurnOptions";
import type { useTurnOptions } from "./useTurnOptions";

type ReplyTarget = {
  job: DeviceJob | null;
  onServer: boolean;
  localSessionId?: string;
  forkThreadId?: string;
  sessionId: string;
  projectId: string;
  serverOptions: ServerOptions;
  turnOptions: ReturnType<typeof useTurnOptions>[0];
  onModelSent: ReturnType<typeof useTurnOptions>[2];
};

function jobTarget(job: DeviceJob, turnOptions: TurnOptions): ExecutionTarget {
  const place = jobTargetPlace(job);
  return {
    kind: "device",
    ...place,
    profile: job.profile === "seat" ? "seat" : "governed",
    model: turnOptions.model,
    modelChosen: modelChosenOn(turnOptions, place.deviceId),
    permissionMode: turnOptions.permissionMode,
    effort: turnOptions.effort,
  };
}

async function deliver(prompt: string, reply: ReplyDraft, target: ReplyTarget) {
  const { job, onServer, localSessionId, forkThreadId, sessionId, projectId, serverOptions, turnOptions } = target;
  if (localSessionId) {
    await takeOver(localSessionId, prompt, forkThreadId ?? "");
    return;
  }
  await send(
    buildChatSendBody(
      prompt,
      {
        sessionId,
        projectId,
        runtimeTargetId: onServer ? serverOptions.runtimeTargetId : "",
        thinkingLevel: onServer ? serverOptions.thinkingLevel : "light",
        routingOverridesEnabled: false,
        agentId: "",
        workflowKey: "",
        executionTarget: onServer || !job ? undefined : jobTarget(job, turnOptions),
      },
      undefined,
      replyKey(reply, prompt),
    ),
  );
  if (!onServer) target.onModelSent(turnOptions);
}

export function chatPageSubmit({ draft, setError, refresh, ...target }: ReplyTarget & {
  draft: string;
  setError: (error: string) => void;
  refresh: () => Promise<void>;
}) {
  const submit = async () => {
    const prompt = draft.trim();
    if (!prompt || (!target.job && !target.onServer)) return;
    const reply = keptReplyDraft(target.sessionId);
    if (!claimReply(reply)) return;
    setError("");
    try {
      await deliver(prompt, reply, target);
      replyDelivered(reply, prompt);
      // The message is sent whatever this reload does; the polling reports a chat that cannot be loaded.
      await refresh().catch(() => undefined);
    } catch (reason) {
      const unsent = "The message was not sent.";
      setError(target.localSessionId
        ? sendFailure(reason, unsent)
        : (reason as MobileError).code?.replace(/_/g, " ") ?? unsent);
    } finally {
      releaseReply(reply);
    }
  };
  return submit;
}
