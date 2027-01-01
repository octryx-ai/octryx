// Knowledge › Sources: whether the Workspace enforces source permissions (`knowledge_source_acl.enforce`, backend
// `GET|PUT …/knowledge/source-acl`). Off, a source still runs, but every item restricted by grant is held back;
// on, those items are indexed for the members their source admits. Only a platform admin reads or changes it; a change
// needs a reason, is audited, and each source's next sync picks the items up. Pure: no React.
import { text, type Locale } from "../../../../i18n/index";

export type SourceAcl = {
  enforce: boolean;
  // Items the sources currently hold back for their restriction: an upper bound of what turning it on lets in.
  heldBack: number;
};

export type SourceAclPreview = {
  // What the preview asked for, and whether that is a change at all.
  requested: boolean;
  changed: boolean;
  // Held-back items that turning it on would let in (0 for turning it off).
  released: number;
};

const record = (value: unknown): Record<string, unknown> =>
  value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : {};
const count = (value: unknown) => (typeof value === "number" && Number.isFinite(value) && value > 0 ? Math.floor(value) : 0);
const items = (n: number) => `${n} item${n === 1 ? "" : "s"}`;
const germanItems = (n: number) => `${n} ${n === 1 ? "Eintrag" : "Einträge"}`;

/** The switch as the server answers it; null when the answer is not one. */
export function sourceAclOf(answer: unknown): SourceAcl | null {
  const given = record(answer);
  if (typeof given.enforce !== "boolean") return null;
  return { enforce: given.enforce, heldBack: count(given.withheld_restricted_items) };
}

/** The dry run's answer (`PUT … {dry_run: true}`): the server keeps `enforce` as it is and says what would change. */
export function sourceAclPreviewOf(answer: unknown): SourceAclPreview | null {
  const given = record(answer);
  if (typeof given.requested !== "boolean") return null;
  return { requested: given.requested, changed: given.changed === true, released: count(given.released_when_enabled) };
}

/** The request body. The reason is required by the server (422 when blank) and recorded with the change. */
export function sourceAclBody(enforce: boolean, reason: string, dryRun: boolean): { enforce: boolean; reason: string; dry_run: boolean } {
  return { enforce, reason: reason.trim(), dry_run: dryRun };
}

export const sourceAclTitle = (locale: Locale = "en") => text(locale, "Enforce source permissions in this Workspace",
  "Quellberechtigungen in diesem Workspace durchsetzen");

export const sourceAclAction = (target: boolean, locale: Locale = "en") => target
  ? text(locale, "Turn on", "Einschalten") : text(locale, "Turn off", "Ausschalten");

/** The status lines of the switch: on or off, how many items are held back, and the note on that count. */
export function sourceAclSummary(acl: SourceAcl, locale: Locale = "en"): { label: string; heldBack: string; note: string | null } {
  const one = acl.heldBack === 1;
  if (acl.enforce) {
    return {
      label: text(locale, "On", "Ein"),
      // Until each source's next sync, the items held back before the switch are still counted.
      heldBack: acl.heldBack
        ? text(locale, `${items(acl.heldBack)} ${one ? "is" : "are"} still held back. Each source's next sync picks them up.`,
          `${germanItems(acl.heldBack)} ${one ? "wird" : "werden"} noch zurückgehalten. Die nächste Synchronisierung jeder Quelle übernimmt sie.`)
        : text(locale, "Restricted items are indexed for the members their source admits.",
          "Eingeschränkte Einträge werden für die Mitglieder indexiert, die ihre Quelle zulässt."),
      note: acl.heldBack ? text(locale, "An item whose restriction its source cannot resolve stays held back.",
        "Ein Eintrag, dessen Einschränkung die Quelle nicht auflösen kann, bleibt zurückgehalten.") : null,
    };
  }
  return {
    label: text(locale, "Off", "Aus"),
    heldBack: acl.heldBack
      ? text(locale, `Up to ${items(acl.heldBack)} ${one ? "is" : "are"} held back.`,
        `Bis zu ${germanItems(acl.heldBack)} ${one ? "wird" : "werden"} zurückgehalten.`)
      : text(locale, "No item is held back right now.", "Derzeit wird kein Eintrag zurückgehalten."),
    note: acl.heldBack ? text(locale, "This is an upper bound: an item whose restriction its source cannot resolve stays "
      + "held back after the switch.",
    "Das ist eine Obergrenze: Ein Eintrag, dessen Einschränkung die Quelle nicht auflösen kann, "
      + "bleibt auch nach dem Einschalten zurückgehalten.") : null,
  };
}

/** What a preview says would happen, in words. */
export function sourceAclPreviewText(preview: SourceAclPreview, locale: Locale = "en"): string {
  if (!preview.changed) {
    return text(locale, `Nothing would change: source permissions are already ${preview.requested ? "on" : "off"}.`,
      `Es würde sich nichts ändern: Quellberechtigungen sind bereits ${preview.requested ? "eingeschaltet" : "ausgeschaltet"}.`);
  }
  if (!preview.requested) {
    return text(locale, "Turning it off holds restricted items back again: each source's next sync removes those already indexed from Knowledge.",
      "Nach dem Ausschalten werden eingeschränkte Einträge wieder zurückgehalten: Die nächste Synchronisierung jeder Quelle entfernt bereits indexierte aus dem Wissen.");
  }
  return preview.released
    ? text(locale, `Turning it on lets up to ${items(preview.released)} in. Each source's next sync picks them up, readable only by the members their source admits.`,
      `Das Einschalten lässt bis zu ${germanItems(preview.released)} zu. Die nächste Synchronisierung jeder Quelle übernimmt sie, lesbar nur für die Mitglieder, die ihre Quelle zulässt.`)
    : text(locale, "Turning it on lets no held-back item in right now. Restricted items of later syncs are indexed for the members their source admits.",
      "Das Einschalten lässt derzeit keinen zurückgehaltenen Eintrag zu. Eingeschränkte Einträge späterer Synchronisierungen werden für die Mitglieder indexiert, die ihre Quelle zulässt.");
}

export type SourceAclPanelView = {
  target: boolean;
  actionLabel: string;
  reasonMissing: boolean;
  previewEnabled: boolean;
  confirmEnabled: boolean;
  // Why the change button waits, when it does.
  waiting: string | null;
  previewText: string | null;
};

/** The change panel: it always offers the other state; Preview needs a reason, the change a preview of that state. */
export function sourceAclPanelView({ acl, reason, preview, busy, locale = "en" }: {
  acl: SourceAcl; reason: string; preview: SourceAclPreview | null; busy: boolean; locale?: Locale;
}): SourceAclPanelView {
  const target = !acl.enforce;
  const reasonMissing = !reason.trim();
  const previewed = preview !== null && preview.requested === target;
  const confirmEnabled = !busy && !reasonMissing && previewed && preview.changed;
  return {
    target,
    actionLabel: sourceAclAction(target, locale),
    reasonMissing,
    previewEnabled: !busy && !reasonMissing,
    confirmEnabled,
    waiting: confirmEnabled || busy ? null
      : reasonMissing ? text(locale, "Enter a reason to continue.", "Geben Sie eine Begründung ein, um fortzufahren.")
        : previewed ? null : text(locale, "Run the preview first.", "Führen Sie zuerst die Vorschau aus."),
    previewText: previewed ? sourceAclPreviewText(preview, locale) : null,
  };
}

/** The message after the change. */
export function sourceAclDoneText(enforce: boolean, locale: Locale = "en"): string {
  return enforce
    ? text(locale, "Source permissions are on. Each source's next sync picks up the held-back items.",
      "Quellberechtigungen sind eingeschaltet. Die nächste Synchronisierung jeder Quelle übernimmt die zurückgehaltenen Einträge.")
    : text(locale, "Source permissions are off. Each source's next sync holds restricted items back again.",
      "Quellberechtigungen sind ausgeschaltet. Die nächste Synchronisierung jeder Quelle hält eingeschränkte Einträge wieder zurück.");
}

export const sourceAclUnreadable = (locale: Locale = "en") => text(locale, "The server's answer could not be read. Try again.",
  "Die Antwort des Servers konnte nicht gelesen werden. Versuchen Sie es erneut.");

/** Every refusal of the switch in words (422 blank reason, 403 not a platform admin, 404 Workspace not reachable). */
export function sourceAclRefusal(error: unknown, locale: Locale = "en"): string {
  const failure = (error && typeof error === "object" ? error : {}) as { status?: number; reason?: string | null; message?: string };
  const status = failure.status ?? 0;
  if (failure.reason === "source_acl_enforce_admin_only" || status === 403) {
    return text(locale, "Only a platform admin can change whether this Workspace enforces source permissions.",
      "Nur ein Plattform-Admin kann ändern, ob dieser Workspace Quellberechtigungen durchsetzt.");
  }
  if (status === 422) {
    return text(locale, "Enter a reason. It is recorded in the audit log with the change.",
      "Geben Sie eine Begründung ein. Sie wird mit der Änderung im Prüfprotokoll festgehalten.");
  }
  if (status === 401) return text(locale, "Your session ended. Sign in again.", "Ihre Sitzung ist beendet. Melden Sie sich erneut an.");
  if (status === 404) {
    return text(locale, "This Workspace is not available to you. A platform admin needs a role in it to change this.",
      "Dieser Workspace ist für Sie nicht verfügbar. Ein Plattform-Admin braucht darin eine Rolle, um dies zu ändern.");
  }
  if (status >= 500) {
    return text(locale, "The server did not answer as expected. Try again.", "Der Server hat nicht wie erwartet geantwortet. Versuchen Sie es erneut.");
  }
  if (status >= 400) {
    return text(locale, "The server did not accept this. Reload the page and try again.",
      "Der Server hat dies nicht angenommen. Laden Sie die Seite neu und versuchen Sie es erneut.");
  }
  return text(locale, "The request failed. Check your connection and try again.",
    "Die Anfrage ist fehlgeschlagen. Prüfen Sie Ihre Verbindung und versuchen Sie es erneut.");
}
