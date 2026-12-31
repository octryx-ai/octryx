// Plain words for the prompt catalog's coded refusals, in both languages: a refusal already on screen follows a
// language switch. A server message without a known code is shown as sent.
import { text as t, type Locale } from "../../../i18n/index";
import { RegistryApiError } from "../governedRegistry/registryApi";
import { describeRefusal, type Refusal } from "../governedRegistry/registryRefusals";

type Words = [english: string, german: string];

const TEXT: Record<string, Words> = {
  prompt_key_not_found: ["This prompt key is not registered in the catalog.", "Dieser Prompt-Schlüssel ist im Katalog nicht vorhanden."],
  prompt_version_not_found: ["This version does not exist.", "Diese Version gibt es nicht."],
  prompt_version_not_draft: ["Only a draft can be submitted for review; this version is no longer a draft.",
    "Nur ein Entwurf kann zur Prüfung eingereicht werden. Diese Version ist kein Entwurf mehr."],
  prompt_version_retired: ["This version is already retired.", "Diese Version ist bereits zurückgezogen."],
  prompt_review_required: ["Every System prompt text needs a four-eyes review: submit the draft before publishing.",
    "Jeder System-Prompt-Text braucht eine Vier-Augen-Prüfung: Reichen Sie den Entwurf vor dem Veröffentlichen ein."],
  prompt_already_shipped: ["This text already is the shipped text.", "Dieser Text ist bereits der mitgelieferte Text."],
  prompt_scope_not_found: ["The Workspace or agent definition of this scope does not exist.",
    "Den Workspace oder die Agentendefinition dieses Geltungsbereichs gibt es nicht."],
  prompt_scope_forbidden: ["You may not write texts for this scope: global texts need a platform admin, Workspace texts an owner or admin of that Workspace, workflow texts the workflow's creator or an admin.",
    "Sie dürfen für diesen Geltungsbereich keine Texte schreiben. Globale Texte ändert die Plattform-Administration, Workspace-Texte eine Person mit Eigentümer- oder Admin-Rolle im Workspace, Workflow-Texte die Person, die den Workflow erstellt hat, oder die Administration."],
  prompt_workflow_not_found: ["No workflow with this key exists, so it cannot have its own texts.",
    "Es gibt keinen Workflow mit diesem Schlüssel, also auch keine eigenen Texte dafür."],
  prompt_scope_invalid: ["The scope is invalid: global takes no id, a workflow or Workspace needs one.",
    "Der Geltungsbereich ist ungültig: Global hat keine ID, ein Workflow oder Workspace braucht eine."],
  governance_approval_required: ["Publishing needs an approved four-eyes approval for exactly this version.",
    "Zum Veröffentlichen ist eine erteilte Vier-Augen-Freigabe für genau diese Version nötig."],
  self_approval_not_allowed: ["The approval rule does not allow approving your own change: another person who may change this scope approves it.",
    "Nach der Freigaberegel dürfen Sie Ihre eigene Änderung nicht freigeben. Das übernimmt eine andere Person mit Änderungsrecht für diesen Geltungsbereich."],
  http_403: ["You may not see or change these texts. Ask a platform admin, or an owner of your Workspace or workflow.",
    "Sie dürfen diese Texte nicht sehen oder ändern. Wenden Sie sich an die Plattform-Administration oder an die Verantwortlichen Ihres Workspace oder Workflows."],
};

// prompt_scope_forbidden carries the scope it refused: say who may write there.
const FORBIDDEN_TEXT: Record<string, Words> = {
  global: ["Only a platform admin may change the global text. Write it for your Workspace or workflow instead.",
    "Den globalen Text darf nur die Plattform-Administration ändern. Schreiben Sie ihn stattdessen für Ihren Workspace oder Workflow."],
  workspace: ["Only an owner or admin of this Workspace may change its texts.",
    "Diese Texte dürfen nur Personen mit Eigentümer- oder Admin-Rolle in diesem Workspace ändern."],
  workflow: ["Only the workflow's creator or a platform admin may change its texts.",
    "Diese Texte darf nur ändern, wer den Workflow erstellt hat, oder die Plattform-Administration."],
};

const REASON_TEXT: Record<string, Words> = {
  placeholder_unknown: ["The body uses placeholders this key does not declare", "Der Text verwendet Platzhalter, die für diesen Schlüssel nicht vorgesehen sind"],
  placeholder_unbound: ["The body uses a placeholder the call site does not supply", "Der Text verwendet einen Platzhalter, für den beim Aufruf kein Wert vorliegt"],
  body_empty: ["The body is empty", "Der Text ist leer"],
  body_too_long: ["The body is longer than the catalog allows", "Der Text ist länger, als der Katalog erlaubt"],
  unknown_key: ["The key is not registered", "Der Schlüssel ist nicht vorhanden"],
};

// German for the codes whose English text comes from the shared registry refusals.
const SHARED_GERMAN: Record<string, string> = {
  governance_approval_refused: "Die Freigabe erlaubt das Veröffentlichen nicht. Prüfen Sie den Status der Freigabe.",
  request_invalid: "Die Anfrage wurde als fehlerhaft abgelehnt.",
  http_401: "Ihre Sitzung ist abgelaufen. Melden Sie sich erneut an.",
  http_404: "Nicht gefunden.",
};

// `german` is missing when the text is the server's own message.
export type PromptRefusal = Refusal & { names: string[]; german?: string };

export function promptRefusalText(refusal: PromptRefusal, locale: Locale): string {
  return t(locale, refusal.text, refusal.german ?? refusal.text);
}

function templateRefusalWords(reason: string, names: string[]): Words {
  const [english, german] = REASON_TEXT[reason]
    ?? [`The template was refused (${reason || "no reason"})`, `Der Text wurde abgelehnt (${reason || "ohne Begründung"})`];
  const end = names.length ? `: ${names.join(", ")}.` : ".";
  return [`${english}${end}`, `${german}${end}`];
}

// The transport's own words for an answer without a message; anything else is the server's text.
function sharedGerman(error: unknown, code: string): string | undefined {
  if (error instanceof RegistryApiError && error.message === `Request failed (${error.status})` && !SHARED_GERMAN[code]) {
    return `Anfrage fehlgeschlagen (${error.status})`;
  }
  return SHARED_GERMAN[code];
}

export function describePromptRefusal(error: unknown): PromptRefusal {
  const base = describeRefusal(error);
  const facts = error instanceof RegistryApiError ? error.facts : {};
  const names = Array.isArray(facts.names) ? facts.names.map(String) : [];
  if (base.code === "prompt_template_unavailable") {
    const [text, german] = templateRefusalWords(String(facts.reason ?? ""), names);
    return { code: base.code, text, german, names };
  }
  const forbidden = base.code === "prompt_scope_forbidden" ? FORBIDDEN_TEXT[String(facts.scope_type ?? "")] : undefined;
  const words = forbidden ?? TEXT[base.code];
  return words
    ? { ...base, text: words[0], german: words[1], names }
    : { ...base, german: sharedGerman(error, base.code), names };
}
