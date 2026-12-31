// English and German texts of the thread bulk controls, the confirm dialog and the result toast.
import { text, type Locale } from "../i18n/index";
import type { ThreadBulkResult, ThreadBulkSkipReason } from "./threadBulkResult";
import type { ThreadBulkAction } from "./threadSelection";

/** Counted nouns: "1 chat", "3 chats". */
export function plural(count: number, one: string, many: string) {
  return `${count} ${count === 1 ? one : many}`;
}

export const chatCount = (count: number, locale: Locale) =>
  plural(count, text(locale, "chat", "Chat"), text(locale, "chats", "Chats"));

const SKIP_REASONS: Record<ThreadBulkSkipReason, readonly [english: string, german: string]> = {
  running: ["running", "läuft noch"],
  not_found: ["no longer available", "nicht mehr verfügbar"],
  failed: ["failed", "fehlgeschlagen"],
};

export function bulkResultText(action: ThreadBulkAction, result: ThreadBulkResult, locale: Locale): string {
  const verb = action === "delete" ? text(locale, "deleted", "gelöscht")
    : action === "restore" ? text(locale, "restored", "wiederhergestellt") : text(locale, "archived", "archiviert");
  const done = `${chatCount(result.affectedIds.length, locale)} ${verb}`;
  if (!result.skipped.length) {
    return `${done}.`;
  }
  const reasons = Array.from(new Set(result.skipped.map((item) => {
    const known = SKIP_REASONS[item.reason];
    return known ? text(locale, ...known) : item.reason;
  })));
  return `${done} · ${result.skipped.length} ${text(locale, "skipped", "übersprungen")}: ${reasons.join(", ")}.`;
}

export function bulkHeaderText(count: number, hidden: number, locale: Locale) {
  const hint = hidden
    ? text(locale, `${hidden} of them not shown in this list`, `${hidden} davon in dieser Liste nicht sichtbar`)
    : count
      ? text(locale, "Shift-click selects a range", "Umschalt-Klick wählt einen Bereich")
      : text(locale, "Click rows to select · Shift-click for a range", "Zeilen anklicken · Umschalt-Klick für einen Bereich");
  return {
    title: count
      ? text(locale, plural(count, "chat selected", "chats selected"), `${chatCount(count, locale)} ausgewählt`)
      : text(locale, "Select chats", "Chats auswählen"),
    hint,
  };
}

/** Which chats a "Select all" covers; the Workspace name and the query stay as they are. */
export function bulkScopeLabel(projectName: string, query: string, locale: Locale): string {
  return query
    ? text(locale, `matching “${query}”`, `mit Treffer für „${query}“`)
    : text(locale, `in ${projectName}`, `in ${projectName}`);
}

export function bulkDialogText(isDelete: boolean, locale: Locale) {
  const verb = isDelete ? text(locale, "Delete", "löschen") : text(locale, "Archive", "archivieren");
  const act = (object: string) => text(locale, `${verb} ${object}`, `${object} ${verb}`);
  return {
    title: (total: number | null) => `${act(total === null ? text(locale, "chats", "Chats") : chatCount(total, locale))}?`,
    confirm: (affected: number) => act(chatCount(affected, locale)),
    running: isDelete ? text(locale, "Deleting…", "Wird gelöscht…") : text(locale, "Archiving…", "Wird archiviert…"),
    checking: text(locale, "Checking the selection…", "Auswahl wird geprüft…"),
    checkFailed: text(locale, "Could not check the selection", "Die Auswahl konnte nicht geprüft werden"),
    actionFailed: text(locale, "The action failed", "Die Aktion ist fehlgeschlagen"),
    total: text(locale, "Total", "Gesamt"),
    cancel: text(locale, "Cancel", "Abbrechen"),
  };
}

export function bulkNoteText(isDelete: boolean, locale: Locale) {
  return {
    notLoaded: (count: number) => text(locale,
      `${count} of them are not loaded in the list. The server resolves the selection as of the moment you chose “Select all”; chats created later are not included.`,
      `${count} davon sind in der Liste nicht geladen. Der Server ermittelt die Auswahl zum Zeitpunkt von „Alle auswählen“; später erstellte Chats sind nicht enthalten.`),
    subChats: (count: number) => text(locale,
      `Includes ${plural(count, "sub-chat", "sub-chats")}; ${count === 1 ? "it goes with its" : "they go with their"} parent.`,
      `Enthält ${plural(count, "Unterchat", "Unterchats")}; ${count === 1 ? "er folgt" : "sie folgen"} dem übergeordneten Chat.`),
    running: (count: number) => isDelete
      ? text(locale, `${plural(count, "running chat is", "running chats are")} stopped before deletion.`,
        `${plural(count, "laufender Chat wird", "laufende Chats werden")} vor dem Löschen gestoppt.`)
      : text(locale,
        `${plural(count, "running chat is", "running chats are")} skipped. Stop ${count === 1 ? "it" : "them"} first to archive.`,
        `${plural(count, "laufender Chat wird", "laufende Chats werden")} übersprungen. Zum Archivieren zuerst stoppen.`),
    outcome: isDelete
      ? text(locale, "Deleting removes messages, files and traces. This cannot be undone. Audit records stay.",
        "Beim Löschen werden Nachrichten, Dateien und Traces entfernt. Das kann nicht rückgängig gemacht werden. Audit-Einträge bleiben erhalten.")
      : text(locale, "You can undo right after, and restore archived chats any time from “Archived chats”.",
        "Direkt danach rückgängig machbar; archivierte Chats lassen sich jederzeit unter „Archivierte Chats“ wiederherstellen."),
  };
}
