import { formatLocaleNumber, text, type Locale } from "../../../i18n/index";
import { shortRevision } from "./codeMapModel";
import { relationWord, repositoryStateWord } from "./codeMapWords";
import type { Place, SystemLink } from "./systemMapModel";
import type { SceneCard } from "./systemMapScene";

export const evidenceWord = (locale: Locale, verified: boolean) => (verified
  ? text(locale, "Verified in code", "Im Code belegt") : text(locale, "Not verified", "Nicht belegt"));

export function filesWord(locale: Locale, count: number) {
  const number = formatLocaleNumber(locale, count);
  return count === 1 ? text(locale, "1 file", "1 Datei") : text(locale, `${number} files`, `${number} Dateien`);
}

export function dependenciesWord(locale: Locale, count: number) {
  const number = formatLocaleNumber(locale, count);
  return count === 1 ? text(locale, "1 dependency", "1 Abhängigkeit") : text(locale, `${number} dependencies`, `${number} Abhängigkeiten`);
}

export function usesWord(locale: Locale, { outgoing, incoming }: Place) {
  const [out, into] = [formatLocaleNumber(locale, outgoing), formatLocaleNumber(locale, incoming)];
  return text(locale, `Uses ${out} · Used by ${into}`, `Nutzt ${out} · Genutzt von ${into}`);
}

export function crossingWord(locale: Locale, count: number) {
  return text(locale, `${dependenciesWord(locale, count)} with other repositories`,
    `${dependenciesWord(locale, count)} mit anderen Repositories`);
}

export const revisionWord = (locale: Locale, revision: string | null) =>
  (revision ? shortRevision(revision) : text(locale, "No revision", "Keine Revision"));

/** The full name. `PlaceName` draws the short label of a repository. */
export const placeName = (locale: Locale, place: Place) =>
  (place.kind === "root" ? text(locale, "All repositories", "Alle Repositories") : place.name || place.label);

export function placeDetail(locale: Locale, place: Place, inside: boolean) {
  if (place.kind === "repository") {
    const state = place.state && place.state !== "ready" ? ` · ${repositoryStateWord(locale, place.state)}` : "";
    return `${revisionWord(locale, place.revision)} · ${filesWord(locale, place.files)}${state}`;
  }
  if (!inside) return place.path;
  return place.kind === "folder" ? filesWord(locale, place.files) : text(locale, "File", "Datei");
}

export function cardName(locale: Locale, card: SceneCard) {
  if (card.place) return placeName(locale, card.place);
  return card.inside ? text(locale, "More in this view", "Mehr in dieser Ansicht") : text(locale, "Other places", "Weitere Orte");
}

export function cardDetail(locale: Locale, card: SceneCard) {
  if (card.place) return placeDetail(locale, card.place, card.inside);
  const number = formatLocaleNumber(locale, card.count);
  return card.inside ? text(locale, `${number} on other pages`, `${number} auf anderen Seiten`)
    : text(locale, `${number} outside this view`, `${number} außerhalb dieser Ansicht`);
}

/** Reads between the dependent file and the file it depends on. */
export const relationsWord = (locale: Locale, { relations }: SystemLink) => (relations.length
  ? relations.map((relation) => relationWord(locale, relation).replace(/:$/, "")).join(", ") : text(locale, "depends on", "hängt ab von"));
