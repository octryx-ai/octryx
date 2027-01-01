import { safeHttpUrl } from "../workItemDetailModel";
import type { WorkItem } from "../workItemTypes";
import { readReporterQuestion } from "../../../features/securityControls/securityControlsModel";
import { SEAT_RUNNER_CODE } from "./incidentAnalysisText";
import type { AnalysisState, AnalysisView, Citation, EvidenceLine, IncidentAnalysis } from "./incidentAnalysisTypes";

export type {
  AnalysisState,
  AnalysisView,
  Citation,
  EvidenceLine,
  IncidentAnalysis,
  SimilarTicket,
} from "./incidentAnalysisTypes";

export {
  SEAT_RUNNER_CODE,
  analysisCauseText,
  analysisLoadErrorText,
  analysisRunnerText,
  analysisStateText,
  analyzeRefusalText,
  confidenceText,
  reasonText,
  worknoteRefusalText,
} from "./incidentAnalysisText";

// The server never starts a seat-runner analysis itself; it answers with the command instead.
// The analysis is agent-written data: it never changes the item.

const STATUS_STATE: Record<string, AnalysisState> = {
  none: "none",
  running: "running",
  queued: "running",
  succeeded: "done",
  done: "done",
  failed: "failed",
  needs_configuration: "needs_configuration",
  denied: "denied",
  skipped: "skipped",
};

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const text = (value: unknown) => (typeof value === "string" ? value.trim() : typeof value === "number" ? String(value) : "");
const texts = (value: unknown) => (Array.isArray(value) ? value.map(text).filter(Boolean) : []);
const flag = (value: unknown) => (typeof value === "boolean" ? value : null);

export function citationOf(value: unknown, verified: unknown = null): Citation | null {
  if (!isRecord(value)) return null;
  const label = [text(value.title), text(value.locator)].filter(Boolean).join(", ");
  if (!label) return null;
  return { label, url: safeHttpUrl(value.url), verified: flag(verified) };
}

export function readAnalysis(value: unknown): IncidentAnalysis | null {
  if (!isRecord(value)) return null;
  const cause = isRecord(value.likely_cause) ? value.likely_cause : { text: value.likely_cause };
  const analysis: IncidentAnalysis = {
    summary: text(value.summary),
    impact: text(value.impact),
    likelyCause: text(cause.text),
    confidence: text(cause.confidence),
    affectedComponents: texts(value.affected_components),
    evidence: (Array.isArray(value.evidence) ? value.evidence : [])
      .map((entry): EvidenceLine | null => {
        if (!isRecord(entry)) return null;
        const line = text(entry.claim);
        return line ? { text: line, citation: citationOf(entry.source, entry.verified) ?? citationOf(entry, entry.verified) } : null;
      })
      .filter((entry): entry is EvidenceLine => entry !== null),
    similarTickets: (Array.isArray(value.similar_tickets) ? value.similar_tickets : [])
      .filter(isRecord)
      .map((entry) => ({ number: text(entry.key), title: text(entry.why), url: safeHttpUrl(entry.url), verified: flag(entry.verified) }))
      .filter((entry) => entry.number),
    nextSteps: texts(value.next_steps),
    openQuestions: texts(value.open_questions),
  };
  return analysis.summary || analysis.evidence.length ? analysis : null;
}

export function readAnalysisView(payload: unknown): AnalysisView | null {
  if (!isRecord(payload)) return null;
  const state = STATUS_STATE[text(payload.status)];
  if (!state) return null;
  return {
    id: text(payload.id) || null,
    state,
    reason: text(payload.error_code) || null,
    detail: text(payload.error_detail) || null,
    runner: payload.runner === "seat" || payload.runner === "governed" ? payload.runner : null,
    model: text(payload.model) || null,
    command: text(payload.command) || null,
    startedAt: text(payload.created_at) || null,
    finishedAt: text(payload.finished_at) || null,
    analysis: readAnalysis(payload.analysis),
    reused: payload.reused === true,
    reporterQuestion: readReporterQuestion(payload.reporter_question),
  };
}

export const NO_ANALYSIS: AnalysisView = {
  id: null, state: "none", reason: null, detail: null, runner: null, model: null, command: null, startedAt: null, finishedAt: null,
  analysis: null, reused: false, reporterQuestion: null,
};

export function latestAnalysisNote(item: Pick<WorkItem, "source_fields">): { at: string | null; text: string } | null {
  const notes = (item.source_fields as Record<string, unknown> | undefined)?.platform_notes;
  if (!Array.isArray(notes)) return null;
  for (let index = notes.length - 1; index >= 0; index -= 1) {
    const note = notes[index];
    if (isRecord(note) && text(note.kind) === "analysis" && text(note.note)) return { at: text(note.at) || null, text: text(note.note) };
  }
  return null;
}

export const ANALYSIS_POLL_MS = 5_000;

export function analysisInProgress(view: AnalysisView | null): boolean {
  return view?.state === "running";
}

// The backend's key rule for a printable command (work_item_analysis.runner._COMMAND_KEY).
const COMMAND_KEY = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;

export function seatCommand(sourceKey: string | null | undefined): string | null {
  const key = String(sourceKey ?? "");
  return COMMAND_KEY.test(key) ? `octryx-claude analyze ${key}` : null;
}

export function seatCommandToShow(view: AnalysisView | null, runner: string | null, sourceKey: string): string | null {
  if (view?.reason === SEAT_RUNNER_CODE && view.command) return view.command;
  return runner === "seat" ? seatCommand(sourceKey) : null;
}

export type WorknotePreview = { available: true; number: string; text: string };

export function readWorknotePreview(payload: unknown): WorknotePreview | null {
  if (!isRecord(payload) || text(payload.state) !== "needs_confirmation" || !isRecord(payload.preview)) return null;
  const preview = payload.preview;
  const body = text(preview.text);
  return body ? { available: true, number: text(preview.number), text: body } : null;
}
