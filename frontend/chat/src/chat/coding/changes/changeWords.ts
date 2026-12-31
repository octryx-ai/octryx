// The words of the change view in English and German. Paths, commits, repository names and code are never translated.
import { formatLocaleNumber, text, type Locale } from "../../../i18n/index";
import type { ReadFailure } from "./changeReads";
import type { EventBasis } from "./reviewTargets";
import type { ChangeFile } from "./types";

type Words = readonly [english: string, german: string];

const REASONS: Record<string, Words> = {
  base_not_recorded: ["The run recorded no base commit.", "Der Lauf hat keinen Basis-Commit erfasst."],
  change_not_recorded: ["The run recorded no change here.", "Der Lauf hat hier keine Änderung erfasst."],
  working_copy_unavailable: ["The run's working copy is not available.", "Die Arbeitskopie des Laufs ist nicht verfügbar."],
  head_not_a_commit_id: ["The recorded head is not a full commit id.", "Der erfasste Head ist keine vollständige Commit-ID."],
  base_commit_missing: ["The base commit is missing in the working copy.", "Der Basis-Commit fehlt in der Arbeitskopie."],
  head_commit_missing: ["The head commit is missing in the working copy.", "Der Head-Commit fehlt in der Arbeitskopie."],
  head_not_descended_from_base: ["The head commit does not descend from the base commit.", "Der Head-Commit stammt nicht vom Basis-Commit ab."],
  git_read_failed: ["The commits could not be read.", "Die Commits konnten nicht gelesen werden."],
  device_patch_other_base: ["The device's patch was made against another base commit.", "Der Patch des Geräts bezieht sich auf einen anderen Basis-Commit."],
  device_patch_truncated: ["The device reported only part of its patch.", "Das Gerät hat nur einen Teil seines Patches gemeldet."],
  device_patch_too_large: ["The device's patch is too large to read.", "Der Patch des Geräts ist zu groß zum Lesen."],
  device_patch_unreadable: ["The device's patch could not be read as a whole change.", "Der Patch des Geräts war nicht als vollständige Änderung lesbar."],
};

const UNCERTAINTIES: Record<string, Words> = {
  reported_by_device: ["Reported by the device; the platform did not read these commits itself.", "Vom Gerät gemeldet; die Plattform hat diese Commits nicht selbst gelesen."],
  head_commit_not_recorded: ["No head commit is recorded for this change.", "Für diese Änderung ist kein Head-Commit erfasst."],
  not_verified_against_recorded_head: ["Not verified against the recorded head commit.", "Nicht gegen den erfassten Head-Commit geprüft."],
  device_patch_differs_from_head: ["The device's patch differs from the head commit shown here.", "Der Patch des Geräts weicht vom hier gezeigten Head-Commit ab."],
  device_patch_not_compared_with_head: ["The device's patch could not be compared with the head commit; it may be newer.", "Der Patch des Geräts ließ sich nicht mit dem Head-Commit vergleichen; er kann neuer sein."],
  base_is_last_reviewed_head: ["The base is the last reviewed commit, so earlier changes are not shown.", "Die Basis ist der zuletzt geprüfte Commit; frühere Änderungen fehlen hier."],
};

const WITHHELD: Record<string, Words> = {
  binary: ["Binary file: there is no text to show.", "Binärdatei: Es gibt keinen Text zum Anzeigen."],
  sensitive_path: ["Content withheld: this path can hold credentials.", "Inhalt zurückgehalten: Dieser Pfad kann Zugangsdaten enthalten."],
  special_file: ["Not a regular file (a link or submodule, for example), so no content is shown.", "Keine reguläre Datei (etwa ein Link oder Submodul), daher ohne Inhalt."],
  too_large: ["The file is too large to show.", "Die Datei ist zu groß zum Anzeigen."],
  unreadable: ["The change of this file could not be read.", "Die Änderung dieser Datei konnte nicht gelesen werden."],
  unsafe_path: ["The file has a path that is not safe to show.", "Der Pfad dieser Datei kann nicht sicher angezeigt werden."],
  view_limit: ["Not shown: the limit of this view is reached. Choose fewer repositories to see more.", "Nicht angezeigt: Das Limit dieser Ansicht ist erreicht. Weniger Repositories auswählen, um mehr zu sehen."],
};

const STATUSES: Record<string, Words> = {
  added: ["Added", "Hinzugefügt"],
  deleted: ["Deleted", "Gelöscht"],
  modified: ["Modified", "Geändert"],
  renamed: ["Renamed", "Umbenannt"],
  copied: ["Copied", "Kopiert"],
};

const FAILURES: Record<ReadFailure, Words> = {
  run_unavailable: ["This run does not exist or you have no access to it.", "Dieser Lauf existiert nicht oder du hast keinen Zugriff darauf."],
  repository_unavailable: ["A chosen repository is no longer available on this run.", "Ein gewähltes Repository ist für diesen Lauf nicht mehr verfügbar."],
  stale: ["The change is no longer the one you opened.", "Die Änderung ist nicht mehr die, die du geöffnet hast."],
  mismatch: ["The answer did not belong to this run, so it is not shown.", "Die Antwort gehörte nicht zu diesem Lauf und wird nicht angezeigt."],
  failed: ["It could not be loaded.", "Laden fehlgeschlagen."],
};

const ownWords = (words: Record<string, Words>, code: string): Words | undefined =>
  Object.prototype.hasOwnProperty.call(words, code) ? words[code] : undefined;

function wordsOf(locale: Locale, words: Record<string, Words>, code: string, unknown: Words): string {
  const found = ownWords(words, code);
  return found ? text(locale, ...found) : `${text(locale, ...unknown)} (${code})`;
}

export const reasonText = (locale: Locale, code: string | null) =>
  wordsOf(locale, REASONS, code ?? "unknown", ["The change is not available.", "Die Änderung ist nicht verfügbar."]);

export const uncertaintyText = (locale: Locale, code: string) =>
  wordsOf(locale, UNCERTAINTIES, code, ["The platform cannot fully prove this change.", "Die Plattform kann diese Änderung nicht vollständig belegen."]);

export const withheldText = (locale: Locale, code: string) =>
  wordsOf(locale, WITHHELD, code, ["The content is not shown.", "Der Inhalt wird nicht angezeigt."]);

export const fileStatusText = (locale: Locale, code: string) => {
  const found = ownWords(STATUSES, code);
  return found ? text(locale, ...found) : code;
};

export function changeCounts(locale: Locale, file: ChangeFile): string {
  if (file.additions === null || file.deletions === null) return text(locale, "line counts unknown", "Zeilenzahl unbekannt");
  return `+${formatLocaleNumber(locale, file.additions)} −${formatLocaleNumber(locale, file.deletions)}`;
}

const BASES: Record<Exclude<EventBasis, "current">, Words> = {
  earlier_revision: ["earlier revision", "frühere Revision"],
  other_run: ["another run", "anderer Lauf"],
  not_recorded: ["revision not recorded", "Revision nicht erfasst"],
};

/** Null for feedback on exactly the change shown: only a difference needs a word. */
export const basisText = (locale: Locale, basis: EventBasis): string | null =>
  (basis === "current" ? null : text(locale, ...BASES[basis]));

export const failureText = (locale: Locale, failure: ReadFailure) => text(locale, ...FAILURES[failure]);

export function sourceText(locale: Locale, source: string | null): string {
  if (source === "commits") return text(locale, "Recorded commits", "Erfasste Commits");
  if (source === "device_patch") return text(locale, "Patch reported by the device", "Vom Gerät gemeldeter Patch");
  return text(locale, "Unknown source", "Unbekannte Quelle");
}
