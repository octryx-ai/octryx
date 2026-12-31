// Reads one workflow handoff offer and sends the receiver's answer; an unexpected response is an error, never a result.
import { readJson } from "../../features/api/chatApiClient";

export type HandoffOffer = {
  id: string; state: string; payload_hash: string; round: number; state_version: number;
  acceptance: string; artefacts: Record<string, unknown>; scope: Record<string, unknown>; expires_at: string;
};
export type HandoffContinuation = { state: "started" | "held"; receiver_session_id: string };
export type HandoffAction = "accept" | "decline";
export type HandoffResult = HandoffContinuation | "declined";

const pathOf = (id: string) => `/api/v1/workflow-handoffs/${encodeURIComponent(id)}`;

/** The current offer, or null when the answer is not a complete offer for this handoff. */
export async function loadHandoffOffer(handoffId: string): Promise<HandoffOffer | null> {
  const payload = await readJson<{ handoff: HandoffOffer }>(pathOf(handoffId));
  const current = payload.handoff;
  if (current?.id !== handoffId || !/^sha256:[a-f0-9]{64}$/.test(current.payload_hash)
      || !Number.isInteger(current.round) || current.round < 1
      || !Number.isInteger(current.state_version) || current.state_version < 1) return null;
  return current;
}

export async function answerHandoff(
  handoffId: string, offer: HandoffOffer, action: HandoffAction, reason: string,
): Promise<HandoffResult> {
  const body = { action, payload_hash: offer.payload_hash, round: offer.round,
    expected_state_version: offer.state_version,
    ...(action === "accept" ? { runtime_target: { kind: "server" } } : { reason: reason.trim() }) };
  const payload = await readJson<{ handoff: { id: string; state: string; personal_response?: string };
    continuation: HandoffContinuation | null }>(`${pathOf(handoffId)}/actions`, {
    method: "POST", body: JSON.stringify(body),
  });
  if (payload.handoff?.id !== handoffId) throw new Error("Unexpected handoff response.");
  if (action === "decline" && payload.handoff.personal_response === "declined") return "declined";
  if (action === "accept" && payload.handoff.state === "accepted" && payload.continuation
    && ["started", "held"].includes(payload.continuation.state) && payload.continuation.receiver_session_id) {
    return payload.continuation;
  }
  throw new Error("The action did not report an accepted or declined state.");
}
