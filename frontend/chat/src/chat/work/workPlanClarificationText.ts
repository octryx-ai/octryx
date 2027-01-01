// German wording of the answer form; English comes from workPlanClarificationModel.ts.
import type { Locale } from "../../i18n/index";
import {
  clarificationErrorText, MAX_ANSWER_CHARS, MAX_ANSWERS, type ClarificationDraftCheck,
} from "./workPlanClarificationModel";

const REFUSALS_DE = new Map<string, string>([
  ["stale_plan_version", "Diese Version ist nicht mehr die neueste. Ihre Antworten bleiben erhalten; laden Sie neu und beantworten Sie die neueste Version."],
  ["plan_not_open", "Diese Version wurde entschieden oder ersetzt. Ihre Antworten bleiben erhalten; beantworten Sie die neueste offene Version."],
  ["plan_changed_during_generation", "Diese Version hat sich geändert, während der überarbeitete Plan erstellt wurde. Nichts wurde gespeichert und Ihre Antworten bleiben erhalten."],
  ["plan_version_conflict", "Gleichzeitig wurde eine andere Version gespeichert. Nichts wurde gespeichert und Ihre Antworten bleiben erhalten."],
  ["plan_generation_unavailable", "Kein Modell hat einen überarbeiteten Plan geliefert. Nichts wurde gespeichert und Ihre Antworten bleiben erhalten."],
]);

const MESSAGES_DE = new Map<string, string>([
  ["Another change is still in progress", "Eine andere Änderung läuft noch"],
  ["The revised plan was not created", "Der überarbeitete Plan wurde nicht erstellt"],
]);

/** Why the answers were refused. An unknown server message is shown as it came, with the same closing sentence. */
export function clarificationProblemText(locale: Locale, message: string): string {
  if (locale !== "de") return clarificationErrorText(message);
  const clean = message.trim();
  const coded = /^([a-z_]+): (.*)$/s.exec(clean);
  const known = coded ? REFUSALS_DE.get(coded[1]) : undefined;
  if (known) return known;
  const own = (coded ? coded[2] : clean).replace(/[.!?]+$/, "");
  return `${MESSAGES_DE.get(own) ?? (own || "Der überarbeitete Plan wurde nicht erstellt")}. Ihre Antworten bleiben erhalten.`;
}

export function answerProblemText(locale: Locale, check: ClarificationDraftCheck, index: number): string {
  const english = check.errors[index] ?? "";
  if (!english || locale !== "de") return english;
  const length = check.answers.find((entry) => entry.question_index === index)?.answer.length ?? 0;
  return `Kürzen Sie diese Antwort auf ${MAX_ANSWER_CHARS} Zeichen (jetzt ${length}).`;
}

export function answersTotalProblemText(locale: Locale, check: ClarificationDraftCheck): string {
  if (!check.totalError || locale !== "de") return check.totalError ?? "";
  const count = check.answers.length;
  return `Höchstens ${MAX_ANSWERS} Antworten können auf einmal gesendet werden (jetzt ${count}). Leeren Sie hier ${count - MAX_ANSWERS} `
    + "davon; die überarbeitete Version lässt diese Fragen offen.";
}
