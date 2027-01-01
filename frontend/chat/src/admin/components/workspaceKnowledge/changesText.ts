import { formatLocaleNumber, text } from "../../../i18n/index";
import type { Locale } from "../../../i18n/index";
import { FACT_LIMIT, kindTotals } from "./changesModel";
import type { AskedRange, ChangesAnswer, ChangeSide } from "./changesModel";

const KINDS: Record<string, [english: string, german: string]> = {
  REQUIRES: ["Requires", "Voraussetzung"],
  REMOVED: ["Removed", "Entfernt"],
  RENAMED: ["Renamed", "Umbenannt"],
  REPLACED_BY: ["Replaced", "Ersetzt"],
  MOVED_TO: ["Moved", "Verschoben"],
  DEPRECATED: ["Deprecated", "Veraltet"],
  DEFAULT_CHANGED: ["Default changed", "Standard geändert"],
  INTRODUCED: ["New", "Neu"],
};

/** A relation outside the closed change types is an identifier and stays as it is. */
export function kindLabel(locale: Locale, relation: string): string {
  const label = KINDS[relation];
  return label ? text(locale, label[0], label[1]) : relation;
}

export function sideText(locale: Locale, side: ChangeSide): string {
  if ("value" in side) return side.value;
  switch (side.note) {
    case "gone": return text(locale, "No longer available", "Nicht mehr verfügbar");
    case "deprecated": return text(locale, "Still works, but deprecated", "Funktioniert noch, ist aber veraltet");
    case "default_changed": return text(locale, "Different default, see the statement", "Anderer Standard, siehe Aussage");
    case "not_stated": return text(locale, "Not stated in the source", "In der Quelle nicht angegeben");
  }
}

function counted(locale: Locale, count: number, english: [string, string], german: [string, string]): string {
  const noun = text(locale, english[count === 1 ? 0 : 1], german[count === 1 ? 0 : 1]);
  return `${formatLocaleNumber(locale, count)} ${noun}`;
}

const facts = (locale: Locale, count: number) => counted(locale, count, ["fact", "facts"], ["Fakt", "Fakten"]);

const sections = (locale: Locale, count: number) =>
  counted(locale, count, ["extracted section", "extracted sections"], ["extrahierter Abschnitt", "extrahierte Abschnitte"]);

export function rangeText(locale: Locale, asked: AskedRange): string {
  return asked.from
    ? text(locale, `${asked.product} ${asked.from} to ${asked.to}`, `${asked.product} ${asked.from} bis ${asked.to}`)
    : text(locale, `${asked.product} up to ${asked.to}`, `${asked.product} bis ${asked.to}`);
}

export function answerTitle(locale: Locale, { result }: ChangesAnswer): string {
  if (result.state === "not_extracted" || result.state === "no_sources") {
    return text(locale, "Evidence is missing", "Belege fehlen");
  }
  if (result.state !== "ok") return text(locale, "No comparison", "Kein Vergleich");
  return result.facts.length ? text(locale, "Recorded changes", "Erfasste Änderungen")
    : text(locale, "Compared, nothing recorded", "Verglichen, nichts erfasst");
}

function noChangesText(locale: Locale, { asked, result }: ChangesAnswer): string {
  const range = rangeText(locale, asked);
  const topic = asked.topic ? text(locale, ` about “${asked.topic}”`, ` zu „${asked.topic}“`) : "";
  const read = text(locale, `Evidence read: ${sections(locale, result.episodes)}.`, `Gelesene Belege: ${sections(locale, result.episodes)}.`);
  const wider = asked.changesOnly ? text(locale,
    " Untyped facts are left out; clear “Only typed change records” to include them.",
    " Nicht typisierte Fakten fehlen; „Nur typisierte Änderungen“ abwählen, um sie einzubeziehen.") : "";
  return `${text(locale, `No changes found${topic} for ${range}.`, `Keine Änderungen${topic} für ${range} gefunden.`)} ${read}${wider}`;
}

export function answerText(locale: Locale, answer: ChangesAnswer): string {
  const { asked, result } = answer;
  const range = rangeText(locale, asked);
  if (result.state === "not_extracted") {
    return text(locale, `The sources of ${range} were not extracted into the graph yet, so it is unknown what changed.`,
      `Die Quellen für ${range} wurden noch nicht in den Graphen extrahiert. Was sich geändert hat, ist daher unbekannt.`);
  }
  if (result.state === "no_sources") {
    return text(locale, `There are no sources for ${range} in this Workspace. Add documents or a knowledge package for it first.`,
      `In diesem Workspace gibt es keine Quellen für ${range}. Zuerst Dokumente oder ein Wissenspaket dafür hinzufügen.`);
  }
  if (result.state !== "ok") {
    return `${text(locale, "The server answered:", "Antwort des Servers:")} ${result.state.replace(/_/g, " ")}.`;
  }
  if (!result.facts.length) return noChangesText(locale, answer);
  const versions = result.versions.join(", ");
  const source = result.facts_workspace
    ? text(locale, `, from the Workspace “${result.facts_workspace}”`, `, aus dem Workspace „${result.facts_workspace}“`) : "";
  const shown = facts(locale, result.facts.length);
  const read = sections(locale, result.episodes);
  return text(locale, `${shown} from ${read}, versions ${versions}${source}.`, `${shown}, Belege: ${read}, Versionen ${versions}${source}.`);
}

/** Whether facts are missing from this page; a total is named only when the server sent one. */
export function pageLimitText(locale: Locale, answer: ChangesAnswer): string | null {
  const shown = answer.result.facts.length;
  const totals = kindTotals(answer);
  const next = text(locale, "Name a topic or a smaller version range to see the rest.",
    "Ein Thema oder einen kleineren Versionsbereich angeben, um den Rest zu sehen.");
  if (totals) {
    if (totals.total <= shown) return null;
    const [part, all] = [formatLocaleNumber(locale, shown), formatLocaleNumber(locale, totals.total)];
    return `${text(locale, `Only ${part} of ${all} facts are shown.`, `Nur ${part} von ${all} Fakten werden angezeigt.`)} ${next}`;
  }
  if (shown < FACT_LIMIT) return null;
  return `${text(locale, `At most ${FACT_LIMIT} facts are shown; there may be more.`,
    `Höchstens ${FACT_LIMIT} Fakten werden angezeigt; es kann weitere geben.`)} ${next}`;
}

export function groupCountText(locale: Locale, shown: number, total: number | undefined): string {
  const count = formatLocaleNumber(locale, shown);
  return total !== undefined && total > shown
    ? text(locale, `${count} of ${formatLocaleNumber(locale, total)}`, `${count} von ${formatLocaleNumber(locale, total)}`) : count;
}

export function pendingText(locale: Locale, count: number): string {
  return counted(locale, count, ["revision still being extracted", "revisions still being extracted"],
    ["Revision wird noch extrahiert", "Revisionen werden noch extrahiert"]);
}

export function graphStatusText(locale: Locale, episodes: number, pending: number): string {
  if (!episodes && !pending) {
    return text(locale, "Nothing has been extracted into the graph yet.", "Es wurde noch nichts in den Graphen extrahiert.");
  }
  return [sections(locale, episodes), ...(pending ? [pendingText(locale, pending)] : [])].join(" · ");
}
