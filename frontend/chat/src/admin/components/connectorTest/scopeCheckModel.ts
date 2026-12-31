// Configured versus visible keys of a connection test (delivery 5): the server's `scope_check`
// (services/connector_test/scope_check.py) as lines an admin can act on. Pure: no React.
import { text as t, type Locale } from "../../../i18n/index";

export type ScopeCheck = {
  label: string; // "Spaces"
  noun: string; // "space"
  configured: string[] | null; // null: no restriction configured
  visible: string[];
  visibleCount: number;
  visibleComplete: boolean;
  missing: string[];
  error: string | null;
  httpStatus: number | null;
};

const strings = (value: unknown): string[] =>
  Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];

export function scopeCheckOf(result: unknown): ScopeCheck | null {
  const raw = (result as { scope_check?: unknown } | null)?.scope_check;
  if (!raw || typeof raw !== "object") return null;
  const check = raw as Record<string, unknown>;
  if (typeof check.label !== "string" || typeof check.noun !== "string") return null;
  return {
    label: check.label,
    noun: check.noun,
    configured: Array.isArray(check.configured) ? strings(check.configured) : null,
    visible: strings(check.visible),
    visibleCount: typeof check.visible_count === "number" ? check.visible_count : strings(check.visible).length,
    visibleComplete: check.visible_complete === true,
    missing: strings(check.missing),
    error: typeof check.error === "string" ? check.error : null,
    httpStatus: typeof check.http_status === "number" ? check.http_status : null,
  };
}

// The descriptors' nouns, singular and plural; a noun not listed here stays as the server sent it.
const GERMAN_NOUNS: ReadonlyMap<string, readonly [string, string]> = new Map([
  ["space", ["Bereich", "Bereiche"]],
  ["project", ["Projekt", "Projekte"]],
  ["account", ["Konto", "Konten"]],
  ["subscription", ["Abonnement", "Abonnements"]],
  ["cluster", ["Cluster", "Cluster"]],
  ["instance", ["Instanz", "Instanzen"]],
  ["repository", ["Repository", "Repositorys"]],
  ["repository or owner", ["Repository oder Eigentümer", "Repositorys oder Eigentümer"]],
  ["group or project", ["Gruppe oder Projekt", "Gruppen oder Projekte"]],
  ["table", ["Tabelle", "Tabellen"]],
]);

function scopeNouns(check: ScopeCheck, locale: Locale): readonly [string, string] {
  const german = locale === "de" ? GERMAN_NOUNS.get(check.noun.toLowerCase()) : undefined;
  return german ?? [check.noun, check.label.toLowerCase()];
}

export type ScopeLine = { key: string; visible: boolean; text: string };

/** One line per configured key: visible to the account, or configured but not visible. */
export function configuredLines(check: ScopeCheck, locale: Locale = "en"): ScopeLine[] {
  const [singular] = scopeNouns(check, locale);
  const noun = singular.charAt(0).toUpperCase() + singular.slice(1);
  return (check.configured ?? []).map((key) => {
    const visible = !check.missing.includes(key);
    return {
      key,
      visible,
      text: visible
        ? t(locale, `${noun} ${key}: visible to this account.`, `${noun} ${key}: für dieses Konto sichtbar.`)
        : t(locale, `${noun} ${key}: configured but not visible to this account.`,
          `${noun} ${key}: konfiguriert, aber für dieses Konto nicht sichtbar.`),
    };
  });
}

export function noRestrictionText(check: ScopeCheck, locale: Locale = "en"): string {
  const [, plural] = scopeNouns(check, locale);
  return t(locale, `No ${plural} restriction is configured.`, `Keine Einschränkung konfiguriert (${plural}).`);
}

/** What the account sees, bounded: "This account sees 3 spaces: A, B, C." */
export function visibleText(check: ScopeCheck, locale: Locale = "en"): string {
  const [singular, plural] = scopeNouns(check, locale);
  if (check.error) {
    const why = `${check.error}${check.httpStatus ? `, HTTP ${check.httpStatus}` : ""}`;
    return t(locale, `The visible ${plural} could not be listed (${why}).`, `Die sichtbaren ${plural} konnten nicht aufgelistet werden (${why}).`);
  }
  if (check.visibleCount === 0) return t(locale, `This account sees no ${plural}.`, `Dieses Konto sieht keine ${plural}.`);
  const shown = check.visible.join(", ");
  const more = check.visibleCount > check.visible.length
    ? t(locale, `, … (${check.visibleCount} in total)`, `, … (insgesamt ${check.visibleCount})`) : "";
  const cut = check.visibleComplete ? "" : t(locale, " The listing was cut; configured keys were checked one by one.",
    " Die Liste wurde gekürzt; konfigurierte Schlüssel wurden einzeln geprüft.");
  const counted = check.visibleCount === 1 ? singular : plural;
  return t(locale, `This account sees ${check.visibleCount} ${counted}: ${shown}${more}.${cut}`,
    `Dieses Konto sieht ${check.visibleCount} ${counted}: ${shown}${more}.${cut}`);
}

/** Missing keys as tag flags (key → reason) for a tag input. */
export function missingFlags(check: ScopeCheck | null, locale: Locale = "en"): Record<string, string> {
  const reason = t(locale, "Configured but not visible to this account", "Konfiguriert, aber für dieses Konto nicht sichtbar");
  return Object.fromEntries((check?.missing ?? []).map((key) => [key, reason]));
}
