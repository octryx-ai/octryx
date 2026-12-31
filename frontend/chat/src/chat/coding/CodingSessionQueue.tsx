import { text, useLocale } from "../../i18n/index";
import type { CodingSessionSummary } from "./codingTypes";
import { codingSessionsNote, sessionCardFacts } from "./codingQueuePresenter";
import { agentRunText, phaseTitle } from "./codingSessionFilters";
import { sessionsText } from "./codingSessionsGerman";

// The session list: one card per session; its metrics are its tooltip and sit in the session's Details.
export function CodingSessionList({
  sessions,
  selectedId,
  onSelect,
}: {
  sessions: CodingSessionSummary[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const locale = useLocale();
  return (
    <div className="coding-session-list" role="group" aria-label={sessionsText(locale, "Coding Sessions")}>
      {sessions.map((session) => (
        <button
          key={session.id}
          type="button"
          className={`coding-session-card ${selectedId === session.id ? "is-active" : ""}`}
          aria-current={selectedId === session.id ? "true" : undefined}
          title={sessionCardFacts(session, locale)}
          onClick={() => onSelect(session.id)}
        >
          <span className="coding-session-card__main">
            <span>
              <span className="work-card__key">{session.sourceKey}</span>
              <span className="coding-session-card__title">{session.title}</span>
            </span>
            <span className={`work-badge work-badge--${session.tone}`}>{sessionsText(locale, session.statusLabel)}</span>
          </span>
          {/* Phase, next step and the latest agent run; the counters are in the session's Details. */}
          <span className="coding-session-card__meta">
            <span>{phaseTitle(session.phase, locale)}</span>
            <span>{text(locale, "Next", "Als Nächstes")}: {sessionsText(locale, session.nextAction)}</span>
          </span>
          {agentRunText(session, locale) ? <span className="coding-session-card__meta">{agentRunText(session, locale)}</span> : null}
        </button>
      ))}
    </div>
  );
}

// What the filter tabs' counts do not say, in one line, or nothing.
export function CodingSummary({ sessions }: { sessions: CodingSessionSummary[] }) {
  const note = codingSessionsNote(sessions, useLocale());
  return note ? <p className="coding-sessions-note" role="note">{note}</p> : null;
}
