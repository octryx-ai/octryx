// One status phrase for a stored health check: words, never a millisecond figure.
// Timing lives only in a check's history.
import { formatLocaleDateTime, localTimeZone, text, type Locale } from "../../i18n/index";
import { formatRelativeTime } from "../../features/format/formatters";

export type StoredHealth = {
  status?: string | null;
  error?: string | null;
  last_checked?: string | null;
} | null | undefined;

export type HealthTone = "ok" | "error" | "muted";

export function healthTone(health: StoredHealth): HealthTone {
  const status = (health?.status || "").toLowerCase();
  if (status === "ok") return "ok";
  if (status === "error") return "error";
  return "muted";
}

export function healthPhrase(health: StoredHealth, isActive = true, locale: Locale = "en"): string {
  if (!isActive) return text(locale, "Paused", "Pausiert");
  const status = (health?.status || "").toLowerCase();
  if (status === "ok") {
    // The relative words ("just now") exist in English only; German names the time itself.
    const checked = locale === "de" ? formatLocaleDateTime(locale, health?.last_checked ?? null, localTimeZone(), "")
      : formatRelativeTime(health?.last_checked ?? null);
    const working = text(locale, "Working", "Funktioniert");
    return checked ? `${working} · ${text(locale, "checked", "geprüft")} ${checked}` : working;
  }
  if (status === "error") {
    const cause = (health?.error || "").trim();
    const failing = text(locale, "Failing", "Fehlerhaft");
    return cause ? `${failing} · ${cause}` : failing;
  }
  if (status === "no_test") return text(locale, "No test available", "Kein Test verfügbar");
  return text(locale, "Not checked yet", "Noch nicht geprüft");
}
