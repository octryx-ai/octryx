import type { StatusTone } from "../../../../layout/StatusLabel";
import { text as t, type Locale } from "../../../../i18n/index";
import { readJson } from "../../../../features/format/adminPanelHelpers";
import { formatDateTime } from "../../../../features/format/dateTime";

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

const when = (at: string | null, format: (at: string) => string, locale: Locale) =>
  (at ? format(at) : t(locale, "never", "nie"));

function failureText(failure: GatewayFailure | null): string {
  if (!failure) return "";
  const status = failure.http_status ? `, HTTP ${failure.http_status}` : "";
  return `${failure.reason} (${failure.state}${status})`;
}

export type GatewayHealthLine = { label: string; tone: StatusTone; text: string };

export function gatewayHealthLine(health: GatewayHealth,
  format: (at: string) => string = (at) => formatDateTime(at), locale: Locale = "en"): GatewayHealthLine {
  const answered = when(health.last_success_at ?? health.last_probe_ok_at, format, locale);
  const failure = failureText(health.last_failure);
  if (health.state === "down") {
    const since = when(health.down_since, format, locale);
    return { label: t(locale, "Down", "Ausgefallen"), tone: "problem", text: t(locale,
      `LiteLLM does not answer since ${since}: ${failure}. Turns end with "model gateway unavailable"; runs wait for it.`,
      `LiteLLM antwortet nicht seit ${since}: ${failure}. Chat-Anfragen enden mit „Modell-Gateway nicht verfügbar“; Ausführungen warten darauf.`) };
  }
  if (health.state === "degraded") {
    const refused = when(health.last_failure?.at ?? null, format, locale);
    return { label: t(locale, "Degraded", "Eingeschränkt"), tone: "attention", text: t(locale,
      `LiteLLM answers; a provider behind it refused at ${refused}: ${failure}.`,
      `LiteLLM antwortet; ein Anbieter dahinter hat abgelehnt (${refused}): ${failure}.`) };
  }
  if (health.state === "up") {
    return { label: t(locale, "Answers", "Antwortet"), tone: "neutral",
      text: t(locale, `LiteLLM answers (last answer ${answered}).`, `LiteLLM antwortet (letzte Antwort: ${answered}).`) };
  }
  return { label: t(locale, "Not checked", "Nicht geprüft"), tone: "neutral",
    text: t(locale, "LiteLLM has not been checked yet.", "LiteLLM wurde noch nicht geprüft.") };
}
