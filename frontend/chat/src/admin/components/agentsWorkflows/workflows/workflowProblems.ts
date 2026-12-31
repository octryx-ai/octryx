// What went wrong on the Workflows pages, kept as a value so an open message follows the language.
import { text, type Locale } from "../../../../i18n/index";

export type WorkflowAction = "load" | "loadChecks" | "create" | "switchOn" | "switchOff";

export type WorkflowProblem = { action: WorkflowAction; error: unknown; flowId?: string; name?: string };

type Refusal = { status?: unknown; code?: unknown; name?: unknown; message?: unknown };

function headline(locale: Locale, { action, name = "" }: WorkflowProblem): string {
  switch (action) {
    case "load":
      return text(locale, "The workflows could not be loaded.", "Die Workflows konnten nicht geladen werden.");
    case "loadChecks":
      return text(locale, "The check results could not be loaded.", "Die Prüfergebnisse konnten nicht geladen werden.");
    case "create":
      return text(locale, "The new workflow could not be made.", "Der neue Workflow konnte nicht angelegt werden.");
    case "switchOn":
      return text(locale, `${name} could not be switched on.`, `${name} konnte nicht eingeschaltet werden.`);
    case "switchOff":
      return text(locale, `${name} could not be switched off.`, `${name} konnte nicht ausgeschaltet werden.`);
  }
}

function reason(locale: Locale, { action, error }: WorkflowProblem): string {
  const { status, code, name, message } = (error ?? {}) as Refusal;
  if (code === "flow_archived") {
    return text(locale, "An archived workflow cannot be switched on or off.",
      "Ein archivierter Workflow kann nicht ein- oder ausgeschaltet werden.");
  }
  if (code === "timeout") {
    return text(locale, "The server did not answer in time. Try again.",
      "Der Server hat nicht rechtzeitig geantwortet. Versuchen Sie es erneut.");
  }
  if (status === 401) {
    return text(locale, "Your session has ended. Sign in again.", "Ihre Sitzung ist abgelaufen. Melden Sie sich erneut an.");
  }
  if (status === 403) {
    return text(locale, "Your account has no permission for this. Ask a platform admin.",
      "Ihr Konto hat dafür keine Berechtigung. Wenden Sie sich an die Plattform-Administration.");
  }
  if (status === 404 && (action === "switchOn" || action === "switchOff")) {
    return text(locale, "It no longer exists. Reload the page.", "Er existiert nicht mehr. Laden Sie die Seite neu.");
  }
  if (status === 502 || status === 503 || status === 504) {
    return text(locale, "The server is busy or restarting. Try again in a moment.",
      "Der Server ist ausgelastet oder startet neu. Versuchen Sie es gleich erneut.");
  }
  // fetch rejects with a TypeError when no answer arrived at all.
  if (status === undefined && name === "TypeError") {
    return text(locale, "The server cannot be reached. Check your connection.",
      "Der Server ist nicht erreichbar. Prüfen Sie Ihre Verbindung.");
  }
  const detail = typeof message === "string" ? message.trim() : "";
  if (!detail) return text(locale, "Try again.", "Versuchen Sie es erneut.");
  return text(locale, detail, `Meldung des Servers: ${detail}`);
}

export function workflowProblemText(locale: Locale, problem: WorkflowProblem): string {
  return `${headline(locale, problem)} ${reason(locale, problem)}`;
}
