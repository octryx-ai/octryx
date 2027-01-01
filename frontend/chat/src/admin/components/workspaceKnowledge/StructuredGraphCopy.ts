import { formatLocaleDateTime, localTimeZone, text } from "../../../i18n/index";
import type { Locale } from "../../../i18n/index";
import type { HandbookReport, StructuredBuild, StructuredLayer, StructuredStatus } from "./structuredGraphApi";
import { buildSummary, LAYER_LABELS, layerRows, reportNotice, runnerSummary } from "./structuredGraphModel";

const GERMAN_LAYERS: Record<StructuredLayer, string> = { manual: "Handbuch", configuration: "Konfiguration", operations: "Betrieb" };

export const layerLabel = (locale: Locale, layer: StructuredLayer) => text(locale, LAYER_LABELS[layer] ?? layer, GERMAN_LAYERS[layer] ?? layer);

export function layerTexts(locale: Locale, status: StructuredStatus): Array<{ layer: StructuredLayer; label: string; text: string }> {
  return layerRows(status).map((row) => {
    const counts = status.layers?.[row.layer];
    const german = !status.layers ? "Zahlen sehen nur Autoren des Workspace"
      : counts?.revisions ? `${counts.revisions} Quellen · ${counts.nodes} Knoten · ${counts.edges} Beziehungen` : "nicht aufgebaut";
    return { layer: row.layer, label: layerLabel(locale, row.layer), text: text(locale, row.text, german) };
  });
}

function germanBuild(build: StructuredBuild | undefined): string {
  if (!build) return "Für diesen Workspace wurde noch kein strukturierter Graph aufgebaut.";
  const layers = build.layers.map((layer) => layerLabel("de", layer)).join(", ");
  if (build.state === "pending") return `Der Aufbau von ${layers} ist eingeplant.`;
  if (build.state === "running" && build.lease_expired) {
    return `Der Aufbau von ${layers} wartet auf die Fortsetzung (der Runner wurde beendet oder hat ihn zurückgegeben).`;
  }
  if (build.state === "running") return `Der Aufbau von ${layers} läuft.`;
  if (build.state === "failed") return `Der Aufbau von ${layers} ist fehlgeschlagen (${build.failure ?? "unbekannter Grund"}).`;
  if (!build.report) return `Letzter Aufbau von ${layers} abgeschlossen.`;
  const reports = Object.values(build.report.layers ?? {});
  const extracted = reports.reduce((sum, item) => sum + (item.extracted ?? 0), 0);
  const failed = reports.reduce((sum, item) => sum + (item.failed ?? 0), 0);
  return `Letzter Aufbau von ${layers} abgeschlossen: ${extracted} Quellrevisionen ausgewertet${failed ? `, ${failed} nicht lesbar` : ""}.`;
}

export const buildText = (locale: Locale, build: StructuredBuild | undefined) => text(locale, buildSummary(build), germanBuild(build));

export function runnerText(locale: Locale, runner: StructuredStatus["runner"] | undefined): string {
  if (!runner) return text(locale, runnerSummary(runner), "Der Build-Runner hat sich noch nicht gemeldet.");
  const raw = runner.updated_at ?? runner.completed_at;
  const at = raw ? formatLocaleDateTime(locale, raw, localTimeZone(), raw) : null;
  const when = at ?? "unbekannter Zeit";
  return text(locale, runnerSummary({ ...runner, updated_at: at }), runner.status === "failed"
    ? `Der Build-Runner hat ein Problem gemeldet (${runner.failure ?? "unbekannt"}), Zeitpunkt: ${when}.`
    : `Letzte Meldung des Build-Runners: ${when}.`);
}

export function noticeText(locale: Locale, report: HandbookReport): string | null {
  const english = reportNotice(report);
  return english && text(locale, english, report.state === "no_manual"
    ? "Es sind noch keine Handbuchparameter vorhanden: Bauen Sie die Handbuchebene auf, um damit zu vergleichen."
    : "Bauen Sie die Konfigurationsebene (und die Handbuchebene) auf, um sie zu vergleichen.");
}

export function graphCopy(locale: Locale) {
  const t = (english: string, german: string) => text(locale, english, german);
  return {
    title: t("Structured graph", "Strukturierter Graph"),
    intro: t("Rule-based, cited and without model calls. Completed source syncs refresh a built graph.",
      "Regelbasiert, mit Belegen und ohne Modellaufrufe. Abgeschlossene Quellensynchronisierungen aktualisieren einen aufgebauten Graphen."),
    loading: t("Loading the state of the graph…", "Status des Graphen wird geladen…"),
    unavailable: t("The state of the graph is unavailable.", "Der Status des Graphen ist nicht verfügbar."),
    layers: t("Layers to build", "Aufzubauende Ebenen"),
    build: t("Build structured graph", "Strukturierten Graphen aufbauen"),
    refresh: t("Refresh", "Aktualisieren"),
    rights: t("Only a Workspace admin or owner can build the graph.", "Nur Admins oder Owner des Workspace können den Graphen aufbauen."),
    handbook: t("Handbook vs. reality", "Handbuch und Wirklichkeit"),
    filter: t("Filter", "Filtern"),
    clear: t("Clear filters", "Filter zurücksetzen"),
    filters: {
      parameter: { label: t("Parameter", "Parameter"), example: t("e.g. MaxConnections", "z. B. MaxConnections") },
      file: { label: t("File", "Datei"), example: t("e.g. conf/server.ini", "z. B. conf/server.ini") },
      section: { label: t("Manual section", "Handbuchabschnitt"), example: t("e.g. 4.4.12", "z. B. 4.4.12") },
    },
  };
}
