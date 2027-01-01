import { text, type Locale } from "../../../i18n/index";
// Admin › Platform › Version: what runs here, read from existing endpoints only:
// GET /api/v1/health (signed in: version, status, summary, configuration.security_defaults) and
// GET /octryx-claude/version (the agent client this server hands out). Pure reading, shared with the tests.

export type PlatformVersion = {
  server: { version: string; status: string; attention: string[] };
  security: {
    status: string;
    runtimeProfile: string;
    productionLike: boolean;
    debug: boolean | null;
    secureCookies: boolean | null;
    forwardedHeaderTrust: string;
  } | null;
};

export type ClientVersion = { version: string; requiresPython: string; sha256: string } | null;

const str = (value: unknown, fallback = ""): string => (typeof value === "string" && value ? value : fallback);
const rec = (value: unknown): Record<string, unknown> => (value && typeof value === "object" ? value as Record<string, unknown> : {});
const list = (value: unknown): string[] => (Array.isArray(value) ? value.filter((v): v is string => typeof v === "string") : []);

export function readPlatformVersion(raw: unknown): PlatformVersion {
  const body = rec(raw);
  const summary = rec(body.summary);
  const security = rec(rec(body.configuration).security_defaults);
  const attention = Array.from(new Set(list(summary.error_components).concat(list(summary.degraded_components),
    list(summary.unknown_components)))).sort();
  return {
    server: { version: str(body.version, "unknown"), status: str(body.status || summary.status, "unknown"), attention },
    security: Object.keys(security).length ? {
      status: str(security.status, "unknown"),
      runtimeProfile: str(security.runtime_profile, "—"),
      productionLike: security.production_like === true,
      debug: typeof security.debug === "boolean" ? security.debug : null,
      secureCookies: typeof security.force_secure_auth_cookies === "boolean" ? security.force_secure_auth_cookies : null,
      forwardedHeaderTrust: str(security.forwarded_header_trust, "—"),
    } : null,
  };
}

export function readClientVersion(raw: unknown): ClientVersion {
  const body = rec(raw);
  const version = str(body.version);
  return version ? { version, requiresPython: str(body.requires_python, "—"), sha256: str(body.sha256) } : null;
}

/** User words for the health roll-up and the security defaults; colour only for exceptions. */
export function serverStateLabel(status: string, locale: Locale = "en"): { label: string; tone: "neutral" | "attention" | "problem" } {
  if (status === "ok") return { label: text(locale, "Running", "Läuft"), tone: "neutral" };
  if (status === "degraded") return { label: text(locale, "Needs attention", "Prüfung erforderlich"), tone: "attention" };
  if (status === "error") return { label: text(locale, "Failed", "Fehlgeschlagen"), tone: "problem" };
  return { label: text(locale, "Unknown", "Unbekannt"), tone: "attention" };
}

export function securityLabel(status: string, locale: Locale = "en"): { label: string; tone: "neutral" | "attention" | "problem" } {
  if (status === "secure") return { label: text(locale, "Secure defaults", "Sichere Standardeinstellungen"), tone: "neutral" };
  if (status === "local_only_defaults") return { label: text(locale, "Local-only defaults", "Nur für den lokalen Betrieb"), tone: "attention" };
  if (status === "blocked_by_startup_validation") return { label: text(locale, "Blocked", "Blockiert"), tone: "problem" };
  return { label: text(locale, "Unknown", "Unbekannt"), tone: "attention" };
}

type SecurityFact = { label: string; tone: "neutral" | "attention" | "problem" };

/** Debug and unforced cookies are risks: marked, and a problem where the installation is production-like. */
const riskTone = (productionLike: boolean) => (productionLike ? "problem" : "attention");

export function debugLabel(security: { debug: boolean | null; productionLike: boolean }, locale: Locale = "en"): SecurityFact {
  if (security.debug === null) return { label: text(locale, "Unknown", "Unbekannt"), tone: "attention" };
  return security.debug ? { label: text(locale, "On", "Ein"), tone: riskTone(security.productionLike) }
    : { label: text(locale, "Off", "Aus"), tone: "neutral" };
}

export function secureCookiesLabel(security: { secureCookies: boolean | null; productionLike: boolean }, locale: Locale = "en"): SecurityFact {
  if (security.secureCookies === null) return { label: text(locale, "Unknown", "Unbekannt"), tone: "attention" };
  return security.secureCookies ? { label: text(locale, "Forced", "Erzwungen"), tone: "neutral" }
    : { label: text(locale, "Not forced", "Nicht erzwungen"), tone: riskTone(security.productionLike) };
}

/** "3 components need attention" for the link to Operations › Health; empty when none does. */
export function attentionText(components: string[], locale: Locale = "en"): string {
  if (!components.length) return "";
  if (locale === "de") return components.length === 1 ? "Eine Komponente benötigt Aufmerksamkeit." : `${components.length} Komponenten benötigen Aufmerksamkeit.`;
  return components.length === 1 ? "1 component needs attention." : `${components.length} components need attention.`;
}

// How forwarded headers are trusted (backend config.py forwarded_header_trust), in words.
const FORWARDED_TRUST: Record<string, string> = {
  explicit_allowlist: "Only from the listed proxies",
  disabled: "Not trusted",
};

export function forwardedTrustLabel(value: string, locale: Locale = "en"): string {
  if (value === "explicit_allowlist") return text(locale, FORWARDED_TRUST[value], "Nur von den aufgelisteten Proxys");
  if (value === "disabled") return text(locale, FORWARDED_TRUST[value], "Nicht vertrauenswürdig");
  const words = value.replace(/_/g, " ").trim();
  return words && words !== "—" ? words.charAt(0).toUpperCase() + words.slice(1) : "—";
}

/** The client's requirement and checksum in words: "Python 3.11 or newer · checksum 2262fe507ed8". */
export function clientDetails(client: { requiresPython: string; sha256: string }, locale: Locale = "en"): string {
  const spec = client.requiresPython.trim();
  const minimum = /^>=\s*([\d.]+)$/.exec(spec);
  const python = !spec || spec === "—" ? "" : minimum ? text(locale, `Python ${minimum[1]} or newer`, `Python ${minimum[1]} oder neuer`) : `Python ${spec}`;
  return [python, client.sha256 ? `${text(locale, "checksum", "Prüfsumme")} ${client.sha256.slice(0, 12)}` : ""].filter(Boolean).join(" · ");
}
