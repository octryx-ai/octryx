// Narrows a long chat list to what waits for the person, what runs and what went wrong. Only filters that hold a chat
// are offered; the chosen one stays, so it can be left again.

import { text, useLocale, type Locale } from "../i18n/index";
import { CHAT_FILTERS, type ChatFilter } from "./chatStatus";

function filterText(locale: Locale, filter: ChatFilter): string {
  if (filter === "needs") return text(locale, "Needs you", "Braucht dich");
  if (filter === "running") return text(locale, "Running", "Läuft");
  if (filter === "problem") return text(locale, "Problems", "Probleme");
  return text(locale, "All", "Alle");
}

export function ChatFilterBar({ counts, active, onChoose }: {
  counts: Record<ChatFilter, number>;
  active: ChatFilter;
  onChoose: (filter: ChatFilter) => void;
}) {
  const locale = useLocale();
  const offered = CHAT_FILTERS.filter((filter) => filter === "all" || filter === active || counts[filter] > 0);
  if (offered.length < 2) return null;
  return (
    <div className="m-chips" role="group" aria-label={text(locale, "Filter chats by status", "Chats nach Status filtern")}>
      {offered.map((filter) => (
        <button key={filter} type="button" className="m-chip" aria-pressed={active === filter} onClick={() => onChoose(filter)}>
          {filterText(locale, filter)} <span className="m-chip-count">{counts[filter]}</span>
        </button>
      ))}
    </div>
  );
}
