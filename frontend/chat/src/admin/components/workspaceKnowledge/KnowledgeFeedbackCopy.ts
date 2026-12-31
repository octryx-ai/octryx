import { text } from "../../../i18n/index";
import type { Locale } from "../../../i18n/index";
import type { FeedbackAspect } from "./feedbackApi";

export function feedbackCopy(locale: Locale) {
  const t = (english: string, german: string) => text(locale, english, german);
  const aspects: Record<FeedbackAspect, string> = {
    correctness: t("Correctness", "Richtigkeit"),
    sources: t("Sources", "Quellen"),
    completeness: t("Completeness", "Vollständigkeit"),
    clarity: t("Clarity", "Verständlichkeit"),
    tool_use: t("Tool use", "Werkzeugnutzung"),
    speed: t("Speed", "Geschwindigkeit"),
  };
  return {
    intro: t("Answer feedback: people rate answers good or bad and say why. It is kept in this Workspace's memory and never "
      + "injected into prompts; the agent recalls it only when asked for answer feedback.",
    "Antwort-Feedback: Personen bewerten Antworten als gut oder schlecht und sagen, warum. Es bleibt im Gedächtnis dieses "
      + "Workspace und wird nie in Prompts eingefügt; der Agent ruft es nur ab, wenn nach Antwort-Feedback gefragt wird."),
    loading: t("Loading answer feedback…", "Antwort-Feedback wird geladen…"),
    empty: t("No answer feedback yet.", "Noch kein Antwort-Feedback."),
    emptyFiltered: t("No answer feedback matches these filters.", "Kein Antwort-Feedback passt zu diesen Filtern."),
    clear: t("Clear filters", "Filter zurücksetzen"),
    refresh: t("Refresh", "Aktualisieren"),
    aspect: (key: FeedbackAspect) => aspects[key] ?? key,
    rating: t("Rating", "Bewertung"), aspectLabel: t("Aspect", "Aspekt"), workflow: t("Workflow", "Workflow"),
    allRatings: t("All ratings", "Alle Bewertungen"), allAspects: t("All aspects", "Alle Aspekte"), allWorkflows: t("All workflows", "Alle Workflows"),
    good: t("Good", "Gut"), bad: t("Bad", "Schlecht"),
    liked: t("Liked", "Gefallen"), disliked: t("Not liked", "Nicht gefallen"),
    byWorkflow: t("Ratings by workflow", "Bewertungen nach Workflow"),
    byAspect: t("Ratings by aspect", "Bewertungen nach Aspekt"),
    items: t("Answer feedback", "Antwort-Feedback"),
    all: (total: number) => t(`All (${total})`, `Alle (${total})`),
    noWorkflow: t("(no workflow)", "(kein Workflow)"),
    feedback: t("Feedback", "Feedback"), aspects: t("Aspects", "Aspekte"), answer: t("Answer", "Antwort"),
    forgotten: t("Forgotten: the texts were erased.", "Vergessen: Die Texte wurden gelöscht."),
    goodText: t("Good:", "Gut:"), badText: t("Not good:", "Nicht gut:"), noText: t("No text", "Kein Text"),
    openSession: t("Open session", "Sitzung öffnen"),
    message: (id: string) => t(`Message ${id}`, `Nachricht ${id}`),
  };
}
