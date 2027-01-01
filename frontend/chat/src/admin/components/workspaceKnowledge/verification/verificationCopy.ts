import { text } from "../../../../i18n/index";
import type { Locale } from "../../../../i18n/index";
import type { VerificationCheckState, VerificationReason, VerificationReview } from "./verificationApi";

function reviewOutcomes(t: (english: string, german: string) => string) {
  const done: Record<VerificationReview["action"], string> = {
    verify: t("Confirmation renewed.", "Bestätigung erneuert."),
    retire: t("Correction retired.", "Korrektur zurückgezogen."),
    claim: t("You are now the reviewer.", "Sie sind jetzt für die Prüfung zuständig."),
  };
  const failed: Record<VerificationReview["action"] | "check", string> = {
    verify: t("The confirmation was not renewed.", "Die Bestätigung wurde nicht erneuert."),
    retire: t("The correction was not retired.", "Die Korrektur wurde nicht zurückgezogen."),
    claim: t("The correction was not claimed.", "Die Korrektur wurde nicht übernommen."),
    check: t("The answer was not checked.", "Die Antwort wurde nicht geprüft."),
  };
  const checks: Record<VerificationCheckState, string> = {
    matched: t("The answer matches the correction.", "Die Antwort stimmt mit der Korrektur überein."),
    contradicted: t("The answer contradicts the correction.", "Die Antwort widerspricht der Korrektur."),
    inconclusive: t("Inconclusive: the check could not decide. Compare the answer yourself.",
      "Nicht eindeutig: Die Prüfung konnte nicht entscheiden. Vergleichen Sie die Antwort selbst."),
  };
  return { done, failed, checks };
}

export function verificationCopy(locale: Locale) {
  const t = (english: string, german: string) => text(locale, english, german);
  const reasons: Record<VerificationReason, string> = {
    changed: t("Source changed", "Quelle geändert"),
    expired: t("Validity expired", "Gültigkeit abgelaufen"),
    current: t("Current", "Aktuell"),
    retired: t("Retired", "Zurückgezogen"),
  };
  const { done, failed, checks } = reviewOutcomes(t);
  return {
    title: t("Verify confirmed corrections", "Bestätigte Korrekturen prüfen"),
    intro: t("Corrections a person confirmed. They are due when their source changed or their validity expired.",
      "Von Personen bestätigte Korrekturen. Sie sind fällig, wenn sich ihre Quelle geändert hat oder ihre Gültigkeit abgelaufen ist."),
    loading: t("Loading corrections…", "Korrekturen werden geladen…"),
    empty: t("No confirmed corrections yet.", "Noch keine bestätigten Korrekturen."),
    refresh: t("Refresh", "Aktualisieren"), more: t("Load more", "Mehr laden"), retry: t("Retry", "Erneut versuchen"),
    reason: (key: VerificationReason) => reasons[key] ?? key,
    status: t("Status", "Status"), statement: t("Statement", "Aussage"), correction: t("Correction", "Korrektur"),
    reviewer: t("Reviewer", "Zuständig"), noReviewer: t("Nobody yet", "Noch niemand"),
    validUntil: t("Valid until", "Gültig bis"), noDate: t("Not set", "Nicht festgelegt"),
    action: t("Action", "Aktion"), review: t("Review", "Prüfen"),
    reviewOf: (quote: string) => t(`Review: ${quote}`, `Prüfen: ${quote}`),

    panelTitle: t("Review correction", "Korrektur prüfen"),
    evidenceLoading: t("Loading the source passages…", "Quellstellen werden geladen…"),
    unavailableHistory: t("Previous passage unavailable. Compare the saved correction with the current passage.",
      "Frühere Passage nicht verfügbar. Vergleiche die Korrektur mit der aktuellen Passage."),
    previous: t("Originally cited passage", "Ursprünglich zitierte Stelle"),
    current: t("Current passage at the same position", "Aktuelle Stelle an derselben Position"),
    noCurrent: t("There is no current passage at this position.", "An dieser Position gibt es keine aktuelle Stelle."),
    cannotVerify: t("Without a current passage the confirmation cannot be renewed.",
      "Ohne aktuelle Stelle kann die Bestätigung nicht erneuert werden."),
    outdated: t("This correction has changed since it was loaded. Refresh the list before you decide.",
      "Diese Korrektur hat sich seit dem Laden geändert. Aktualisieren Sie die Liste, bevor Sie entscheiden."),
    refreshList: t("Close and refresh list", "Schließen und Liste aktualisieren"),
    claim: t("Claim for myself", "Selbst übernehmen"),

    renewTitle: t("Renew confirmation", "Bestätigung erneuern"),
    renewConfirm: t("I have read the current passage and confirm that it supports the correction.",
      "Ich habe die aktuelle Stelle gelesen und bestätige, dass sie die Korrektur stützt."),
    renew: t("Renew", "Erneuern"),
    futureDate: t("Choose a date in the future.", "Wählen Sie ein Datum in der Zukunft."),

    retire: t("Retire", "Zurückziehen"),
    retireTitle: t("Retire this correction?", "Diese Korrektur zurückziehen?"),
    retireBody: t("It then no longer counts as a confirmed correction.", "Sie gilt dann nicht mehr als bestätigte Korrektur."),
    retireConfirm: t("Retire correction", "Korrektur zurückziehen"),

    checkTitle: t("Regression check", "Regressionsprüfung"),
    checkHint: t("Paste a new answer to compare it with the correction. You can repeat this at any time.",
      "Fügen Sie eine neue Antwort ein, um sie mit der Korrektur zu vergleichen. Das können Sie jederzeit wiederholen."),
    answer: t("Answer to check", "Zu prüfende Antwort"),
    check: t("Check answer", "Antwort prüfen"), checking: t("Checking…", "Wird geprüft…"),
    done: (action: VerificationReview["action"]) => done[action],
    failed: (action: VerificationReview["action"] | "check", problem: string) => `${failed[action]} ${problem}`,
    checkResult: (state: VerificationCheckState) => checks[state] ?? state,
  };
}
