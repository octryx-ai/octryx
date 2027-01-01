import { accountCloud } from "../../providers/workSources";
// The words of the linked accounts panel in both languages. Problems and notices are kept as values, so an open
// message follows the language. Platform names are the server's and stay as sent; its fixed descriptions and check
// details are translated by their English sentence, any other one stays as sent.
import { text, type Locale } from "../../i18n/index";
import { providerFacts } from "../../providers/installedFacts";
import {
  identifierLabel, linkedAccountErrorText, verificationBadge,
  type IdentifierKind, type LinkedAccount, type LinkedAccountRequestError,
} from "./linkedAccountsModel";

export type AccountProblem =
  | { kind: "unreadable" }
  | { kind: "email_workspace" }
  | { kind: "verify_workspace" }
  | { kind: "refused"; error: unknown };

export type AccountNotice = { kind: "found" | "saved" | "verified" | "unknown" | "unlinked"; label: string };

const GERMAN_REASONS: Record<string, string> = {
  not_your_account: "Sie können nur Ihre eigenen verknüpften Konten ändern.",
  invalid_account_id: "Das ist keine Atlassian-Konto-ID.",
  invalid_username: "Ein Benutzername enthält keine Leerzeichen oder Schrägstriche.",
  workspace_required: "Wählen Sie den Arbeitsbereich, dessen Verbindung das Konto prüft.",
  project_not_found: "Dieser Arbeitsbereich existiert nicht, oder Sie sind dort nicht Mitglied.",
  needs_configuration: "Dieser Arbeitsbereich hat keine Verbindung, die dieses Konto prüfen kann.",
  not_verifiable: "Die Verbindung dieser Plattform bietet keine Kontosuche; das Konto wird wie eingegeben verwendet.",
  account_not_found: "Kein einzelnes Atlassian-Konto zeigt diese E-Mail-Adresse.",
  not_linked: "Verknüpfen Sie das Konto, bevor Sie es prüfen.",
};

function germanErrorText(error: unknown): string {
  const failure = error as Partial<LinkedAccountRequestError> | null;
  // The server names the missing connection; that detail says more than the general sentence.
  if (failure?.code === "needs_configuration" && failure.detail) return failure.detail;
  return (failure?.code && GERMAN_REASONS[failure.code]) || "Das verknüpfte Konto konnte nicht gespeichert werden.";
}

export function accountProblemText(locale: Locale, problem: AccountProblem): string {
  switch (problem.kind) {
    case "unreadable":
      return text(locale, "The server's answer was not a list of linked accounts.",
        "Die Antwort des Servers war keine Liste verknüpfter Konten.");
    case "email_workspace":
      return text(locale, `Choose the Workspace whose ${accountCloud} connection finds the account.`,
        `Wählen Sie den Arbeitsbereich, dessen ${accountCloud}-Verbindung das Konto findet.`);
    case "verify_workspace":
      return text(locale, "Choose the Workspace whose connection checks the account.",
        "Wählen Sie den Arbeitsbereich, dessen Verbindung das Konto prüft.");
    case "refused":
      return locale === "de" ? germanErrorText(problem.error) : linkedAccountErrorText(problem.error);
  }
}

export function accountNoticeText(locale: Locale, { kind, label }: AccountNotice): string {
  switch (kind) {
    case "found":
      return text(locale, `${label} account found and linked.`, `Konto für ${label} gefunden und verknüpft.`);
    case "saved":
      return text(locale, `${label} account saved.`, `Konto für ${label} gespeichert.`);
    case "verified":
      return text(locale, `${label} account verified.`, `Konto für ${label} bestätigt.`);
    case "unknown":
      return text(locale, `The Workspace's connection does not know this ${label} account.`,
        `Die Verbindung des Arbeitsbereichs kennt dieses Konto für ${label} nicht.`);
    case "unlinked":
      return text(locale, `${label} account unlinked.`, `Verknüpfung mit dem Konto für ${label} aufgehoben.`);
  }
}

// backend services/linked_accounts/contract.py; the German text of a description comes with its provider pack.
export function platformDescriptionText(locale: Locale, description: string): string {
  const known = providerFacts.flatMap((facts) => facts.accounts ?? []).find((item) => item.description === description);
  return text(locale, description, known?.german ?? description);
}

// backend services/linked_accounts/verification.py
export function verificationDetailText(locale: Locale, detail: string): string {
  return text(locale, detail, detail
    .replace(/^(.+) knows this account$/, "$1 kennt dieses Konto")
    .replace(/^the Workspace's connection \((.+)\) does not know this account$/,
      "Die Verbindung des Arbeitsbereichs ($1) kennt dieses Konto nicht"));
}

export function identifierText(locale: Locale, kind: IdentifierKind): string {
  return text(locale, identifierLabel(kind), kind === "account_id" ? "Konto-ID" : "Benutzername");
}

export function verificationText(locale: Locale, account: LinkedAccount): string {
  const german = { verified: "Bestätigt", failed: "Nicht gefunden", unverified: "Nicht bestätigt" };
  return text(locale, verificationBadge(account).label, german[account.verificationStatus]);
}
