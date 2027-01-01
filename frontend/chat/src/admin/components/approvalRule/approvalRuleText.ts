import { text as t, type Locale } from "../../../i18n/index";
import type { ApprovalRuleValue } from "./approvalRule";

// The words of the approval rule page. The server names the options in English; German names them by value.

const GERMAN_LABEL: Record<ApprovalRuleValue, string> = {
  four_eyes: "Vier-Augen-Prinzip (ein zweiter Admin gibt frei)",
  single_admin: "Ein einzelner Admin darf eigene Änderungen freigeben",
};

export const approvalRuleLabel = (value: ApprovalRuleValue, serverLabel: string, locale: Locale) =>
  t(locale, serverLabel, GERMAN_LABEL[value]);

export function approvalRuleHint(value: ApprovalRuleValue, locale: Locale): string {
  return value === "four_eyes"
    ? t(locale, "Every governed change (policies, skills, prompts, routing rules) is published only after another admin approved it.",
      "Jede freigabepflichtige Änderung (Richtlinien, Skills, Prompts, Routing-Regeln) wird erst veröffentlicht, wenn ein anderer Admin sie freigegeben hat.")
    : t(locale, "For installations with one admin: you approve and publish your own changes in one step. Each self-approval is recorded in the audit log.",
      "Für Installationen mit nur einem Admin: Sie geben Ihre eigenen Änderungen in einem Schritt frei und veröffentlichen sie. Jede Selbstfreigabe wird im Audit-Log festgehalten.");
}

export function approvalRuleErrorText(error: unknown, action: "load" | "save", locale: Locale): string {
  const record = error && typeof error === "object" ? (error as { status?: unknown; message?: unknown }) : null;
  if (record?.status === 401 || record?.status === 403) {
    return t(locale, "Only platform admins can change the approval rule.", "Nur Plattform-Admins können die Freigaberegel ändern.");
  }
  const reason = typeof record?.message === "string" && record.message
    ? record.message : t(locale, "the request failed", "die Anfrage ist fehlgeschlagen");
  return action === "load"
    ? t(locale, `The approval rule could not be loaded: ${reason}.`, `Die Freigaberegel konnte nicht geladen werden: ${reason}.`)
    : t(locale, `The approval rule could not be saved: ${reason}.`, `Die Freigaberegel konnte nicht gespeichert werden: ${reason}.`);
}
