// Coding › Sessions, pure: order, the phase and repository filters, and the line that tells agent runs apart.
import { formatDateTime } from "../../features/format/dateTime";
import { formatLocaleDateTime, localTimeZone, type Locale } from "../../i18n/index";
import { phaseLabel } from "./codingDetailValues";
import { ATTENTION_SESSION_STATES } from "./codingQueuePresenter";
import { sessionsText } from "./codingSessionsGerman";
import type { CodingSessionSummary } from "./codingTypes";

export type SessionFacets = { phase: string; repository: string };
export const NO_SESSION_FACETS: SessionFacets = { phase: "", repository: "" };

/** Sessions that need a person first; the given order stays otherwise. */
export function attentionFirst(sessions: CodingSessionSummary[]): CodingSessionSummary[] {
  const rank = (session: CodingSessionSummary) => (ATTENTION_SESSION_STATES.has(session.state) ? 0 : 1);
  return [...sessions].sort((left, right) => rank(left) - rank(right));
}

export function matchesFacets(session: CodingSessionSummary, facets: SessionFacets): boolean {
  return (!facets.phase || session.phase === facets.phase)
    && (!facets.repository || session.repositories.includes(facets.repository));
}

export function facetOptions(sessions: CodingSessionSummary[]): { phases: string[]; repositories: string[] } {
  return {
    phases: [...new Set(sessions.map((session) => session.phase as string))],
    repositories: [...new Set(sessions.flatMap((session) => session.repositories))].sort((left, right) => left.localeCompare(right)),
  };
}

/** A choice the list no longer has filters nothing. */
export function knownFacets(facets: SessionFacets, sessions: CodingSessionSummary[]): SessionFacets {
  const { phases, repositories } = facetOptions(sessions);
  return {
    phase: phases.includes(facets.phase) ? facets.phase : "",
    repository: repositories.includes(facets.repository) ? facets.repository : "",
  };
}

export function phaseTitle(phase: string, locale: Locale = "en"): string {
  const words = phaseLabel(phase);
  return sessionsText(locale, words ? words[0].toUpperCase() + words.slice(1) : "Not reported");
}

function agentRunGerman(session: Pick<CodingSessionSummary, "agentSessions" | "latestAgentSession">): string {
  const latest = session.latestAgentSession;
  if (!latest) return "";
  const count = session.agentSessions.length;
  const start = formatLocaleDateTime("de", latest.started_at, localTimeZone(), "");
  const when = start ? `${latest.restart ? "neu gestartet" : "gestartet"} ${start}` : "Start nicht gemeldet";
  const status = sessionsText("de", (latest.run_status || latest.status || "").replaceAll("_", " "));
  return `${count > 1 ? `Letzter von ${count} Agentenläufen` : "Agentenlauf"}: ${[when, status].filter(Boolean).join(" · ")}`;
}

export function agentRunText(session: Pick<CodingSessionSummary, "agentSessions" | "latestAgentSession">, locale: Locale = "en"): string {
  const latest = session.latestAgentSession;
  if (!latest) return "";
  if (locale === "de") return agentRunGerman(session);
  const count = session.agentSessions.length;
  const start = formatDateTime(latest.started_at, "");
  const when = start ? `${latest.restart ? "restarted" : "started"} ${start}` : "start not reported";
  const status = (latest.run_status || latest.status || "").replaceAll("_", " ");
  return `${count > 1 ? `Latest of ${count} agent runs` : "Agent run"}: ${[when, status].filter(Boolean).join(" · ")}`;
}
