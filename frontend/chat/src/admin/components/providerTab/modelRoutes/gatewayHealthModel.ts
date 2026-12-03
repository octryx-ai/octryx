import type { StatusTone } from "../../../../layout/StatusLabel";
import { readJson } from "../../../utils/adminPanelHelpers";
import { formatDateTime } from "../../../utils/dateTime";

// How this API process last found the bundled LiteLLM (``services/model_gateway/health``); fixed codes only.
export type GatewayFailure = { state: string; reason: string; http_status: number | null; at: string | null };
export type GatewayHealth = {
  state: "up" | "degraded" | "down" | "unknown";
  down_since: string | null;
  last_success_at: string | null;
  last_probe_ok_at: string | null;
  last_failure: GatewayFailure | null;
};

export const loadGatewayHealth = () =>
  readJson<{ health: GatewayHealth | null }>("/admin/chat/api/panel/model-gateway/health");

const when = (at: string | null, format: (at: string) => string) => (at ? format(at) : "never");

function failureText(failure: GatewayFailure | null): string {
  if (!failure) return "";
  const status = failure.http_status ? `, HTTP ${failure.http_status}` : "";
  return `${failure.reason} (${failure.state}${status})`;
}

export type GatewayHealthLine = { label: string; tone: StatusTone; text: string };

export function gatewayHealthLine(health: GatewayHealth,
  format: (at: string) => string = (at) => formatDateTime(at)): GatewayHealthLine {
  const answered = health.last_success_at ?? health.last_probe_ok_at;
  if (health.state === "down") {
    return { label: "Down", tone: "problem", text: `LiteLLM does not answer since ${when(health.down_since, format)}: `
      + `${failureText(health.last_failure)}. Turns end with "model gateway unavailable"; runs wait for it.` };
  }
  if (health.state === "degraded") {
    return { label: "Degraded", tone: "attention", text: "LiteLLM answers; a provider behind it refused at "
      + `${when(health.last_failure?.at ?? null, format)}: ${failureText(health.last_failure)}.` };
  }
  if (health.state === "up") {
    return { label: "Answers", tone: "neutral", text: `LiteLLM answers (last answer ${when(answered, format)}).` };
  }
  return { label: "Not checked", tone: "neutral", text: "LiteLLM has not been checked yet." };
}
