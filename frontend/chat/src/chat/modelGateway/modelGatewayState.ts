// The model gateway (the platform's LiteLLM) as the chat sees it: only whether it answers.
export type GatewayState = "up" | "degraded" | "down" | "unknown";

export const MODEL_GATEWAY_STATE_URL = "/admin/chat/api/model-gateway/state";
export const MODEL_GATEWAY_POLL_MS = 30_000;

const STATES: ReadonlySet<string> = new Set(["up", "degraded", "down", "unknown"]);

export function readGatewayState(body: unknown): GatewayState {
  const state = body && typeof body === "object" ? (body as { state?: unknown }).state : null;
  return typeof state === "string" && STATES.has(state) ? (state as GatewayState) : "unknown";
}

// Turns are still sent while it is down: the person decides, and a turn that cannot reach it ends with that reason.
export function gatewayNotice(state: GatewayState): { label: string; text: string } | null {
  if (state !== "down") return null;
  return {
    label: "Model gateway not answering",
    text: "The platform's LiteLLM does not answer right now. A turn you send may end without an answer; "
      + "workflow runs wait and go on by themselves once it answers.",
  };
}
