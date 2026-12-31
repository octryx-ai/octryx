// One provider connection on Models › Providers: connection and health only. Which models are offered,
// cleared and used lives in the Model catalog. No driver key or id is shown.
import { text, type Locale } from "../../../i18n/index";

export type ConnectionView = {
  initial: string;
  kind: "gateway" | "other";
  status: string;
  tone: "active" | "neutral" | "attention";
  meta: string;
};

const READINESS_LABELS: Record<string, string> = {
  ready: "Ready", degraded: "Degraded", unknown: "Not checked", unavailable: "Unavailable",
  needs_configuration: "Needs configuration",
};

const READINESS_LABELS_DE: Record<string, string> = {
  ready: "Bereit", degraded: "Eingeschränkt", unknown: "Nicht geprüft", unavailable: "Nicht verfügbar",
  needs_configuration: "Konfiguration nötig",
};

export function connectionView(provider: Record<string, any>, locale: Locale = "en"): ConnectionView {
  const kind: ConnectionView["kind"] = provider.driver === "litellm_gateway" ? "gateway" : "other";
  const kindLabel = kind === "gateway" ? text(locale, "Model gateway", "Modell-Gateway") : "";
  const name = String(provider.display_name || kindLabel || text(locale, "Provider", "Anbieter"));
  const readiness = String(provider.readiness?.status ?? provider.readiness_status ?? "");
  let status = text(locale, READINESS_LABELS[readiness] ?? "Not checked", READINESS_LABELS_DE[readiness] ?? "Nicht geprüft");
  let tone: ConnectionView["tone"] = readiness === "ready" ? "active" : readiness === "unknown" || !readiness ? "neutral" : "attention";
  if (!provider.is_active) {
    status = text(locale, "Disabled", "Deaktiviert");
    tone = "neutral";
  }
  const enabled = Number(provider.active_model_count) || 0;
  const total = Number(provider.model_count) || 0;
  const parts = [
    kindLabel,
    provider.has_api_key ? text(locale, "Key configured", "Schlüssel hinterlegt") : text(locale, "No key", "Kein Schlüssel"),
    text(locale, `${enabled} of ${total} models enabled`, `${enabled} von ${total} Modellen aktiviert`),
  ].filter((part) => part.trim());
  return { initial: name.trim().charAt(0).toUpperCase() || "P", kind, status, tone, meta: parts.join(" · ") };
}
