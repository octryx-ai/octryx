// The words of the content security page. The server words places, outcomes and shipped policies in English; German
// names them by key and falls back to the server's own label for a key it does not know.
import { text as t, type Locale } from "../../../i18n/index";
import { CATEGORY_TEXT, type CoverageCell, type CoverageRow, type PlatformPolicy } from "./contentSecurityModel";

const CATEGORY_DE: Record<string, string> = { prompt_injection: "Prompt-Injection", pii: "Personenbezogene Daten", secrets: "Geheimnisse" };

const SURFACE_DE: Record<string, { label: string; sub: string }> = {
  prompt: { label: "Benutzerprompt", sub: "Unternehmens-Gateway und Seats" },
  chat: { label: "Modellaufruf", sub: "Plattform, jeder Treiber" },
  tool_results: { label: "Werkzeugergebnisse", sub: "alle Werkzeuge" },
  commands: { label: "Befehle", sub: "Befehlssicherheit" },
  output: { label: "Modellausgabe", sub: "Antworten" },
  ingest: { label: "Uploads und Aufnahme", sub: "Dateien, Wissen" },
};

const OUTCOME_DE: Record<string, string> = {
  none: "Nicht geprüft", scanned: "Geprüft, keine Regel", report: "Melden", ask: "Eine Person fragen", mask: "Maskieren",
  reroute: "Umleiten", mask_reroute: "Maskieren → umleiten", refuse: "Ablehnen",
};

const PLATFORM_POLICY_DE: Record<string, string> = {
  "platform:prompt-injection-refused": "Prompt-Injection wird abgelehnt",
  "platform:credentials-masked": "Zugangsdaten werden maskiert",
  "platform:email-masked": "E-Mail-Adressen werden maskiert",
  "platform:internal-ip-reported": "Interne IP-Adressen werden gemeldet",
};

export function categoryText(id: string, serverLabel: string, locale: Locale): string {
  const english = CATEGORY_TEXT[id] ?? serverLabel;
  return t(locale, english, CATEGORY_DE[id] ?? english);
}

export const placeText = (row: Pick<CoverageRow, "key" | "label">, locale: Locale) =>
  t(locale, row.label, SURFACE_DE[row.key]?.label ?? row.label);

/** The second line of a place; a place the server sends without one stays without. */
export const placeSubText = (row: Pick<CoverageRow, "key" | "sub">, locale: Locale) =>
  t(locale, row.sub, row.sub ? SURFACE_DE[row.key]?.sub ?? row.sub : "");

export const outcomeText = (cell: Pick<CoverageCell, "outcome" | "text">, locale: Locale) =>
  (cell.text ? t(locale, cell.text, OUTCOME_DE[cell.outcome] ?? cell.text) : t(locale, "Not reported", "Nicht gemeldet"));

export const platformPolicyText = (policy: PlatformPolicy, locale: Locale) =>
  t(locale, policy.label, PLATFORM_POLICY_DE[policy.id] ?? policy.label);
