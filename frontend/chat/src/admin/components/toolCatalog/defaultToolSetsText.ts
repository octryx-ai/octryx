// The words of "Default tool sets (governed)" in both languages. Set keys, tools and descriptions are data.
// Words that surround a value carry the space next to it.
import type { Locale } from "../../../i18n/index";

const EN = {
  title: "Default tool sets (governed)",
  sets: (count: number) => ` · ${count} sets`,
  intro: "The tools a turn gets when no workflow is selected, per capability class.",
  loading: "Loading default tool sets…",
  failed: "The default tool sets could not be loaded.",
  toolsUnit: " tools ·",
  seed: (key: string) => `seed ${key}`,
  edited: (key: string) => `edited (seed ${key})`,
  edit: "Edit",
  reset: "Reset to seed",
  formatLead: "One family per line: ",
  format: "family: tool, tool",
  formatRest: ". The order is the priority under a provider cap. Saving creates the next version.",
  save: "Save as next version",
  cancel: "Cancel",
  notInBefore: "Not in the ",
  notInAfter: " catalog:",
  history: "History:",
  requestFailed: (status: number) => `Request failed (${status}).`,
};

export type DefaultToolSetsWords = typeof EN;

const DE: DefaultToolSetsWords = {
  title: "Standard-Werkzeugsätze (verwaltet)",
  sets: (count) => (count === 1 ? " · 1 Satz" : ` · ${count} Sätze`),
  intro: "Die Werkzeuge je Fähigkeitsklasse, wenn kein Workflow gewählt ist.",
  loading: "Standard-Werkzeugsätze werden geladen…",
  failed: "Die Standard-Werkzeugsätze konnten nicht geladen werden.",
  toolsUnit: " Werkzeuge ·",
  seed: (key) => `Vorgabe ${key}`,
  edited: (key) => `bearbeitet (Vorgabe ${key})`,
  edit: "Bearbeiten",
  reset: "Auf Vorgabe zurücksetzen",
  formatLead: "Eine Familie pro Zeile: ",
  format: "Familie: Werkzeug, Werkzeug",
  formatRest: ". Die Reihenfolge ist die Priorität, wenn ein Anbieter die Anzahl begrenzt. Speichern legt die nächste Version an.",
  save: "Als nächste Version speichern",
  cancel: "Abbrechen",
  notInBefore: "Nicht im Katalog ",
  notInAfter: ":",
  history: "Verlauf:",
  requestFailed: (status) => `Anfrage fehlgeschlagen (${status}).`,
};

export const defaultToolSetsWords = (locale: Locale): DefaultToolSetsWords => (locale === "de" ? DE : EN);
