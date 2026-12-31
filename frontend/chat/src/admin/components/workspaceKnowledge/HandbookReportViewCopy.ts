import { text } from "../../../i18n/index";
import type { Locale } from "../../../i18n/index";
import type { HandbookReport, ParameterItem, VariantItem } from "./structuredGraphApi";
import { displayValue, reportSummary, variantsNote } from "./structuredGraphModel";

function germanSummary(report: HandbookReport): string {
  const n = (key: string) => report.counts[key] ?? 0;
  return `${n("configured_settings")} Einstellungen entsprechen einem dokumentierten Parameter · `
    + `${n("undocumented_in_known_section")} undokumentiert in Abschnitten, die das Handbuch kennt · `
    + `${n("unknown_section")} Abschnitte, die das Handbuch nicht kennt (${n("unknown_section_settings")} Schlüssel) · `
    + `${n("deviations")} weichen vom Standardwert ab · ${n("unresolved_placeholders")} nicht aufgelöste Platzhalter · `
    + `${n("inconsistencies")} unterscheiden sich zwischen Komponenten · ${n("documented_unused")} dokumentiert, aber nie gesetzt`
    + `${report.truncated ? " (die Listen zeigen die ersten Einträge)" : ""}.`;
}

function germanVariants(variants: VariantItem[] | undefined): string {
  return `auch ${(variants ?? []).map((item) => {
    const value = item.resolved_value ? `${item.value} = ${item.resolved_value}` : item.value;
    return `${item.path} Zeile ${item.line}: ${value}`;
  }).join("; ")}`;
}

export function handbookCopy(locale: Locale) {
  const t = (english: string, german: string) => text(locale, english, german);
  return {
    summary: (report: HandbookReport) => t(reportSummary(report), germanSummary(report)),
    noFindings: t("No findings for this selection.", "Keine Befunde für diese Auswahl."),
    nothingFor: (labels: string) => t(`Nothing found for: ${labels}`, `Keine Befunde für: ${labels}`),
    undocumented: t("Undocumented settings in sections the manual knows", "Undokumentierte Einstellungen in Abschnitten, die das Handbuch kennt"),
    unknownSection: t("Sections unknown to the manual", "Abschnitte, die das Handbuch nicht kennt"),
    deviation: t("Deviations from documented defaults", "Abweichungen von dokumentierten Standardwerten"),
    placeholder: t("Unresolved placeholders", "Nicht aufgelöste Platzhalter"),
    placeholderHeading: t("Unresolved placeholders (not compared with the default)",
      "Nicht aufgelöste Platzhalter (nicht mit dem Standardwert verglichen)"),
    inconsistency: t("Different values across components", "Unterschiedliche Werte in den Komponenten"),
    unused: t("Documented but never set", "Dokumentiert, aber nie gesetzt"),
    noCitation: t("Citation not available to you.", "Der Beleg ist für Sie nicht verfügbar."),
    sameName: t("The manual documents the same name elsewhere:", "Das Handbuch dokumentiert denselben Namen an anderer Stelle:"),
    defaultNote: (value: string | null) => (value ? t(` (default ${value})`, ` (Standardwert ${value})`) : ""),
    variants: (variants: VariantItem[] | undefined) => {
      const english = variantsNote(variants);
      return english && t(english, germanVariants(variants));
    },
    value: (value: string, redacted: boolean) => (redacted ? t(displayValue(value, true), "[geschwärzt]") : value),
    place: (item: { component: string; file: string; line: number }) =>
      `(${item.component}, ${item.file} ${t("line", "Zeile")} ${item.line})`,
    keys: (count: number, keys: string) => t(`${count} keys — ${keys}`, `${count} Schlüssel – ${keys}`),
    alsoIn: (files: string) => t(`also in ${files}`, `auch in ${files}`),
    documentedDefault: (component: string, { default: value, unit }: ParameterItem) => {
      const shown = `${value ?? ""}${unit ? ` ${unit}` : ""}`;
      return t(` in ${component}; documented default ${shown}`, ` in ${component}; dokumentierter Standardwert ${shown}`);
    },
    undefinedIn: (component: string, names: string) => t(` in ${component}; no definition of ${names}`,
      ` in ${component}; keine Definition von ${names}`),
    notSetIn: (files: string) => t(` — not set in ${files}`, ` – nicht gesetzt in ${files}`),
    check: (label: string) => t(`Check in profile: ${label}`, `Im Profil prüfen: ${label}`),
    checkFor: (label: string, subject: string) => t(`Check ${label} in the profile for ${subject}`,
      `Im Profil „${label}“ für ${subject} prüfen`),
  };
}

export type HandbookCopy = ReturnType<typeof handbookCopy>;
