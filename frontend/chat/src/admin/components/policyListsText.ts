import { text, type Locale } from "../../i18n/index";
import type { PolicyListState } from "./policyLists";

// The server names each list in English from a fixed code seed (not admin data), so the known lists have German words here.
const GERMAN_LISTS: Record<string, { title: string; description: string }> = {
  weak_coding_model_families: {
    title: "Modellfamilien mit schwacher Programmierleistung",
    description: "Modellfamilien (Abgleich mit einem Teil der Modell-ID), die nicht als programmierfähig gelten, außer das "
      + "Laufzeitziel trägt die Kennzeichnung für Programmierung.",
  },
  model_capabilities: {
    title: "Modellfähigkeiten",
    description: "Fähigkeiten, die eine Workflow-Definition von ihrer Laufzeit verlangen kann und mit denen Admins Laufzeitziele kennzeichnen können.",
  },
  workflow_proposal_settings: {
    title: "Einstellungen für Workflow-Vorschläge",
    description: "timeout_seconds: Wie lange der Modellaufruf für den Vorschlag dauern darf (1–60).",
  },
};

export const policyListTitle = (list: PolicyListState, locale: Locale): string =>
  text(locale, list.title, GERMAN_LISTS[list.listId]?.title ?? list.title);

export const policyListDescription = (list: PolicyListState, locale: Locale): string =>
  text(locale, list.description, GERMAN_LISTS[list.listId]?.description ?? list.description);

/** Which seed the live values come from, and whether the stored record could be read. */
export function policyListSeedText(list: PolicyListState, locale: Locale): string {
  const seed = list.matchesSeed
    ? text(locale, `seed ${list.seedKey}`, `Vorgabe ${list.seedKey}`)
    : text(locale, `edited (seed ${list.seedKey})`, `bearbeitet (Vorgabe ${list.seedKey})`);
  return list.recordState === "unreadable"
    ? seed + text(locale, " · stored record unreadable, seed live", " · gespeicherter Eintrag nicht lesbar, Vorgabe aktiv")
    : seed;
}
