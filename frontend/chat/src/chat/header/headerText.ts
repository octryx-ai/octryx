// The chat header's words in both languages. Names of models, workflows and Workspaces are data and stay as they are.
import type { RunFact } from "../../features/header/runDetailsFacts";
import { text, type Locale } from "../../i18n/index";

const STATUS_DE: Record<string, string> = {
  Ready: "Bereit",
  Running: "Läuft",
  Active: "Aktiv",
  Archived: "Archiviert",
  Completed: "Abgeschlossen",
  Cancelled: "Abgebrochen",
  Stopped: "Gestoppt",
  Error: "Fehler",
  Failed: "Fehlgeschlagen",
  Done: "Erledigt",
  "Done (no changes)": "Erledigt (keine Änderungen)",
  "Approval needed": "Freigabe nötig",
  "Needs input": "Eingabe nötig",
  "Interrupted by restart": "Durch Neustart unterbrochen",
  "Resuming after approval": "Wird nach Freigabe fortgesetzt",
  "Resuming after rejection": "Wird nach Ablehnung fortgesetzt",
  "Ended (outcome unconfirmed)": "Beendet (Ergebnis unbestätigt)",
};

const FACT_LABEL_DE: Record<string, string> = {
  "Model used": "Verwendetes Modell",
  "Models used": "Verwendete Modelle",
  "Selected model": "Ausgewähltes Modell",
  Model: "Modell",
  Thinking: "Denken",
};

export function headerCopy(locale: Locale) {
  const t = (english: string, german: string) => text(locale, english, german);
  return {
    newChat: t("New chat", "Neuer Chat"),
    runDetails: t("Run details", "Laufdetails"),
    openChats: t("Open chats", "Chats öffnen"),
    turnContext: t("Turn context", "Kontext der Anfrage"),
    pendingApprovals: (count: number) =>
      t(`${count} pending approvals`, `${count} ${count === 1 ? "ausstehende Freigabe" : "ausstehende Freigaben"}`),
    choosePool: t("Choose a person or the session pool…", "Person oder Sitzungspool wählen…"),
    moreActions: t("More chat actions", "Weitere Chat-Aktionen"),
    showError: t("Show action error", "Fehler der Aktion anzeigen"),
    actionFailed: t("Action failed", "Aktion fehlgeschlagen"),
    retry: t("Retry", "Erneut versuchen"),
    openTrace: (count: number) =>
      t(`Open execution trace · ${count} events`, `Ausführungsprotokoll öffnen · ${count} ${count === 1 ? "Ereignis" : "Ereignisse"}`),
    executionTrace: t("Execution trace", "Ausführungsprotokoll"),
    trace: t("Trace", "Protokoll"),
    files: t("Files", "Dateien"),
    toggleFiles: (open: boolean) =>
      open ? t("Hide working files", "Arbeitsdateien ausblenden") : t("Open working files", "Arbeitsdateien öffnen"),
    openTranscript: t("Open session transcript", "Sitzungstranskript öffnen"),
    transcript: t("Transcript", "Transkript"),
    openStatistics: t("Open chat statistics", "Chat-Statistik öffnen"),
    usage: t("Usage", "Nutzung"),
    switchTheme: (current: "dark" | "light") =>
      current === "dark" ? t("Switch to light theme", "Zum hellen Design wechseln") : t("Switch to dark theme", "Zum dunklen Design wechseln"),
    export: t("Export", "Exportieren"),
    exportChat: t("Export this chat", "Diesen Chat exportieren"),
    exportPdf: t("Export evidence PDF", "Nachweis-PDF exportieren"),
    exportAnalysis: t("Export analysis JSON", "Analyse-JSON exportieren"),
    handOver: t("Hand over", "Übergeben"),
    handOverChat: t("Hand this chat over", "Diesen Chat übergeben"),
    lessons: t("Lessons", "Erkenntnisse"),
    lessonsFromChat: t("Lessons from this chat", "Erkenntnisse aus diesem Chat"),
  };
}

export type HeaderCopy = ReturnType<typeof headerCopy>;

/** A platform status, also a joined one ("Archived · Done"); an unknown one stays as sent. */
export function headerStatusText(status: string, locale: Locale): string {
  return locale === "de" ? status.split(" · ").map((part) => STATUS_DE[part] ?? part).join(" · ") : status;
}

/** Only the platform's own "Auto" / "Automatic" is translated; the model behind it is a name. */
export function headerRuntimeText(label: string, locale: Locale): string {
  return locale === "de" ? label.replace(/^(?:Automatic|Auto)(?= · |$)/, "Automatisch") : label;
}

export function headerRoleText(label: string, locale: Locale): string {
  return locale === "de" ? label.replace(/^Your role: /, "Ihre Rolle: ").replace(/^Your roles: /, "Ihre Rollen: ") : label;
}

export function headerFacts(facts: RunFact[], locale: Locale): RunFact[] {
  if (locale !== "de") return facts;
  return facts.map((fact) => ({
    ...fact,
    label: FACT_LABEL_DE[fact.label] ?? fact.label,
    value: fact.key === "status"
      ? headerStatusText(fact.value, locale)
      : ["selection", "route", "workflow"].includes(fact.key) ? headerRuntimeText(fact.value, locale) : fact.value,
    title: fact.key === "selection" && fact.title
      ? "Das jetzt für diesen Chat ausgewählte Modell. Die Antworten oben nennen das Modell, von dem sie stammen."
      : fact.title,
  }));
}
