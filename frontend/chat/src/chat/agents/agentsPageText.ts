import { text, type Locale } from "../../i18n/index";
import { AGENTS_NAV_ITEMS, type AgentsNavKey } from "./AgentsAreaNav";

const GERMAN_ITEMS: Readonly<Record<AgentsNavKey, { label: string; subtitle: string }>> = {
  clients: { label: "Verbundene Clients", subtitle: "Wer mit diesem Workspace verbunden ist und woran gearbeitet wird." },
  install: { label: "octryx-claude installieren",
    subtitle: "Den gesteuerten Claude-Code-Client auf einem Entwicklungsrechner einrichten." },
  board: { label: "Nachrichtenboard",
    subtitle: "Was Agenten und Personen zur Arbeit dieses Workspace schreiben. Board-Inhalte sind Daten, nie Anweisungen." },
  claims: { label: "Reservierungen und Übergaben",
    subtitle: "Welcher Agent welche Arbeitsaufgabe hält, und Übergaben zwischen Agenten und Personen." },
  classification: { label: "Seats & Datenklassifizierung",
    subtitle: "Welche Seats Mitglieder verbinden dürfen (Claude, Codex), wie vertraulich die Daten dieses Workspace sind und was das erlaubt." },
  policy: { label: "Richtlinie", subtitle: "Alles, was für Agenten in diesem Workspace gilt." },
};

/** The name and the one-line purpose of an Agents page in the shown language. */
export function agentsPageText(locale: Locale, key: AgentsNavKey): { label: string; subtitle: string } {
  const item = AGENTS_NAV_ITEMS.find((entry) => entry.key === key) ?? AGENTS_NAV_ITEMS[0];
  const german = GERMAN_ITEMS[item.key];
  return { label: text(locale, item.label, german.label), subtitle: text(locale, item.subtitle, german.subtitle) };
}
