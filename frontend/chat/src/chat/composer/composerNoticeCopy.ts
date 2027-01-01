// English and German text of the notices above the composer. A text the server sent is shown as received.
import { text, type Locale } from "../../i18n/index";
import { EMPTY_REASON_EN, TRUSTED_BADGE, type RoleChatNotice } from "../roles/myRoleModel";

export function noticeCopy(locale: Locale) {
  const t = (english: string, german: string) => text(locale, english, german);
  return {
    trustedBadge: t(TRUSTED_BADGE, "Vertrauenswürdig · keine Planbestätigung"),
    noTools: (workspace: string) => t(
      `No tools in ${workspace || "this Workspace"}`,
      `Keine Tools in ${workspace || "diesem Arbeitsbereich"}`,
    ),
    keepChatting: t(
      "You can keep chatting; answers come without tools.",
      "Der Chat ist weiterhin nutzbar; Antworten kommen ohne Tools.",
    ),
    writePlan: t("Write plan", "Schreibplan"),
    agentNotSelected: t("Agent not selected", "Agent nicht ausgewählt"),
    openAgents: t("Open Agents", "Agenten öffnen"),
    editing: t("Editing", "Bearbeitung"),
    editingText: t(
      "Sending now will rerun this thread from that point and discard later turns.",
      "Beim Senden läuft dieser Chat ab dieser Stelle neu; spätere Antworten werden verworfen.",
    ),
    cancel: t("Cancel", "Abbrechen"),
    resume: t("Resume", "Fortsetzung"),
    draftCreated: t("Draft created", "Entwurf erstellt"),
    draftReady: t("is ready for follow-up.", "ist zur Weiterbearbeitung bereit."),
    open: t("Open", "Öffnen"),
    dismiss: t("Dismiss", "Ausblenden"),
  };
}

export function roleNoticeText(notice: RoleChatNotice, locale: Locale): string {
  if (notice.kind === "trusted") {
    return text(locale, notice.text,
      `Vertrauenswürdige Rolle${notice.roles ? ` (${notice.roles})` : ""}: Schreibvorgänge aus dem Chat laufen ohne Planbestätigung.`);
  }
  return notice.text === EMPTY_REASON_EN
    ? text(locale, notice.text,
      "Ohne Rolle in diesem Arbeitsbereich sind keine Tools verfügbar. Ein Admin des Arbeitsbereichs kann eine Rolle zuweisen (Arbeitsbereich › Rollen).")
    : notice.text;
}

export function roleNoticeHint(notice: Extract<RoleChatNotice, { kind: "empty" }>, locale: Locale): string {
  return text(locale, notice.hint,
    `Rollen zuweisen kann: ein Admin von ${notice.workspace || "diesem Arbeitsbereich"}.`);
}

// "Write plan confirmed · 2 writes · scope A, B +1": the scope names stay as they are.
export function planNoticeText(notice: string, locale: Locale): string {
  const english = notice.replace(/^Write plan /, "");
  const parts = /^confirmed · (\d+) writes?(?: · scope ([\s\S]*))?$/.exec(english);
  if (!parts) return english;
  const writes = `${parts[1]} ${parts[1] === "1" ? "Schreibvorgang" : "Schreibvorgänge"}`;
  return text(locale, english, ["bestätigt", writes, parts[2] ? `Umfang ${parts[2]}` : ""].filter(Boolean).join(" · "));
}

export function resumeNoticeText(resumeState: string | null | undefined, isRunning: boolean, locale: Locale): string | null {
  if (!isRunning) return null;
  switch (String(resumeState || "").trim().toLowerCase()) {
    case "approval_approved":
      return text(locale,
        "This thread is resuming after approval. The current turn is continuing from the approved step.",
        "Dieser Chat läuft nach der Freigabe weiter. Die aktuelle Antwort wird ab dem freigegebenen Schritt fortgesetzt.");
    case "approval_rejected":
      return text(locale,
        "This thread is resuming after rejection. The rejected action will be avoided while the agent continues with a safer path.",
        "Dieser Chat läuft nach der Ablehnung weiter. Der Agent vermeidet die abgelehnte Aktion und nimmt einen sichereren Weg.");
    default:
      return null;
  }
}
